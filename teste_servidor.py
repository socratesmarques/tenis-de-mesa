"""Ponta a ponta com o app.py já aberto: envia um vídeo artificial com som e confere o resultado.
Uso: python teste_servidor.py [http://127.0.0.1:8000]"""
import json, math, os, socket, struct, subprocess, sys, tempfile, time, urllib.parse, urllib.request, wave
import cv2
import imageio_ffmpeg
import numpy as np

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

VERDADE = {}      # onde a bola está em cada quadro do vídeo artificial


def video(pasta):
    mudo, som, final = (os.path.join(pasta, n) for n in ("mudo.mp4", "som.wav", "jogo teste ção.mp4"))
    mesa = np.int32([[300, 520], [980, 520], [940, 440], [340, 440]])
    out = cv2.VideoWriter(mudo, cv2.VideoWriter_fourcc(*"mp4v"), 30, (1280, 720))
    x, y, vx, vy = 330.0, 300.0, 18.0, -4.0
    for n in range(90):
        vy += 1.8
        x, y = x + vx, y + vy
        if y > 480 and vy > 0:
            y, vy = 480, -max(vy * 0.97, 18)
        if (x > 950 and vx > 0) or (x < 330 and vx < 0):
            vx, vy = -vx, -14.0
        VERDADE[n] = [round(x, 1), round(y, 1)]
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


def esperar(ident, limite=1500, bola=None):
    """Faz o papel da página. Sem `bola`, diz que o navegador não consegue; com ela, entrega as posições."""
    fim, entregue = time.time() + limite, False
    while time.time() < fim:
        e = json.loads(pedir("estado", id=ident))
        if e["pede_bola"] and not entregue:
            entregue = True
            if bola is None:
                pedir("bola_aqui", post=True, id=ident)
            else:
                pedir("bola", json.dumps(bola).encode(), id=ident)
            continue
        if e["estado"] == "bola":
            time.sleep(1)
            continue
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

pedir("refazer", post=True, id=ident, vencedores="1,2", fora="", nome1="Ana", nome2="Bia", pontos="3-1", sets="", saca="1")
e = esperar(ident)
r = e.get("resumo") or {}
conferir(e["estado"] == "pronto" and r["nomes"] == ["Ana", "Bia"] and e["campos"]["pontos"] == "3-1",
         "nomes e placar corrigidos depois", e)
conferir([x["pontos"] for x in r["estatisticas"]] == [1, 1] and [x["saques"] for x in r["estatisticas"]] == [2, 0],
         "estatísticas", r)
conferir("Ana;1;" in pedir("planilha", id=ident).decode("utf-8-sig"), "planilha")
um = os.path.join(pasta, "ponto.mp4")
with open(um, "wb") as f:
    f.write(pedir("clipe", id=ident, n=2))
info = subprocess.run([FFMPEG, "-hide_banner", "-i", um], capture_output=True, encoding="utf-8", errors="replace").stderr
conferir("Duration: 00:00:01.2" in info and "Audio:" in info, "baixar um ponto só", info)

porta = urllib.parse.urlparse(BASE)
antes = len(json.loads(pedir("historico")))
with socket.create_connection((porta.hostname, porta.port)) as s:      # envio que cai no meio
    s.sendall(f"POST /enviar?nome=x.mp4 HTTP/1.1\r\nHost: {porta.netloc}\r\nX-Rali: 1\r\nContent-Length: 9999\r\n\r\nabc".encode())
    s.shutdown(socket.SHUT_WR)
    resposta = s.recv(4096).decode("utf-8", "replace")
conferir(" 400 " in resposta and len(json.loads(pedir("historico"))) == antes, "envio interrompido", resposta)

nav = json.loads(pedir("enviar", bytes_video, nome="navegador.mp4", formato="horizontal"))["id"]
e = esperar(nav, bola=VERDADE)
if e["estado"] == "mesa":
    pedir("mesa", post=True, id=nav, cantos="300,520 980,520 940,440 340,440")
    e = esperar(nav, bola=VERDADE)
conferir(e["estado"] == "pronto" and e["resumo"]["ralis"][0]["golpes"] >= 1 and e["resumo"]["formato"] == "horizontal",
         "bola seguida pelo navegador, vídeo 16:9", e)
with open(final, "wb") as f:
    f.write(pedir("video", id=nav))
info = subprocess.run([FFMPEG, "-hide_banner", "-i", final], capture_output=True, encoding="utf-8", errors="replace").stderr
conferir("1920x1080" in info, "tamanho do vídeo horizontal", info)
for formato, tamanho in (("quadrado", "1080x1080"), ("transmissao", "1920x1080")):
    pedir("refazer", post=True, id=nav, nome1="", formato=formato)
    e = esperar(nav)
    with open(final, "wb") as f:
        f.write(pedir("video", id=nav))
    info = subprocess.run([FFMPEG, "-hide_banner", "-i", final], capture_output=True, encoding="utf-8", errors="replace").stderr
    conferir(e["estado"] == "pronto" and tamanho in info, "trocar para " + formato, info)
pedir("apagar", post=True, id=nav)

outro = json.loads(pedir("enviar", bytes_video, nome="outro.mp4"))["id"]
time.sleep(8)
pedir("cancelar", post=True, id=outro)
e = esperar(outro, 60)
conferir(e["estado"] == "cancelado", "cancelar", e)
pedir("apagar", post=True, id=outro)
conferir(True, "apagar")
