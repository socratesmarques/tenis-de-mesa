"""Vídeo vertical 1080x1920. Lê bola.json, jogadores.json, mesa.json e partida.json.
Uso: python video.py clip.mp4 [--vencedor perto|longe]"""
import argparse, json
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from eventos import detectar

W, H = 1080, 1920
FUNDO, CARTAO, BRANCO, CINZA = (14, 17, 24), (27, 33, 46), (245, 247, 250), (140, 150, 170)
AMARELO, AZUL = (255, 214, 10), (72, 160, 255)   # RGB
COR = {"PERTO": AMARELO, "LONGE": AZUL, "ESQUERDA": AMARELO, "DIREITA": AZUL}


def texto(d, xy, t, tam, cor=BRANCO, ancora="mm"):
    d.text(xy, t, font=ImageFont.load_default(size=tam), fill=cor, anchor=ancora,
           stroke_width=1 if tam > 40 else 0, stroke_fill=cor)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", nargs="?", default="clip.mp4")
    ap.add_argument("--vencedor", choices=["perto", "longe", "esquerda", "direita"])
    a = ap.parse_args()
    P = json.load(open("partida.json", encoding="utf-8"))
    bola = json.load(open("bola.json"))
    pos = {int(k): v for k, v in bola["posicoes"].items()}
    jog = json.load(open("jogadores.json"))
    Hm = np.float32(json.load(open("mesa.json"))["H"])
    # automático; se partida.json trouxer "quiques"/"batidas", vale a sua correção
    auto_b, auto_q = detectar(pos, json.load(open("mesa.json")))
    quiques = P.get("quiques") or auto_q
    batidas = P.get("batidas") or auto_b
    nomes = P["nomes"]
    LADOS = ("PERTO", "LONGE") if "PERTO" in nomes else ("ESQUERDA", "DIREITA")

    cap = cv2.VideoCapture(a.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    x0, y0, lr, ar = P.get("recorte", [0, 0, int(cap.get(3)), int(cap.get(4))])
    alt = round(1080 * ar / lr)
    topo, esc = 420, 1080 / lr
    saida = cv2.VideoWriter("vertical.mp4", cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))

    def placar(d, f, pontos):
        for i, lado in enumerate(LADOS):
            y = 90 + i * 110
            d.rounded_rectangle((40, y - 48, 1040, y + 48), 24, CARTAO)
            d.rounded_rectangle((40, y - 48, 56, y + 48), 8, COR[lado])
            texto(d, (90, y), nomes[lado], 46, ancora="lm")
            if P.get("saca") == lado:
                d.ellipse((760, y - 11, 782, y + 11), fill=BRANCO)
            texto(d, (850, y), str(P["sets"][lado]), 50, CINZA)
            texto(d, (970, y), str(pontos[lado]), 64, COR[lado])
        n = sum(b[0] <= f for b in batidas)
        texto(d, (270, 340), f"TEMPO {f / fps:04.1f}s", 40, CINZA)
        texto(d, (810, 340), f"GOLPES {n}", 40, CINZA)

    def mesinha(d, f):
        mx, my, mw, mh = 395, topo + alt + 40, 290, 520
        d.rectangle((mx, my, mx + mw, my + mh), fill=(24, 52, 92), outline=BRANCO, width=4)
        d.line((mx + mw / 2, my, mx + mw / 2, my + mh), fill=CINZA, width=2)
        d.line((mx - 14, my + mh / 2, mx + mw + 14, my + mh / 2), fill=BRANCO, width=6)
        for q in quiques:
            if q <= f and q in pos:
                c, l = cv2.perspectiveTransform(np.float32([[pos[q]]]), Hm)[0][0]
                px = mx + np.clip(l / 1.525, 0, 1) * mw
                py = my + mh - np.clip(c / 2.74, 0, 1) * mh
                cor = COR[LADOS[0] if c < 1.37 else LADOS[1]]
                r = 22 if f - q < 10 else 13
                d.ellipse((px - r, py - r, px + r, py + r), fill=cor, outline=BRANCO, width=2)
        texto(d, (540, my + mh + 40), "ONDE A BOLA QUICOU", 30, CINZA)
        for lado, x in ((LADOS[0], 205), (LADOS[1], 875)):
            d.rounded_rectangle((x - 165, my + 120, x + 165, my + 400), 28, CARTAO)
            texto(d, (x, my + 170), P.get("curtos", nomes)[lado], 40, COR[lado])
            texto(d, (x, my + 265), str(sum(b[0] <= f and b[1] == lado for b in batidas)), 110)
            texto(d, (x, my + 355), "golpes no trecho", 28, CINZA)

    f, pessoas = 0, {}
    while True:
        ok, q = cap.read()
        if not ok:
            break
        pessoas = jog.get(str(f), pessoas)
        for g in range(max(1, f - 9), f + 1):
            if g in pos and g - 1 in pos:
                k = 1 - (f - g) / 10
                cv2.line(q, tuple(map(int, pos[g - 1])), tuple(map(int, pos[g])),
                         (int(40 * k), int(230 * k), 255), max(1, int(9 * k)), cv2.LINE_AA)
        if f in pos:
            cv2.circle(q, tuple(map(int, pos[f])), 14, (0, 255, 255), 3, cv2.LINE_AA)
        for m in quiques:
            if m in pos and 0 <= f - m < 14:
                cv2.ellipse(q, tuple(map(int, pos[m])), (18 + 3 * (f - m), 9 + (f - m)), 0, 0, 360,
                            (255, 255, 255), 3, cv2.LINE_AA)
        tela = Image.new("RGB", (W, H), FUNDO)
        rec = cv2.resize(q[y0:y0 + ar, x0:x0 + lr], (1080, alt))
        tela.paste(Image.fromarray(cv2.cvtColor(rec, cv2.COLOR_BGR2RGB)), (0, topo))
        d = ImageDraw.Draw(tela)
        for lado, p in pessoas.items():
            cx = (p["caixa"][0] + p["caixa"][2]) / 2
            tx, ty = (cx - x0) * esc, topo + (p["caixa"][1] - y0) * esc - 22
            if 80 < tx < 1000 and topo + 20 < ty < topo + alt - 20:
                nome = P.get("curtos", nomes)[lado]
                meia = d.textlength(nome, font=ImageFont.load_default(size=26)) / 2 + 12
                d.rounded_rectangle((tx - meia, ty - 19, tx + meia, ty + 19), 10, COR[lado])
                texto(d, (tx, ty), nome, 26, FUNDO)
        placar(d, f, P["pontos"])
        mesinha(d, f)
        ultima = cv2.cvtColor(np.array(tela), cv2.COLOR_RGB2BGR)
        saida.write(ultima)
        if f == P.get("foto", 90):
            cv2.imwrite("previa.png", ultima)
        f += 1

    pontos = dict(P["pontos"])
    sets, fim_de_set = dict(P["sets"]), False
    if a.vencedor:
        v = a.vencedor.upper()
        pontos[v] += 1
        outro = LADOS[1] if v == LADOS[0] else LADOS[0]
        fim_de_set = pontos[v] >= 11 and pontos[v] - pontos[outro] >= 2
        sets[v] += fim_de_set
    tela = Image.new("RGB", (W, H), FUNDO)
    d = ImageDraw.Draw(tela)
    titulo = "FIM DE SET" if fim_de_set else "PLACAR" if a.vencedor else "PLACAR ANTES DO PONTO"
    texto(d, (540, 620), titulo, 50, CINZA)
    texto(d, (540, 1340), f"SETS  {sets[LADOS[0]]} x {sets[LADOS[1]]}", 56, CINZA)
    for lado, y in ((LADOS[0], 800), (LADOS[1], 1080)):
        texto(d, (540, y), nomes[lado], 62, COR[lado])
        texto(d, (540, y + 110), str(pontos[lado]), 130)
    for _ in range(int(fps * 2)):
        saida.write(cv2.cvtColor(np.array(tela), cv2.COLOR_RGB2BGR))
    saida.release()
    print(f"vertical.mp4 pronto ({f} quadros + tela final).")


if __name__ == "__main__":
    main()
