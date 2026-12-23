"""Vídeo vertical 1080x1920. Lê bola.json, jogadores.json, mesa.json e partida.json.
Uso: python video.py clip.mp4 [--vencedor perto|longe|esquerda|direita]"""
import argparse, csv, json, os, subprocess
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from estabilizar import em_paralelo
from eventos import detectar, ralis as separar_ralis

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
                 "-s", f"{W}x{H}", "-r", f"{fps:.3f}", "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart", caminho], stdin=subprocess.PIPE)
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


def placar_apos(inicial, sets, vencedores, lados):
    """Aplica os pontos em ordem; fecha o set em 11 com 2 de vantagem e zera o próximo."""
    pontos, sets, fim_de_set = dict(inicial), dict(sets), False
    for v in vencedores:
        if fim_de_set:
            pontos, fim_de_set = {l: 0 for l in lados}, False
        if v not in (1, 2):
            continue
        quem, outro = lados[v - 1], lados[2 - v]
        pontos[quem] += 1
        if pontos[quem] >= 11 and pontos[quem] - pontos[outro] >= 2:
            sets[quem] += 1
            fim_de_set = True
    return pontos, sets, fim_de_set


def sacador(inicial, primeiro, vencedores, lados):
    """Quem saca o ponto seguinte a `vencedores`: troca a cada 2 pontos, a cada 1 depois do 10-10
    e a cada set. None quando não dá para saber (falta dizer quem fez algum ponto)."""
    if primeiro not in lados or any(v not in (1, 2) for v in vencedores):
        return None
    vez = lambda n: (n // 2 if n < 20 else n) % 2         # 0: quem abriu o set sacando
    abriu = (lados.index(primeiro) + vez(sum(inicial.values()))) % 2
    pontos = dict(inicial)
    for v in vencedores:
        quem, outro = lados[v - 1], lados[2 - v]
        pontos[quem] += 1
        if pontos[quem] >= 11 and pontos[quem] - pontos[outro] >= 2:
            pontos, abriu = {l: 0 for l in lados}, 1 - abriu
    return lados[(abriu + vez(sum(pontos.values()))) % 2]


def estatisticas(ralis, fora, vencedores, saques, lugar, pos, lados):
    """Números de cada jogador, só com os pontos que entram no vídeo. `lugar` diz onde a bola
    quicou: (distância da rede, de 0 a 1; lado em que caiu)."""
    e = {l: {"pontos": 0, "golpes": 0, "curtas": 0, "medias": 0, "longas": 0, "saques": 0, "saques_ganhos": 0}
         for l in lados}
    for n, r in enumerate(ralis):
        if n in fora:
            continue
        quem = lados[vencedores[n] - 1] if vencedores[n] in (1, 2) else None
        if quem:
            e[quem]["pontos"] += 1
        if quem and saques[n]:
            e[saques[n]]["saques"] += 1
            e[saques[n]]["saques_ganhos"] += quem == saques[n]
        for _, lado in r["batidas"]:
            e[lado]["golpes"] += 1
        for q in r["quiques"]:
            if q in pos:
                fundura, caiu = lugar(q)
                autor = lados[1 - lados.index(caiu)]      # caiu de um lado: veio do outro
                e[autor]["curtas" if fundura < 1 / 3 else "medias" if fundura < 2 / 3 else "longas"] += 1
    return e


def planilha(caminho, numeros, nomes, ralis, fora, vencedores, saques, fps):
    """CSV que o Excel em português abre direto (ponto e vírgula, vírgula decimal)."""
    decimal = lambda v: f"{v:.2f}".replace(".", ",")
    with open(caminho, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["Jogador", "Pontos", "Golpes", "Bolas curtas", "Bolas médias", "Bolas longas",
                    "Pontos sacando", "Ganhos no saque"])
        for lado, e in numeros.items():
            w.writerow([nomes[lado], *e.values()])
        w.writerow([])
        w.writerow(["Ponto", "Começo (s)", "Fim (s)", "Golpes", "Quiques", "Saque", "Vencedor", "No vídeo"])
        lados = list(numeros)
        for n, r in enumerate(ralis):
            w.writerow([n + 1, decimal(r["ini"] / fps), decimal(r["fim"] / fps), len(r["batidas"]), len(r["quiques"]),
                        nomes.get(saques[n], ""), nomes[lados[vencedores[n] - 1]] if vencedores[n] else "",
                        "não" if n in fora else "sim"])


def trechos_dos_ralis(ralis, fps, total, cortes):
    """Melhores momentos: cada rali com um respiro antes e depois, sem atravessar cortes."""
    faixas = []
    for n, r in enumerate(ralis):
        ini = max([0, r["ini"] - int(fps * 1.2)] + [c for c in cortes if c <= r["ini"]])
        fim = min([total - 1, r["fim"] + int(fps * 0.8)] + [c - 1 for c in cortes if c > r["fim"]])
        if faixas:
            ini = max(ini, faixas[-1][1] + 1)
        faixas.append((ini, fim, n))
    return faixas


def ralis_marcados(texto_, pos, mesa, fps, total):
    """Pontos marcados à mão na página: "início-fim,início-fim" em segundos do clipe."""
    ralis = []
    for parte in texto_.split(","):
        try:
            de, ate = (float(v) for v in parte.split("-"))
        except ValueError:
            continue
        ini, fim = max(0, round(de * fps)), min(total - 1, round(ate * fps))
        if ralis:
            ini = max(ini, ralis[-1]["fim"] + 1)
        if fim > ini:
            batidas, quiques = detectar({f: p for f, p in pos.items() if ini <= f <= fim}, mesa)
            ralis.append({"ini": ini, "fim": fim, "batidas": batidas, "quiques": quiques})
    return ralis


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", nargs="?", default="clip.mp4")
    ap.add_argument("--vencedores", default="", help="quem fez cada ponto, ex.: 1,2,0 (0 = não sei)")
    ap.add_argument("--fora", default="", help="pontos que não entram no vídeo, ex.: 2,5")
    ap.add_argument("--trechos", default="", help='pontos marcados à mão, em segundos: "3.5-9,20-31"')
    a = ap.parse_args()
    P = json.load(open("partida.json", encoding="utf-8"))
    pos = {int(k): v for k, v in json.load(open("bola.json"))["posicoes"].items()}
    jog = json.load(open("jogadores.json"))
    mesa = json.load(open("mesa.json"))
    Hm = np.float32(mesa["H"])
    fim_vista = mesa.get("vista") == "fundo"
    nomes = P["nomes"]
    LADOS = ("PERTO", "LONGE") if "PERTO" in nomes else ("ESQUERDA", "DIREITA")
    COR = {LADOS[0]: AMARELO, LADOS[1]: AZUL}
    curtos = P.get("curtos", nomes)
    vencedores = [int(v) if v in ("1", "2") else 0 for v in a.vencedores.split(",") if v != ""]
    tem_placar = "pontos" in P or any(vencedores)
    pontos0 = P.get("pontos", {l: 0 for l in LADOS})
    sets0 = P.get("sets", {l: 0 for l in LADOS})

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

    cortes = []
    if os.path.isfile("clip.json"):
        with open("clip.json") as fh:
            cortes = json.load(fh).get("cortes", [])
    marcados = ralis_marcados(a.trechos, pos, mesa, fps, total)
    ralis = marcados or separar_ralis(pos, mesa, fps, cortes)
    if not marcados and len(ralis) == 1 and (P.get("batidas") or P.get("quiques")):     # correção manual
        ralis[0]["batidas"] = P.get("batidas") or ralis[0]["batidas"]
        ralis[0]["quiques"] = P.get("quiques") or ralis[0]["quiques"]
    varios = len(ralis) > 1
    if marcados:                               # vale exatamente o que a pessoa marcou
        faixas = [(r["ini"], r["fim"], n) for n, r in enumerate(ralis)]
    else:
        faixas = trechos_dos_ralis(ralis, fps, total, cortes) if varios else [(0, total - 1, 0)]
    fora = {int(v) - 1 for v in a.fora.split(",") if v.isdigit()}
    if len(fora & set(range(len(ralis)))) == len(ralis):
        fora = set()
    dentro = [r for n, r in enumerate(ralis) if n not in fora]
    meios = {(r["ini"] + r["fim"]) // 2: n for n, r in enumerate(ralis)}
    faixas = [x for x in faixas if x[2] not in fora]
    vencedores = (vencedores + [0] * len(ralis))[:len(ralis)]
    # ponto fora do vídeo e sem dono costuma ser alarme falso: não conta na troca de saque
    valem = lambda ate: [v for n, v in enumerate(vencedores[:ate]) if v or n not in fora]
    saques = [sacador(pontos0, P.get("saca"), valem(n), LADOS) for n in range(len(ralis) + 1)]
    todos_quiques = [q for r in dentro for q in r["quiques"] if q in pos]
    if not fim_vista:                          # câmera de lado: mesinha deitada
        mh = min(423, H - 95 - my - 175)
        mw = int(mh * 2.74 / 1.525)
        mx = (W - mw) // 2
        lateral = 320

    base = fundo()
    d = ImageDraw.Draw(base)
    texto(d, (W / 2, 62), "RAIO-X DO RALI", 30, CINZA)
    d.rounded_rectangle((W / 2 - 46, 90, W / 2 + 46, 96), 3, AZUL)

    def lugar_quique(q):
        c, l = cv2.perspectiveTransform(np.float32([[pos[q]]]), Hm)[0][0]
        c, l = float(np.clip(c / 2.74, 0, 1)), float(np.clip(l / 1.525, 0, 1))
        return ((l, 1 - c) if fim_vista else (c, 1 - l)), LADOS[0] if c < 0.5 else LADOS[1]

    def fundura(q):
        c = float(cv2.perspectiveTransform(np.float32([[pos[q]]]), Hm)[0][0][0]) / 2.74
        return min(1.0, abs(c - 0.5) * 2), LADOS[0] if c < 0.5 else LADOS[1]

    def placar(d, pontos, sets, saca=None):
        for i, lado in enumerate(LADOS):
            y = 180 + i * 108
            d.rounded_rectangle((40, y - 48, 1040, y + 48), 26, CARTAO)
            d.rounded_rectangle((62, y - 24, 74, y + 24), 6, COR[lado])
            texto(d, (100, y), nomes[lado], 46, ancora="lm", maximo=600)
            if tem_placar:
                if saca == lado:
                    d.ellipse((745, y - 10, 765, y + 10), fill=COR[lado])
                texto(d, (845, y), str(sets[lado]), 46, CINZA)
                d.rounded_rectangle((910, y - 40, 1024, y + 40), 18, COR[lado])
                texto(d, (967, y), str(pontos[lado]), 56, (10, 12, 20))

    def mesinha(d, x, y, l, h, f, marcas, numeros=True):
        d.rounded_rectangle((x, y, x + l, y + h), 14, (18, 66, 120), outline=BRANCO, width=4)
        central = (120, 150, 200)
        if fim_vista:
            d.line((x + l / 2, y + 4, x + l / 2, y + h - 4), fill=central, width=2)
            d.line((x - 16, y + h / 2, x + l + 16, y + h / 2), fill=BRANCO, width=6)
        else:
            d.line((x + 4, y + h / 2, x + l - 4, y + h / 2), fill=central, width=2)
            d.line((x + l / 2, y - 16, x + l / 2, y + h + 16), fill=BRANCO, width=6)
        for n, q in enumerate(marcas):
            (u, v), dono = lugar_quique(q)
            px, py = x + u * l, y + v * h
            novo = f - q
            if not numeros:
                d.ellipse((px - 9, py - 9, px + 9, py + 9), fill=COR[dono], outline=BRANCO, width=2)
                continue
            if 0 <= novo < 14:
                r = 16 + novo * 3
                d.ellipse((px - r, py - r, px + r, py + r), outline=COR[dono], width=3)
            d.ellipse((px - 15, py - 15, px + 15, py + 15), fill=COR[dono], outline=BRANCO, width=3)
            texto(d, (px, py), str(n + 1), 18, (10, 12, 20))

    def desenhar(item):
        """Um quadro do vídeo vertical. Não depende dos outros: roda em paralelo."""
        f, q, atual, pessoas = item
        rali = ralis[atual]
        batidas, quiques = rali["batidas"], rali["quiques"]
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
        feitos = atual + (1 if f >= rali["fim"] else 0)
        pontos, sets, _ = placar_apos(pontos0, sets0, vencedores[:feitos], LADOS)
        if varios:
            texto(d, (W / 2, 118), f"PONTO {atual + 1} DE {len(ralis)}", 22, BRANCO)
        placar(d, pontos, sets, saques[atual])

        dados = [("GOLPES", str(sum(b[0] <= f for b in batidas))), ("QUIQUES", str(sum(m <= f for m in quiques))),
                 ("TEMPO", f"{max(0, min(f, rali['fim']) - rali['ini']) / fps if varios else f / fps:.1f}s")]
        y = topo + va + 30
        for i, (rotulo, valor) in enumerate(dados):
            x = 40 + i * 340
            d.rounded_rectangle((x, y, x + 320, y + 112), 24, CARTAO)
            texto(d, (x + 160, y + 46), valor, 60)
            texto(d, (x + 160, y + 92), rotulo, 20, CINZA)
        mesinha(d, mx, my, mw, mh, f, [m for m in quiques if m <= f and m in pos])
        for i, lado in enumerate(LADOS):
            if fim_vista:                      # cartões ao lado da mesa
                x, y, alto = (40, W - 40 - lateral)[i], my + mh / 2 - 130, 260
            else:                              # cartões embaixo da mesa
                x, y, alto = (W / 2 - lateral - 15, W / 2 + 15)[i], my + mh + 24, 150
            d.rounded_rectangle((x, y, x + lateral, y + alto), 28, CARTAO)
            meus = str(sum(b[0] <= f and b[1] == lado for b in batidas))
            texto(d, (x + lateral / 2, y + alto * 0.19), curtos[lado], 34, COR[lado], maximo=lateral - 24)
            texto(d, (x + lateral / 2, y + alto * 0.56), meus, 100 if fim_vista else 64)
            texto(d, (x + lateral / 2, y + alto * 0.86), "golpes", 26, CINZA, forte=False)
        texto(d, (W / 2, H - 45), "onde a bola quicou", 28, CINZA, forte=False)
        return f, atual, tela

    def quadros_do_video():
        pessoas, f = {}, 0
        while True:
            ok, q = cap.read()
            if not ok:
                return
            pessoas = jog.get(str(f), pessoas)
            if f in meios:                     # miniatura de cada ponto, para a página
                cv2.imwrite(f"rali_{meios[f] + 1}.jpg",
                            cv2.resize(q[y0:y0 + ar, x0:x0 + lr], (320, round(320 * ar / lr))))
            atual = next((n for ini, fim, n in faixas if ini <= f <= fim), None)
            if atual is not None:
                yield f, q, atual, pessoas
            f += 1
            lidos[0] = f
            if f % 30 == 0:
                print(f"progresso {f}/{total}", flush=True)

    saida = Gravador("vertical.mp4", fps)
    escritos, inicios, lidos = 0, {}, [0]
    for f, atual, tela in em_paralelo(desenhar, quadros_do_video()):
        inicios.setdefault(atual, round(escritos / fps, 2))     # onde o ponto começa no vídeo
        saida.write(tela)
        if atual == min(inicios) and f == (ralis[atual]["ini"] + ralis[atual]["fim"]) // 2:
            tela.save("previa.png")
        escritos += 1
    f = lidos[0]

    pontos, sets, fim_de_set = placar_apos(pontos0, sets0, vencedores, LADOS)
    fim = base.copy()
    d = ImageDraw.Draw(fim)
    if tem_placar:
        placar(d, pontos, sets)
    golpes = sum(len(r["batidas"]) for r in dentro)
    if varios:
        titulo = "FIM DE SET" if fim_de_set else "RESUMO DO JOGO"
        numeros = (("pontos", len(dentro)), ("golpes", golpes), ("maior rali", max(len(r["batidas"]) for r in dentro)))
    else:
        titulo = "FIM DE SET" if fim_de_set else "RESUMO DO RALI"
        numeros = (("golpes", golpes), ("quiques", len(todos_quiques)), ("segundos", f"{f / fps:.1f}"))
    texto(d, (W / 2, 480), titulo, 56)
    if not varios and vencedores[0]:
        lado = LADOS[vencedores[0] - 1]
        texto(d, (W / 2, 560), f"Ponto de {nomes[lado]}", 40, COR[lado], maximo=1000)
    for i, (rotulo, valor) in enumerate(numeros):
        x = 40 + i * 340
        d.rounded_rectangle((x, 640, x + 320, 860), 28, CARTAO)
        texto(d, (x + 160, 735), str(valor), 100)
        texto(d, (x + 160, 825), rotulo, 30, CINZA, forte=False)
    if fim_vista:
        mesinha(d, W // 2 - 240, 930, 480, 862, 10 ** 9, todos_quiques, numeros=not varios)
    else:
        mesinha(d, 40, 1000, 1000, 557, 10 ** 9, todos_quiques, numeros=not varios)
    texto(d, (W / 2, H - 45), "onde a bola quicou", 28, CINZA, forte=False)
    for _ in range(int(fps * 3)):
        saida.write(fim)
    saida.release()
    numeros = estatisticas(ralis, fora, vencedores, saques, fundura, pos, LADOS)
    planilha("estatisticas.csv", numeros, nomes, ralis, fora, vencedores, saques, fps)
    no_video = {n: round((min(fim, total - 1) - ini + 1) / fps, 2) for ini, fim, n in faixas}
    with open("resumo.json", "w", encoding="utf-8") as fh:
        resumo = [{"de": round(r["ini"] / fps, 2), "ate": round(r["fim"] / fps, 2), "inicio": inicios.get(n), "no_video": no_video.get(n), "entra": n not in fora, "golpes": len(r["batidas"]),
                   "quiques": len(r["quiques"]), "duracao": round((r["fim"] - r["ini"]) / fps, 1)}
                  for n, r in enumerate(ralis)]
        json.dump({"trechos": [[ini, fim] for ini, fim, _ in faixas], "fps": fps, "manual": bool(marcados), "ralis": resumo, "nomes": [nomes[l] for l in LADOS], "vencedores": vencedores,
                   "estatisticas": [{"nome": nomes[l], **numeros[l]} for l in LADOS],
                   "inteiro": escritos == f}, fh, ensure_ascii=False)
    print(f"vertical.mp4 pronto ({len(dentro)} ponto(s), {escritos} quadros + resumo).")


if __name__ == "__main__":
    main()
