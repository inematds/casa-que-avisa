#!/usr/bin/env python3
"""Casa que Avisa: o sensor ou a câmera avisa, o celular mostra e VOCÊ decide a resposta.

  python3 casa.py                 abre só neste computador (http://127.0.0.1:8190)
  python3 casa.py --rede          abre também para o celular no mesmo Wi-Fi
  python3 casa.py --testar portao abre um alerta de teste no programa que já está rodando
  python3 casa.py --limpar        apaga fotos e registros mais velhos que guardar_dias

Só a biblioteca padrão do Python 3.10+. Nenhuma luz ou sirene liga sem o toque de uma pessoa.
"""
import argparse
import csv
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RESPOSTAS = ("luz", "sirene")  # lista fechada: o kit avisa e chama ajuda, não atinge ninguém
ACOES = RESPOSTAS + ("vizinho", "central", "falso", "encerrar")
FOTO_MAX = 3_000_000


class ErroConfig(Exception):
    pass


def carregar(caminho):
    cfg = json.loads(Path(caminho).read_text(encoding="utf-8"))
    base = json.loads((AQUI / "casa.exemplo.json").read_text(encoding="utf-8"))
    for k, v in base.items():
        cfg.setdefault(k, v)
    if not cfg["sensores"]:
        raise ErroConfig("cadastre pelo menos um sensor em 'sensores'")
    for s in cfg["sensores"]:
        if not re.fullmatch(r"[a-z0-9_-]{1,30}", s):
            raise ErroConfig(f"sensor {s!r}: use só letras minúsculas sem acento, números, - e _")
    for nome, r in cfg["respostas"].items():
        if nome not in RESPOSTAS:
            raise ErroConfig(f"resposta {nome!r} não existe neste kit; use {' ou '.join(RESPOSTAS)}")
        for passo in ("ligar", "desligar"):
            cmd = r.get(passo, [])
            if not isinstance(cmd, list) or not all(isinstance(x, str) for x in cmd):
                raise ErroConfig(f"{nome}.{passo}: escreva o comando como lista, por exemplo [\"python3\", \"luz.py\"]")
        if r.get("ligar") and not r.get("desligar"):
            raise ErroConfig(f"{nome}: falta o comando 'desligar'")
    for c in ("lembrar_em_s", "sirene_max_s", "guardar_dias"):
        if not isinstance(cfg[c], (int, float)) or cfg[c] <= 0:
            raise ErroConfig(f"{c}: precisa ser um número maior que zero")
    return cfg


def chaves(saida):
    """Duas chaves: a do sensor só cria alerta; a do celular vê e responde."""
    p = Path(saida) / "chaves.json"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump({"celular": secrets.token_urlsafe(12), "sensor": secrets.token_urlsafe(12)}, f)
    return json.loads(p.read_text())


class Casa:
    def __init__(self, cfg, saida, relogio=time.time):
        self.cfg, self.saida, self.relogio = cfg, Path(saida), relogio
        (self.saida / "fotos").mkdir(parents=True, exist_ok=True)
        self.trava = threading.RLock()
        self.alertas, self.prox = [], int(relogio() * 1000)
        self.ligado = {r: None for r in RESPOSTAS}  # hora em que ligou

    # ---- entrada: sensor ou câmera
    def alertar(self, sensor, foto=None, motivo="movimento"):
        if sensor not in self.cfg["sensores"]:
            raise KeyError(sensor)
        if foto and (len(foto) > FOTO_MAX or not foto.startswith(b"\xff\xd8")):
            raise ValueError("a foto precisa ser JPEG de até 3 MB")
        with self.trava:
            agora = self.relogio()
            a = next((x for x in self.alertas if x["sensor"] == sensor and x["aberto"]), None)
            if a:  # o mesmo sensor de novo não vira uma pilha de alertas
                a["vezes"] += 1
                a["ultima"] = agora
            else:
                self.prox += 1
                a = {"id": self.prox, "sensor": sensor, "lugar": self.cfg["sensores"][sensor], "motivo": motivo[:80],
                     "hora": agora, "ultima": agora, "vezes": 1, "aberto": True, "foto": False, "lembrado": 0,
                     "respostas": []}
                self.alertas.append(a)
                self.alertas = self.alertas[-100:]
                self._registrar(a, "alerta", motivo)
                self._comando(self.cfg["ao_avisar"], a)
            if foto:
                (self.saida / "fotos" / f"{a['id']}.jpg").write_bytes(foto)
                a["foto"] = True
            return a

    # ---- decisão: sempre de uma pessoa
    def responder(self, id_, acao):
        if acao not in ACOES:
            raise ValueError(f"ação {acao!r} não existe")
        with self.trava:
            a = next((x for x in self.alertas if x["id"] == id_), None)
            if not a or not a["aberto"]:
                raise ValueError("este alerta já foi encerrado")
            extra = {}
            if acao in RESPOSTAS:
                ligar = self.ligado[acao] is None
                extra = {"ligado": ligar, "simulado": self._chave(acao, ligar, a)}
            elif acao in ("vizinho", "central"):
                extra = {"link": self.mensagem(a, acao)}
            else:
                a["aberto"] = False
                for r in RESPOSTAS:
                    if self.ligado[r] is not None and not any(x["aberto"] for x in self.alertas):
                        self._chave(r, False, a)
            a["respostas"].append({"acao": acao, "hora": self.relogio(), **extra})
            self._registrar(a, acao, "")
            return {"alerta": a, **extra}

    def mensagem(self, a, quem):
        c = self.cfg["contatos"].get(quem, {})
        hora = time.strftime("%H:%M", time.localtime(a["hora"]))
        texto = (f"Alerta em {self.cfg['nome']}: {a['motivo']} em {a['lugar']}, às {hora}. "
                 "Pode olhar de longe e me dizer o que vê? Não vá até lá. Se for invasão, ligue 190.")
        fone = re.sub(r"\D", "", c.get("telefone", ""))
        return f"https://wa.me/{fone}?" + urllib.parse.urlencode({"text": texto})

    def _chave(self, r, ligar, a):
        """Liga ou desliga. Devolve True quando não há aparelho configurado (simulado)."""
        self.ligado[r] = self.relogio() if ligar else None
        cmd = self.cfg["respostas"].get(r, {}).get("ligar" if ligar else "desligar", [])
        self._comando(cmd, a)
        return not cmd

    def _comando(self, cmd, a):
        if not cmd:
            return
        env = dict(os.environ, CASA_LUGAR=a["lugar"], CASA_SENSOR=a["sensor"], CASA_MOTIVO=a["motivo"])
        try:
            subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL)  # sem shell
        except OSError as e:
            print(f"comando não rodou: {cmd[0]}: {e}", file=sys.stderr)

    # ---- relógio: lembra e desliga; nunca liga nada
    def passar_o_tempo(self):
        with self.trava:
            agora = self.relogio()
            s = self.ligado["sirene"]
            if s is not None and agora - s >= self.cfg["sirene_max_s"]:
                a = self.alertas[-1]
                self._chave("sirene", False, a)
                self._registrar(a, "sirene desligada pelo tempo", "")
            for a in self.alertas:
                espera = self.cfg["lembrar_em_s"] * (a["lembrado"] + 1)
                if a["aberto"] and not a["respostas"] and a["lembrado"] < 3 and agora - a["hora"] >= espera:
                    a["lembrado"] += 1
                    self._registrar(a, "lembrete", "ninguém respondeu")
                    self._comando(self.cfg["ao_avisar"], a)

    def estado(self):
        with self.trava:
            return {"casa": self.cfg["nome"], "agora": self.relogio(), "alertas": self.alertas[-20:][::-1],
                    "ligado": {r: v is not None for r, v in self.ligado.items()},
                    "simulado": {r: not self.cfg["respostas"].get(r, {}).get("ligar") for r in RESPOSTAS},
                    "contatos": {k: v.get("nome", k) for k, v in self.cfg["contatos"].items()}}

    def _registrar(self, a, oque, detalhe):
        p = self.saida / "registro.csv"
        novo = not p.exists()
        with p.open("a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if novo:
                w.writerow(["quando", "alerta", "lugar", "o_que", "detalhe"])
            w.writerow([int(self.relogio()), a["id"], a["lugar"], oque, detalhe])

    def limpar(self):
        """Apaga fotos e linhas do registro mais velhas que guardar_dias."""
        with self.trava:
            corte, n = self.relogio() - self.cfg["guardar_dias"] * 86400, 0
            for f in (self.saida / "fotos").glob("*.jpg"):
                if f.stat().st_mtime < corte:
                    f.unlink()
                    n += 1
            p = self.saida / "registro.csv"
            if p.exists():
                with p.open(newline="", encoding="utf-8") as f:
                    linhas = list(csv.reader(f))
                fica = linhas[:1] + [x for x in linhas[1:] if int(x[0]) >= corte]
                n += len(linhas) - len(fica)
                with p.open("w", newline="", encoding="utf-8") as f:
                    csv.writer(f).writerows(fica)
            return n


def servidor(casa, ch, endereco):
    class Pedido(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def manda(self, codigo, corpo, tipo="application/json; charset=utf-8"):
            if not isinstance(corpo, bytes):
                corpo = json.dumps(corpo, ensure_ascii=False).encode()
            self.send_response(codigo)
            for k, v in (("Content-Type", tipo), ("Content-Length", str(len(corpo))), ("Cache-Control", "no-store"),
                         ("Referrer-Policy", "no-referrer"), ("X-Content-Type-Options", "nosniff")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(corpo)

        def trata(self):
            u = urllib.parse.urlsplit(self.path)
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            dada = q.get("chave", "").encode()
            pode = {k: secrets.compare_digest(dada, v.encode()) for k, v in ch.items()}
            m = re.fullmatch(r"/sensor/([a-z0-9_-]+)", u.path)
            if m:  # GET ou POST: há sensor que só sabe abrir um endereço
                if not pode["sensor"]:
                    return self.manda(403, {"erro": "chave do sensor errada"})
                tam = int(self.headers.get("Content-Length") or 0)
                if tam > FOTO_MAX:
                    return self.manda(413, {"erro": "foto maior que 3 MB"})
                try:
                    a = casa.alertar(m[1], self.rfile.read(tam) if tam else None, q.get("motivo", "movimento"))
                except KeyError:
                    return self.manda(404, {"erro": f"sensor {m[1]!r} não está no casa.json"})
                return self.manda(200, {"alerta": a["id"], "vezes": a["vezes"]})
            if not pode["celular"]:
                return self.manda(403, "Abra o endereço completo, com a chave, que apareceu no terminal.".encode(),
                                  "text/plain; charset=utf-8")
            if self.command == "GET" and u.path == "/":
                return self.manda(200, (AQUI / "celular.html").read_bytes(), "text/html; charset=utf-8")
            if self.command == "GET" and u.path == "/estado":
                return self.manda(200, casa.estado())
            m = re.fullmatch(r"/foto/(\d+)", u.path)
            if self.command == "GET" and m:
                p = casa.saida / "fotos" / f"{m[1]}.jpg"
                return self.manda(200, p.read_bytes(), "image/jpeg") if p.exists() else self.manda(404, {"erro": "sem foto"})
            if self.command == "POST" and u.path == "/responder":
                return self.manda(200, casa.responder(int(q.get("alerta", 0)), q.get("acao", "")))
            self.manda(404, {"erro": "não achei"})

        def do_GET(self):
            try:
                self.trata()
            except ValueError as e:
                self.manda(400, {"erro": str(e)})
            except (BrokenPipeError, ConnectionResetError):
                pass

        do_POST = do_GET

    return ThreadingHTTPServer(endereco, Pedido)


def ip_local():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))  # não envia nada; só descobre a placa de rede
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def main(argv=None):
    p = argparse.ArgumentParser(description="O sensor avisa, o celular mostra e você decide.")
    p.add_argument("--config", default="casa.json")
    p.add_argument("--saida", default="saida")
    p.add_argument("--rede", action="store_true", help="deixa o celular do mesmo Wi-Fi abrir a página")
    p.add_argument("--testar", metavar="SENSOR", help="abre um alerta de teste no programa que está rodando")
    p.add_argument("--limpar", action="store_true", help="apaga o que passou de guardar_dias")
    a = p.parse_args(argv)
    cam = Path(a.config)
    try:
        cfg = carregar(cam if cam.exists() else AQUI / "casa.exemplo.json")
    except (ErroConfig, json.JSONDecodeError) as e:
        sys.exit(f"erro no {cam}: {e}")
    ch = chaves(a.saida)
    if a.testar:
        url = f"http://127.0.0.1:{cfg['porta']}/sensor/{a.testar}?" + urllib.parse.urlencode(
            {"chave": ch["sensor"], "motivo": "teste"})
        try:
            print(urllib.request.urlopen(url, timeout=5).read().decode())
        except urllib.error.HTTPError as e:
            sys.exit(f"erro: {json.loads(e.read())['erro']}")
        except urllib.error.URLError:
            sys.exit("erro: o programa não está rodando; abra outro terminal com: python3 casa.py")
        return
    casa = Casa(cfg, a.saida)
    if a.limpar:
        print(f"{casa.limpar()} item(ns) apagado(s)")
        return
    casa.limpar()
    srv = servidor(casa, ch, ("0.0.0.0" if a.rede else "127.0.0.1", cfg["porta"]))
    host = ip_local() if a.rede else "127.0.0.1"
    print(f"No celular ou navegador:  http://{host}:{cfg['porta']}/?chave={ch['celular']}")
    print(f"Endereço para o sensor:   http://{host}:{cfg['porta']}/sensor/portao?chave={ch['sensor']}")
    print("Ctrl+C para parar.", flush=True)

    def relogio():
        volta = 0
        while True:
            time.sleep(1)
            volta += 1
            casa.passar_o_tempo()
            if volta % 3600 == 0:
                casa.limpar()

    threading.Thread(target=relogio, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        for r in RESPOSTAS:  # nada fica ligado depois que o programa sai
            if casa.ligado[r] is not None:
                casa._chave(r, False, casa.alertas[-1])
        print("\nparado")


if __name__ == "__main__":
    main()
