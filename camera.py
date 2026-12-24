#!/usr/bin/env python3
"""A câmera como sensor: viu movimento na área marcada, manda um alerta com foto para o casa.py.

  python3 camera.py --fonte 0 --sensor quintal                 webcam
  python3 camera.py --fonte video.mp4 --sensor quintal         gravação
  python3 camera.py --fonte 0 --sensor quintal --area 0.2,0.3,0.9,1   só esta parte da imagem (0 a 1)

Precisa de: pip install opencv-python-headless. Não reconhece pessoas nem rostos: só vê que algo mudou.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import cv2


class Movimento:
    """Compara com a média recente. Pede `seguidos` quadros mudados, para ignorar um piscar de luz."""

    def __init__(self, area=(0, 0, 1, 1), fracao=0.02, seguidos=5):
        self.area, self.fracao, self.seguidos, self.fundo, self.n = area, fracao, seguidos, None, 0

    def passo(self, quadro):
        h, w = quadro.shape[:2]
        x0, y0, x1, y1 = self.area
        r = quadro[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
        r = cv2.GaussianBlur(cv2.cvtColor(cv2.resize(r, (320, 240)), cv2.COLOR_BGR2GRAY), (15, 15), 0)
        if self.fundo is None:
            self.fundo = r.astype("float32")
            return False
        dif = cv2.absdiff(r, cv2.convertScaleAbs(self.fundo))
        mudou = (dif > 25).mean() >= self.fracao
        cv2.accumulateWeighted(r, self.fundo, 0.02)
        self.n = self.n + 1 if mudou else 0
        return self.n >= self.seguidos


def enviar(base, sensor, chave, foto):
    url = f"{base}/sensor/{sensor}?" + urllib.parse.urlencode({"chave": chave, "motivo": "movimento na câmera"})
    req = urllib.request.Request(url, data=foto, method="POST", headers={"Content-Type": "image/jpeg"})
    return json.loads(urllib.request.urlopen(req, timeout=5).read())


def main(argv=None):
    p = argparse.ArgumentParser(description="Câmera como sensor da Casa que Avisa.")
    p.add_argument("--fonte", default="0", help="0 = webcam, arquivo de vídeo ou endereço rtsp://")
    p.add_argument("--sensor", required=True)
    p.add_argument("--area", default="0,0,1,1")
    p.add_argument("--fracao", type=float, default=0.02, help="quanto da área precisa mudar (0.02 = 2%%)")
    p.add_argument("--pausa", type=float, default=20, help="segundos entre um envio e outro")
    p.add_argument("--casa", default="http://127.0.0.1:8190")
    p.add_argument("--saida", default="saida", help="pasta onde o casa.py gravou as chaves")
    a = p.parse_args(argv)
    area = tuple(float(x) for x in a.area.split(","))
    if len(area) != 4 or not (0 <= area[0] < area[2] <= 1 and 0 <= area[1] < area[3] <= 1):
        sys.exit("erro: --area é esquerda,topo,direita,baixo, de 0 a 1")
    ch = Path(a.saida) / "chaves.json"
    if not ch.exists():
        sys.exit("erro: rode o casa.py primeiro; é ele que cria as chaves")
    chave = json.loads(ch.read_text())["sensor"]
    cap = cv2.VideoCapture(int(a.fonte) if a.fonte.isdigit() else a.fonte)
    if not cap.isOpened():
        sys.exit(f"erro: não consegui abrir {a.fonte}")
    mov, ultimo, envios = Movimento(area, a.fracao), -1e9, 0
    print("olhando… Ctrl+C para parar", flush=True)
    try:
        while True:
            ok, q = cap.read()
            if not ok:
                break
            if mov.passo(q) and time.monotonic() - ultimo >= a.pausa:
                ultimo = time.monotonic()
                foto = cv2.imencode(".jpg", q, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
                try:
                    print("alerta", enviar(a.casa, a.sensor, chave, foto), flush=True)
                    envios += 1
                except urllib.error.URLError as e:
                    print(f"não consegui avisar: {e}", file=sys.stderr)
    except KeyboardInterrupt:
        pass
    cap.release()
    print(f"{envios} alerta(s) enviado(s)")


if __name__ == "__main__":
    main()
