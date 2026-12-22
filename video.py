"""Vídeo vertical 1080x1920. Lê bola.json, jogadores.json, mesa.json e partida.json.
Uso: python video.py clip.mp4 [--vencedor perto|longe|esquerda|direita]"""
import argparse, json, os, subprocess
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from eventos import detectar

W, H = 1080, 1920
BRANCO, CINZA, CARTAO, LINHA = (246, 248, 252), (142, 154, 178), (24, 30, 46), (46, 56, 80)
AMARELO, AZUL = (255, 209, 46), (64, 170, 255)   # RGB
FONTES = {True: ["segoeuib.ttf", "arialbd.ttf", "Inter-Bold.otf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf",
                 "/System/Library/Fonts/Supplemental/Arial Bold.ttf"],
          False: ["segoeui.ttf", "arial.ttf", "Inter-Regular.otf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf",
                  "/System/Library/Fonts/Supplemental/Arial.ttf"]}
_cache = {}


def fonte(tam, forte=True):
    if (tam, forte) not in _cache:
        for nome in FONTES[forte]:
            try:
                _cache[tam, forte] = ImageFont.truetype(nome, tam)
                break
            except OSError:
                pass
        else:
            _cache[tam, forte] = ImageFont.load_default(size=tam)
    return _cache[tam, forte]


def texto(d, xy, t, tam, cor=BRANCO, ancora="mm", forte=True, maximo=None):
    while maximo and tam > 18 and d.textlength(t, font=fonte(tam, forte)) > maximo:
        tam -= 2
    d.text(xy, t, font=fonte(tam, forte), fill=cor, anchor=ancora)


def fundo():
    """Degradê azul-escuro com um brilho suave no topo."""
    y = np.linspace(0, 1, H)[:, None, None]
    base = np.array((19, 26, 45)) * (1 - y) + np.array((7, 9, 16)) * y
    yy, xx = np.mgrid[0:H, 0:W]
    brilho = np.exp(-(((xx - W / 2) / 620.0) ** 2 + ((yy - 180) / 420.0) ** 2))[..., None]
    return Image.fromarray(np.uint8(np.clip(base + brilho * (10, 22, 46), 0, 255)))


def enquadrar(jogadores, mesa, largura, altura):
    """Recorte automático: mesa e jogadores, com folga (tira bordas, barras e placares)."""
    xs = [p[0] for p in mesa["pontos"]]
    ys = [p[1] for p in mesa["pontos"]]
    caixas = np.array([p["caixa"] for q in jogadores.values() for p in q.values()], float)
    x1, x2, y1, y2 = min(xs), max(xs), min(ys), max(ys)
    if len(caixas):
        x1, y1 = min(x1, np.percentile(caixas[:, 0], 3)), min(y1, np.percentile(caixas[:, 1], 3))
        x2, y2 = max(x2, np.percentile(caixas[:, 2], 97)), max(y2, np.percentile(caixas[:, 3], 97))
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    lr, ar = (x2 - x1) * 1.3, (y2 - y1) * 1.25
    if largura >= altura:                    # horizontal: proporção entre 4:3 e 16:9
        lr, ar = max(lr, ar * 4 / 3), max(ar, lr * 9 / 16)
    lr, ar = min(lr, largura), min(ar, altura)
    x0 = int(np.clip(cx - lr / 2, 0, largura - lr))
    y0 = int(np.clip(cy - ar / 2, 0, altura - ar))
    return x0, y0, int(lr), int(ar)


def brilho_rastro(q, pontos):
    """Rastro luminoso: desenha pequeno, borra e soma ao quadro."""
    if len(pontos) < 2:
        return q
    h, w = q.shape[:2]
    camada = np.zeros((h // 4, w // 4, 3), np.uint8)
    for i in range(1, len(pontos)):
        a, b, k = pontos[i - 1][0], pontos[i][0], pontos[i][1]
        cv2.line(camada, (int(a[0] / 4), int(a[1] / 4)), (int(b[0] / 4), int(b[1] / 4)),
                 (int(40 * k), int(190 * k), int(255 * k)), max(1, int(5 * k * w / 1920)), cv2.LINE_AA)
    halo = cv2.resize(cv2.GaussianBlur(camada, (0, 0), 3), (w, h))
    q = cv2.addWeighted(q, 1.0, halo, 1.6, 0)
    for i in range(1, len(pontos)):
        a, b, k = pontos[i - 1][0], pontos[i][0], pontos[i][1]
        cv2.line(q, tuple(map(int, a)), tuple(map(int, b)), (int(180 * k), 245, 255),
                 max(1, int(6 * k * w / 1920)), cv2.LINE_AA)
    return q


class Gravador:
    """MP4 H.264, que toca em qualquer celular e navegador (cai para mp4v sem ffmpeg)."""

    def __init__(self, caminho, fps):
        try:
            import imageio_ffmpeg
            self.p = subprocess.Popen(
                [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                 "-s", f"{W}x{H}", "-r", f"{fps:.3f}", "-i", "-", "-c:v", "libx264", "-preset", "medium",
                 "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", caminho], stdin=subprocess.PIPE)
            self.cv = None
        except ImportError:
            self.p, self.cv = None, cv2.VideoWriter(caminho, cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))

    def write(self, img):
        if self.p:
            self.p.stdin.write(img.tobytes())
        else:
            self.cv.write(cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR))

    def release(self):
        if self.p:
            self.p.stdin.close()
            if self.p.wait():
                raise SystemExit("O ffmpeg não conseguiu gravar o vídeo.")
        else:
            self.cv.release()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", nargs="?", default="clip.mp4")
    ap.add_argument("--vencedor", choices=["perto", "longe", "esquerda", "direita"])
    a = ap.parse_args()
    P = json.load(open("partida.json", encoding="utf-8"))
    pos = {int(k): v for k, v in json.load(open("bola.json"))["posicoes"].items()}
    jog = json.load(open("jogadores.json"))
    mesa = json.load(open("mesa.json"))
    Hm = np.float32(mesa["H"])
    fim_vista = mesa.get("vista") == "fundo"
    # automático; se partida.json trouxer "quiques"/"batidas", vale a sua correção
    auto_b, auto_q = detectar(pos, mesa)
    quiques = P.get("quiques") or auto_q
    batidas = P.get("batidas") or auto_b
    nomes = P["nomes"]
    LADOS = ("PERTO", "LONGE") if "PERTO" in nomes else ("ESQUERDA", "DIREITA")
    COR = {LADOS[0]: AMARELO, LADOS[1]: AZUL}
    curtos = P.get("curtos", nomes)
    tem_placar = "pontos" in P

    cap = cv2.VideoCapture(a.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    largura, altura = int(cap.get(3)), int(cap.get(4))
    x0, y0, lr, ar = P.get("recorte") or enquadrar(jog, mesa, largura, altura)

    topo = 390
    esc = min(1040 / lr, 880 / ar)
    vl, va = int(lr * esc) // 2 * 2, int(ar * esc) // 2 * 2
    vx = (W - vl) // 2
    mascara = Image.new("L", (vl, va), 0)
    ImageDraw.Draw(mascara).rounded_rectangle((0, 0, vl - 1, va - 1), 30, 255)
    my = topo + va + 175                      # mesinha
    mh = H - my - 95
    mw = int(mh * 1.525 / 2.74)
    mx = (W - mw) // 2
    lateral = mx - 80                         # largura dos cartões dos jogadores

    base = fundo()
    d = ImageDraw.Draw(base)
    texto(d, (W / 2, 62), "RAIO-X DO RALI", 30, CINZA)
    d.rounded_rectangle((W / 2 - 46, 90, W / 2 + 46, 96), 3, AZUL)

    def lugar_quique(q):
        c, l = cv2.perspectiveTransform(np.float32([[pos[q]]]), Hm)[0][0]
        c, l = float(np.clip(c / 2.74, 0, 1)), float(np.clip(l / 1.525, 0, 1))
        return (l, 1 - c) if fim_vista else (l, 1 - c), LADOS[0] if c < 0.5 else LADOS[1]

    def placar(d, pontos, sets):
        for i, lado in enumerate(LADOS):
            y = 180 + i * 108
            d.rounded_rectangle((40, y - 48, 1040, y + 48), 26, CARTAO)
            d.rounded_rectangle((62, y - 24, 74, y + 24), 6, COR[lado])
            texto(d, (100, y), nomes[lado], 46, ancora="lm", maximo=600)
            if tem_placar:
                if P.get("saca") == lado:
                    d.ellipse((745, y - 10, 765, y + 10), fill=COR[lado])
                texto(d, (845, y), str(sets[lado]), 46, CINZA)
                d.rounded_rectangle((910, y - 40, 1024, y + 40), 18, COR[lado])
                texto(d, (967, y), str(pontos[lado]), 56, (10, 12, 20))

    def mesinha(d, x, y, l, h, f, marcas):
        d.rounded_rectangle((x, y, x + l, y + h), 14, (18, 66, 120), outline=BRANCO, width=4)
        d.line((x + l / 2, y + 4, x + l / 2, y + h - 4), fill=(120, 150, 200), width=2)
        d.line((x - 16, y + h / 2, x + l + 16, y + h / 2), fill=BRANCO, width=6)
        for n, q in enumerate(marcas):
            (u, v), dono = lugar_quique(q)
            px, py = x + u * l, y + v * h
            novo = f - q
            if 0 <= novo < 14:
                r = 16 + novo * 3
                d.ellipse((px - r, py - r, px + r, py + r), outline=COR[dono], width=3)
            d.ellipse((px - 15, py - 15, px + 15, py + 15), fill=COR[dono], outline=BRANCO, width=3)
            texto(d, (px, py), str(n + 1), 18, (10, 12, 20))

    saida = Gravador("vertical.mp4", fps)
    f, pessoas, tela = 0, {}, None
    while True:
        ok, q = cap.read()
        if not ok:
            break
        pessoas = jog.get(str(f), pessoas)
        rastro = [(pos[g], 1 - (f - g) / 12) for g in range(f - 11, f + 1) if g in pos]
        q = brilho_rastro(q, rastro)
        escala_px = largura / 1920
        if f in pos:
            cv2.circle(q, tuple(map(int, pos[f])), max(5, int(16 * escala_px)), (0, 235, 255), 3, cv2.LINE_AA)
        for m in quiques:
            if m in pos and 0 <= f - m < 14:
                k = (18 + 4 * (f - m)) * escala_px
                cv2.ellipse(q, tuple(map(int, pos[m])), (int(k), int(k / 2)), 0, 0, 360, (255, 255, 255), 2, cv2.LINE_AA)

        tela = base.copy()
        rec = cv2.resize(q[y0:y0 + ar, x0:x0 + lr], (vl, va), interpolation=cv2.INTER_AREA)
        d = ImageDraw.Draw(tela)
        d.rounded_rectangle((vx - 4, topo - 4, vx + vl + 4, topo + va + 4), 34, LINHA)
        tela.paste(Image.fromarray(cv2.cvtColor(rec, cv2.COLOR_BGR2RGB)), (vx, topo), mascara)
        for lado, p in pessoas.items():
            cx = (p["caixa"][0] + p["caixa"][2]) / 2
            tx, ty = vx + (cx - x0) * esc, topo + (p["caixa"][1] - y0) * esc - 24
            if vx + 90 < tx < vx + vl - 90 and topo + 22 < ty < topo + va - 22:
                meia = d.textlength(curtos[lado], font=fonte(24)) / 2 + 14
                d.rounded_rectangle((tx - meia, ty - 19, tx + meia, ty + 19), 19, COR[lado])
                texto(d, (tx, ty), curtos[lado], 24, (10, 12, 20))
        placar(d, P.get("pontos"), P.get("sets"))

        dados = [("GOLPES", str(sum(b[0] <= f for b in batidas))), ("QUIQUES", str(sum(m <= f for m in quiques))),
                 ("TEMPO", f"{f / fps:.1f}s")]
        y = topo + va + 30
        for i, (rotulo, valor) in enumerate(dados):
            x = 40 + i * 340
            d.rounded_rectangle((x, y, x + 320, y + 112), 24, CARTAO)
            texto(d, (x + 160, y + 46), valor, 60)
            texto(d, (x + 160, y + 92), rotulo, 20, CINZA)
        mesinha(d, mx, my, mw, mh, f, [m for m in quiques if m <= f and m in pos])
        for lado, x in ((LADOS[0], 40), (LADOS[1], W - 40 - lateral)):
            y = my + mh / 2 - 130
            d.rounded_rectangle((x, y, x + lateral, y + 260), 28, CARTAO)
            texto(d, (x + lateral / 2, y + 48), curtos[lado], 34, COR[lado], maximo=lateral - 24)
            texto(d, (x + lateral / 2, y + 142), str(sum(b[0] <= f and b[1] == lado for b in batidas)), 100)
            texto(d, (x + lateral / 2, y + 222), "golpes", 26, CINZA, forte=False)
        texto(d, (W / 2, H - 45), "onde a bola quicou", 28, CINZA, forte=False)
        saida.write(tela)
        if f == min(P.get("foto", total // 2), max(total - 1, 0)):
            tela.save("previa.png")
        f += 1
        if f % 30 == 0:
            print(f"progresso {f}/{total}", flush=True)

    pontos, sets, fim_de_set = dict(P.get("pontos", {})), dict(P.get("sets", {})), False
    if tem_placar and a.vencedor:
        v = a.vencedor.upper()
        pontos[v] += 1
        outro = LADOS[1] if v == LADOS[0] else LADOS[0]
        fim_de_set = pontos[v] >= 11 and pontos[v] - pontos[outro] >= 2
        sets[v] += fim_de_set
    fim = base.copy()
    d = ImageDraw.Draw(fim)
    if tem_placar:
        placar(d, pontos, sets)
    titulo = "FIM DE SET" if fim_de_set else "RESUMO DO RALI"
    texto(d, (W / 2, 480), titulo, 56)
    if a.vencedor:
        v = a.vencedor.upper()
        texto(d, (W / 2, 560), f"Ponto de {nomes[v]}", 40, COR[v], maximo=1000)
    for i, (rotulo, valor) in enumerate((("golpes", len(batidas)), ("quiques", len(quiques)),
                                         ("segundos", f"{f / fps:.1f}"))):
        x = 40 + i * 340
        d.rounded_rectangle((x, 640, x + 320, 860), 28, CARTAO)
        texto(d, (x + 160, 735), str(valor), 100)
        texto(d, (x + 160, 825), rotulo, 30, CINZA, forte=False)
    mesinha(d, W // 2 - 240, 930, 480, 862, 10 ** 9, [m for m in quiques if m in pos])
    texto(d, (W / 2, H - 45), "onde a bola quicou", 28, CINZA, forte=False)
    for _ in range(int(fps * 3)):
        saida.write(fim)
    saida.release()
    print(f"vertical.mp4 pronto ({f} quadros + resumo).")


if __name__ == "__main__":
    main()
