import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
import casa as c  # noqa: E402

JPG = b"\xff\xd8teste\xff\xd9"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.t = 1_800_000_000.0
        self.cfg = c.carregar(RAIZ / "casa.exemplo.json")
        self.casa = c.Casa(self.cfg, self.dir, relogio=lambda: self.t)


class Regras(Base):
    def test_alerta_sozinho_nunca_liga_nada(self):
        self.casa.alertar("portao")
        for _ in range(500):
            self.t += 1
            self.casa.passar_o_tempo()
        self.assertEqual(self.casa.ligado, {"luz": None, "sirene": None})

    def test_lembra_no_maximo_tres_vezes_e_para_quando_respondem(self):
        a = self.casa.alertar("portao")
        for _ in range(500):
            self.t += 1
            self.casa.passar_o_tempo()
        self.assertEqual(a["lembrado"], 3)
        b = self.casa.alertar("garagem")
        self.casa.responder(b["id"], "luz")
        self.t += 500
        self.casa.passar_o_tempo()
        self.assertEqual(b["lembrado"], 0)

    def test_pessoa_liga_e_a_sirene_para_sozinha(self):
        a = self.casa.alertar("portao")
        self.assertTrue(self.casa.responder(a["id"], "sirene")["simulado"])
        self.assertIsNotNone(self.casa.ligado["sirene"])
        self.t += self.cfg["sirene_max_s"]
        self.casa.passar_o_tempo()
        self.assertIsNone(self.casa.ligado["sirene"])

    def test_encerrar_desliga_tudo_e_trava_o_alerta(self):
        a = self.casa.alertar("portao")
        self.casa.responder(a["id"], "luz")
        self.casa.responder(a["id"], "falso")
        self.assertIsNone(self.casa.ligado["luz"])
        with self.assertRaises(ValueError):
            self.casa.responder(a["id"], "sirene")

    def test_mesmo_sensor_junta_no_mesmo_alerta(self):
        a = self.casa.alertar("portao")
        self.assertIs(self.casa.alertar("portao"), a)
        self.assertEqual(a["vezes"], 2)

    def test_mensagem_ao_vizinho_pede_distancia_e_cita_190(self):
        self.cfg["contatos"]["vizinho"]["telefone"] = "+55 (11) 90000-0000"
        a = self.casa.alertar("portao")
        link = self.casa.responder(a["id"], "vizinho")["link"]
        self.assertTrue(link.startswith("https://wa.me/5511900000000?"))
        self.assertIn("190", link)

    def test_comando_do_usuario_roda_so_com_o_toque(self):
        alvo = self.dir / "ligou"
        py = "import os,sys;open(sys.argv[1],'w').write(os.environ['CASA_LUGAR'])"
        self.cfg["respostas"]["luz"] = {"ligar": [sys.executable, "-c", py, str(alvo)], "desligar": ["true"]}
        a = self.casa.alertar("portao")
        time.sleep(.2)
        self.assertFalse(alvo.exists())
        self.assertFalse(self.casa.responder(a["id"], "luz")["simulado"])
        for _ in range(50):
            if alvo.exists() and alvo.read_text():
                break
            time.sleep(.1)
        self.assertEqual(alvo.read_text(), "Portão da frente")

    def test_apaga_o_que_passou_do_prazo(self):
        a = self.casa.alertar("portao", JPG)
        foto = self.dir / "fotos" / f"{a['id']}.jpg"
        os.utime(foto, (self.t, self.t))
        self.assertEqual(self.casa.limpar(), 0)
        self.t += 8 * 86400
        self.assertEqual(self.casa.limpar(), 2)
        self.assertFalse(foto.exists())


class Config(Base):
    def grava(self, **muda):
        p = self.dir / "casa.json"
        p.write_text(json.dumps({**self.cfg, **muda}))
        return p

    def test_so_existem_luz_e_sirene(self):
        with self.assertRaises(c.ErroConfig):
            c.carregar(self.grava(respostas={"outra": {"ligar": ["x"], "desligar": ["y"]}}))

    def test_ligar_exige_desligar(self):
        with self.assertRaises(c.ErroConfig):
            c.carregar(self.grava(respostas={"sirene": {"ligar": ["x"]}}))

    def test_chaves_privadas_e_diferentes(self):
        ch = c.chaves(self.dir)
        self.assertNotEqual(ch["celular"], ch["sensor"])
        self.assertEqual((self.dir / "chaves.json").stat().st_mode & 0o777, 0o600)
        self.assertEqual(c.chaves(self.dir), ch)


class Rede(Base):
    def setUp(self):
        super().setUp()
        self.ch = c.chaves(self.dir)
        self.srv = c.servidor(self.casa, self.ch, ("127.0.0.1", 0))
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def pede(self, caminho, quem="celular", dados=None, metodo=None):
        url = f"http://127.0.0.1:{self.srv.server_port}{caminho}{'&' if '?' in caminho else '?'}chave={self.ch.get(quem, 'x')}"
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, data=dados, method=metodo), timeout=5)
            return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_caminho_completo(self):
        self.assertEqual(self.pede("/sensor/portao", "sensor", JPG)[0], 200)
        e = json.loads(self.pede("/estado")[1])
        a = e["alertas"][0]
        self.assertTrue(a["foto"])
        self.assertEqual(self.pede(f"/foto/{a['id']}")[1], JPG)
        self.assertEqual(self.pede(f"/responder?alerta={a['id']}&acao=luz", metodo="POST")[0], 200)
        self.assertTrue(json.loads(self.pede("/estado")[1])["ligado"]["luz"])

    def test_sensor_nao_ve_nem_responde(self):
        a = self.casa.alertar("portao")
        self.assertEqual(self.pede("/estado", "sensor")[0], 403)
        self.assertEqual(self.pede(f"/responder?alerta={a['id']}&acao=sirene", "sensor", metodo="POST")[0], 403)
        self.assertEqual(self.pede("/", "ninguem")[0], 403)
        self.assertEqual(self.pede("/sensor/portao", "ninguem")[0], 403)

    def test_link_aberto_por_engano_nao_liga_a_sirene(self):
        a = self.casa.alertar("portao")
        self.assertEqual(self.pede(f"/responder?alerta={a['id']}&acao=sirene")[0], 404)
        self.assertIsNone(self.casa.ligado["sirene"])

    def test_entradas_erradas(self):
        self.assertEqual(self.pede("/sensor/porao", "sensor")[0], 404)
        self.assertEqual(self.pede("/sensor/portao", "sensor", b"nao e foto")[0], 400)
        a = self.casa.alertar("portao")
        self.assertEqual(self.pede(f"/responder?alerta={a['id']}&acao=outra", metodo="POST")[0], 400)


try:
    import cv2  # noqa: F401
    import numpy as np
except ImportError:
    np = None


@unittest.skipIf(np is None, "sem OpenCV: a câmera é opcional")
class Camera(unittest.TestCase):
    def cena(self, x=None, brilho=60):
        q = np.full((480, 640, 3), brilho, np.uint8)
        if x is not None:
            q[200:440, x:x + 90] = 220
        return q

    def roda(self, quadros, **k):
        from camera import Movimento
        m = Movimento(**k)
        return any([m.passo(q) for q in quadros])

    def test_ve_quem_atravessa_e_ignora_cena_parada(self):
        self.assertFalse(self.roda([self.cena()] * 60))
        self.assertTrue(self.roda([self.cena()] * 20 + [self.cena(x) for x in range(0, 500, 20)]))

    def test_piscar_de_luz_de_um_quadro_nao_avisa(self):
        self.assertFalse(self.roda([self.cena()] * 20 + [self.cena(brilho=200)] + [self.cena()] * 20))

    def test_fora_da_area_nao_avisa(self):
        q = [self.cena()] * 20 + [self.cena(x) for x in range(0, 200, 10)]
        self.assertFalse(self.roda(q, area=(.6, 0, 1, 1)))


if __name__ == "__main__":
    unittest.main()
