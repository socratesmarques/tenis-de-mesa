"""Ponta a ponta com o app.py já aberto: envia um vídeo artificial com som e confere o resultado.
Uso: python teste_servidor.py [http://127.0.0.1:8000]"""
import json, math, os, struct, subprocess, sys, tempfile, time, urllib.parse, urllib.request, wave
import cv2
import imageio_ffmpeg
import numpy as np

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def video(pasta):
    mudo, som, final = (os.path.join(pasta, n) for n in ("mudo.mp4", "som.wav", "jogo teste ção.mp4"))
    mesa = np.int32([[300, 520], [980, 520], [940, 440], [340, 440]])
    out = cv2.VideoWriter(mudo, cv2.VideoWriter_fourcc(*"mp4v"), 30, (1280, 720))
    x, y, vx, vy = 330.0, 300.0, 18.0, -4.0
    for _ in range(90):
        vy += 1.8
        x, y = x + vx, y + vy
        if y > 480 and vy > 0:
            y, vy = 480, -max(vy * 0.97, 18)
        if (x > 950 and vx > 0) or (x < 330 and vx < 0):
            vx, vy = -vx, -14.0
        q = np.full((720, 1280, 3), 60, np.uint8)
        cv2.fillPoly(q, [mesa], (110, 60, 20))
        cv2.polylines(q, [mesa], True, (255, 255, 255), 5)
        cv2.line(q, (640, 440), (640, 520), (255, 255, 255), 4)
        cv2.circle(q, (int(x), int(y)), 8, (255, 255, 255), -1)
        out.write(q)
    out.release()
    with wave.open(som, "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", ""))
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 17))) for i in range(3 * 48000)))
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", mudo, "-i", som, "-c:v", "libx264", "-c:a", "aac", final], check=True)
    return final


def pedir(rota, dados=None, post=False, **q):
    r = urllib.request.Request(f"{BASE}/{rota}?{urllib.parse.urlencode(q)}", data=dados if dados is not None else (b"" if post else None),
                               headers={"X-Rali": "1"} if post or dados is not None else {})
    with urllib.request.urlopen(r, timeout=60) as resposta:
        return resposta.read()


def esperar(ident, limite=1500):
    fim = time.time() + limite
    while time.time() < fim:
        e = json.loads(pedir("estado", id=ident))
        if e["estado"] not in ("fila", "rodando"):
            return e
        time.sleep(3)
    sys.exit("Demorou demais.")


def conferir(ok, texto, detalhe=""):
    print(("OK    " if ok else "FALHA ") + texto, flush=True)
    if not ok:
        sys.exit(str(detalhe))


pasta = tempfile.mkdtemp()
caminho = video(pasta)
with open(caminho, "rb") as f:
    bytes_video = f.read()

ident = json.loads(pedir("enviar", bytes_video, nome="jogo teste ção.mp4", nome1="João", nome2="Zé"))["id"]
e = esperar(ident)
if e["estado"] == "mesa":
    pedir("mesa", post=True, id=ident, cantos="300,520 980,520 940,440 340,440")
    e = esperar(ident)
conferir(e["estado"] == "pronto", "processou o vídeo", e)
final = os.path.join(pasta, "vertical.mp4")
with open(final, "wb") as f:
    f.write(pedir("video", id=ident))
info = subprocess.run([FFMPEG, "-hide_banner", "-i", final], capture_output=True, encoding="utf-8", errors="replace").stderr
conferir("1080x1920" in info and "h264" in info, "vídeo vertical em H.264", info)
conferir("Audio:" in info, "vídeo com som", info)

pedir("refazer", post=True, id=ident, trechos="0.20-1.40,1.60-2.80")
e = esperar(ident)
conferir(e["estado"] == "pronto" and len(e["resumo"]["ralis"]) == 2, "pontos marcados à mão", e)

outro = json.loads(pedir("enviar", bytes_video, nome="outro.mp4"))["id"]
time.sleep(8)
pedir("cancelar", post=True, id=outro)
e = esperar(outro, 60)
conferir(e["estado"] == "cancelado", "cancelar", e)
pedir("apagar", post=True, id=outro)
conferir(True, "apagar")
