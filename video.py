"""Vídeo pronto para publicar, em quatro formatos (veja TAMANHOS). Lê bola.json, jogadores.json, mesa.json e partida.json.
Uso: python video.py clip.mp4 [--formato horizontal] [--vencedores 1,2]"""
import argparse, csv, json, os, subprocess
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from estabilizar import em_paralelo
from eventos import detectar, ralis as separar_ralis

TAMANHOS = {"vertical": (1080, 1920), "horizontal": (1920, 1080), "transmissao": (1920, 1080), "quadrado": (1080, 1080)}
# as cores do ginásio: piso vermelho, mesa azul com linhas brancas, bola laranja
PISO, FUNDO_CARTAO, MESA, LINHA_MESA = (150, 48, 42), (112, 32, 30), (22, 84, 148), (120, 160, 205)
BRANCO, CLARO, TINTA = (255, 255, 255), (244, 208, 200), (24, 20, 24)
AMARELO, MENTA = (255, 205, 60), (150, 235, 215)   # os dois jogadores
AQUI = os.path.dirname(os.path.abspath(__file__))
FONTES = {True: [os.path.join(AQUI, "fontes", "BarlowCondensed-SemiBold.ttf"), "arialbd.ttf", "DejaVuSans-Bold.ttf"],
          False: [os.path.join(AQUI, "fontes", "BarlowCondensed-Medium.ttf"), "arial.ttf", "DejaVuSans.ttf"]}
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


def enquadrar_16_9(recorte, largura, altura):
    """Aumenta o recorte até 16:9, sem sair do quadro (para a tela cheia)."""
    x, y, l, a = recorte
    a = min(altura, max(a, l * 9 / 16))
    l = min(largura, a * 16 / 9)
    a = l * 9 / 16
    cx, cy = x + recorte[2] / 2, y + recorte[3] / 2
    return int(np.clip(cx - l / 2, 0, largura - l)), int(np.clip(cy - a / 2, 0, altura - a)), int(l), int(a)


def caber(regiao, proporcao):
    """Maior retângulo com essa proporção (largura/altura) no meio da região."""
    x, y, l, a = regiao
    nl = min(l, a * proporcao)
    na = nl / proporcao
    return round(x + (l - nl) / 2), round(y + (a - na) / 2), round(nl), round(na)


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
                 (int(30 * k), int(140 * k), int(255 * k)), max(1, int(5 * k * w / 1920)), cv2.LINE_AA)
    halo = cv2.resize(cv2.GaussianBlur(camada, (0, 0), 3), (w, h))
    q = cv2.addWeighted(q, 1.0, halo, 1.6, 0)
    for i in range(1, len(pontos)):
        a, b, k = pontos[i - 1][0], pontos[i][0], pontos[i][1]
        cv2.line(q, tuple(map(int, a)), tuple(map(int, b)), (int(140 * k), 200, 255),
                 max(1, int(6 * k * w / 1920)), cv2.LINE_AA)
    return q


class Gravador:
    """MP4 H.264, que toca em qualquer celular e navegador (cai para mp4v sem ffmpeg)."""

    def __init__(self, caminho, fps, W, H):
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


def pontos_achados(lados):
    """O que o pontos.py achou, nos nomes de lado usados aqui: (posições da bola, pontos, onde cada quique caiu
    em metros, quem fez cada ponto)."""
    with open("pontos.json") as fh:
        p = json.load(fh)
    lista, vencedores = p["pontos"], []
    if os.path.isfile("pontos_meus.json") and os.path.getmtime("pontos_meus.json") >= os.path.getmtime("pontos.json"):
        with open("pontos_meus.json") as fh:   # a pessoa conferiu: tirou o que não era ponto, marcou os que faltavam
            lista = json.load(fh)["pontos"]
        vencedores = [r["vencedor"] for r in lista]
    onde = {q["quadro"]: (q["x"], q["y"]) for r in p["pontos"] for q in r["quiques"] if q["x"] is not None}
    return ({int(k): v for k, v in p["posicoes"].items()},
            [{"ini": r["ini"], "fim": r["fim"], "batidas": [[f, lados[l]] for f, l in r["batidas"]],
              "quiques": [q if isinstance(q, int) else q["quadro"] for q in r["quiques"]]} for r in lista], onde, vencedores)


def estatisticas(ralis, fora, vencedores, saques, lugar, pos, lados):
    """Números de cada jogador, só com os pontos que entram no vídeo. `lugar` diz onde a bola
    quicou: (distância da rede, de 0 a 1; lado em que caiu). `pos`: os quiques de lugar conhecido."""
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
    ap.add_argument("--formato", default="vertical", choices=list(TAMANHOS))
    ap.add_argument("--vencedores", default="", help="quem fez cada ponto, ex.: 1,2,0 (0 = não sei)")
    ap.add_argument("--fora", default="", help="pontos que não entram no vídeo, ex.: 2,5")
    ap.add_argument("--trechos", default="", help='pontos marcados à mão, em segundos: "3.5-9,20-31"')
    a = ap.parse_args()
    formato = a.formato
    W, H = TAMANHOS[formato]
    P = json.load(open("partida.json", encoding="utf-8"))
    pos = {int(k): v for k, v in json.load(open("bola.json"))["posicoes"].items()}
    jog = json.load(open("jogadores.json"))
    mesa = json.load(open("mesa.json"))
    Hm = np.float32(mesa["H"])
    fim_vista = mesa.get("vista") == "fundo"
    nomes = P["nomes"]
    LADOS = ("PERTO", "LONGE") if "PERTO" in nomes else ("ESQUERDA", "DIREITA")
    COR = {LADOS[0]: AMARELO, LADOS[1]: MENTA}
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

    # onde fica cada coisa: (x, y, largura, altura)
    prop = 1.525 / 2.74 if fim_vista else 2.74 / 1.525
    if formato in ("transmissao", "quadrado"):
        x0, y0, lr, ar = enquadrar_16_9((x0, y0, lr, ar), largura, altura)
    if formato == "transmissao":
        area = (0, 0, W, H)
    else:
        area = {"vertical": (0, 300, W, 880), "horizontal": (0, 0, 1340, H), "quadrado": (0, 0, W, 610)}[formato]
    if formato == "vertical":
        area = (0, 300, W, min(880, round(W * ar / lr)))
    vx, topo, vl, va = area if formato == "transmissao" else caber(area, lr / ar)
    vl, va = vl // 2 * 2, va // 2 * 2
    esc = vl / lr
    cartoes = None
    if formato == "vertical":
        l_placar, y = (40, 56, 1000, 104), area[1] + area[3] + 36
        l_numeros = (40, y, 1000, 120)
        y += 156
        if fim_vista:                          # jogadores dos dois lados da mesa em pé
            l_mesa = caber((330, y, 420, H - y - 56), prop)
            cartoes = [(40, y + 60, 260, 230), (780, y + 60, 260, 230)]
        else:                                  # jogadores embaixo da mesa deitada
            l_mesa = caber((60, y + 10, 960, H - y - 250), prop)
            cartoes = [(40, H - 206, 490, 150), (550, H - 206, 490, 150)]
    elif formato == "horizontal":
        l_placar, l_numeros = (1380, 48, 500, 92), (1380, 268, 500, 112)
        l_mesa = caber((1380, 420, 500, 440), prop)
        cartoes = [(1380, 892, 242, 140), (1638, 892, 242, 140)]
    elif formato == "quadrado":
        l_placar, l_numeros = (36, 646, 620, 100), (36, 884, 620, 150)
        l_mesa = caber((700, 646, 344, 388), prop)
    else:
        l_placar, l_numeros = (56, H - 56 - 164, 640, 78), None
        l_mesa = caber((W - 56 - 420, H - 56 - 330, 420, 330), prop)

    cortes = []
    if os.path.isfile("clip.json"):
        with open("clip.json") as fh:
            cortes = json.load(fh).get("cortes", [])
    achados, onde = [], {}
    if os.path.isfile("pontos.json"):          # a bola já escolhida e os pontos separados pela regra do jogo
        pos, achados, onde, donos = pontos_achados(LADOS)
        if any(donos) and not any(vencedores):
            vencedores, tem_placar = donos, True
    marcados = ralis_marcados(a.trechos, pos, mesa, fps, total)
    ralis = marcados or achados or separar_ralis(pos, mesa, fps, cortes)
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
    for q in {q for r in ralis for q in r["quiques"] if q in pos} - set(onde):
        onde[q] = tuple(map(float, cv2.perspectiveTransform(np.float32([[pos[q]]]), Hm)[0][0]))
    todos_quiques = [q for r in dentro for q in r["quiques"] if q in onde]
    base = Image.new("RGB", (W, H), PISO)
    def lugar_quique(q):
        c, l = float(np.clip(onde[q][0] / 2.74, 0, 1)), float(np.clip(onde[q][1] / 1.525, 0, 1))
        return ((l, 1 - c) if fim_vista else (c, 1 - l)), LADOS[0] if c < 0.5 else LADOS[1]

    def fundura(q):
        c = onde[q][0] / 2.74
        return min(1.0, abs(c - 0.5) * 2), LADOS[0] if c < 0.5 else LADOS[1]

    def placar(d, regiao, pontos, sets, saca=None):
        """Uma linha por jogador: cor, nome, quem saca, sets e pontos."""
        x, y, larg, alto = regiao
        for i, lado in enumerate(LADOS):
            y1 = y + i * (alto + 6)
            meio = y1 + alto / 2
            d.rectangle((x, y1, x + larg, y1 + alto), fill=FUNDO_CARTAO)
            d.rectangle((x, y1, x + 12, y1 + alto), fill=COR[lado])
            livre = larg - 60 - (alto * 2.6 if tem_placar else 0)
            texto(d, (x + 36, meio), nomes[lado], round(alto * 0.58), ancora="lm", maximo=livre)
            if tem_placar:
                if saca == lado:               # a bola fica com quem saca
                    r, cx = alto * 0.11, x + larg - alto * 2.25
                    d.ellipse((cx - r, meio - r, cx + r, meio + r), fill=(255, 150, 40))
                texto(d, (x + larg - alto * 1.6, meio), str(sets[lado]), round(alto * 0.56), CLARO)
                d.rectangle((x + larg - alto * 1.15, y1, x + larg, y1 + alto), fill=COR[lado])
                texto(d, (x + larg - alto * 0.575, meio), str(pontos[lado]), round(alto * 0.78), TINTA)

    def contagens(d, regiao, dados):
        """Números lado a lado, separados por um fio, como a linha central da mesa."""
        x, y, larg, alto = regiao
        passo = larg / len(dados)
        for i, (rotulo, valor) in enumerate(dados):
            cx = x + passo * (i + 0.5)
            if i:
                d.line((x + passo * i, y + alto * 0.12, x + passo * i, y + alto * 0.88), fill=CLARO, width=2)
            texto(d, (cx, y + alto * 0.38), valor, round(alto * 0.66), maximo=passo - 16)
            texto(d, (cx, y + alto * 0.86), rotulo, round(max(24, alto * 0.24)), CLARO, forte=False)

    def mesinha(d, regiao, f, marcas, numeros=True):
        x, y, l, h = regiao
        d.rectangle((x, y, x + l, y + h), fill=MESA, outline=BRANCO, width=5)
        if fim_vista:
            d.line((x + l / 2, y + 5, x + l / 2, y + h - 5), fill=LINHA_MESA, width=2)
            d.line((x - 14, y + h / 2, x + l + 14, y + h / 2), fill=BRANCO, width=6)
        else:
            d.line((x + 5, y + h / 2, x + l - 5, y + h / 2), fill=LINHA_MESA, width=2)
            d.line((x + l / 2, y - 14, x + l / 2, y + h + 14), fill=BRANCO, width=6)
        r = max(12, round(max(l, h) * 0.03))
        for n, q in enumerate(marcas):
            (u, v), dono = lugar_quique(q)
            px, py = x + u * l, y + v * h
            novo = f - q
            if not numeros:
                d.ellipse((px - r * 0.6, py - r * 0.6, px + r * 0.6, py + r * 0.6), fill=COR[dono])
                continue
            if 0 <= novo < 14:
                k = r + novo * r * 0.2
                d.ellipse((px - k, py - k, px + k, py + k), outline=COR[dono], width=3)
            d.ellipse((px - r, py - r, px + r, py + r), fill=COR[dono])
            texto(d, (px, py), str(n + 1), round(r * 1.5), TINTA)

    def desenhar(item):
        """Um quadro do vídeo pronto. Não depende dos outros: roda em paralelo."""
        f, q, atual, pessoas = item
        rali = ralis[atual]
        batidas, quiques = rali["batidas"], rali["quiques"]
        rastro = [(pos[g], 1 - (f - g) / 12) for g in range(f - 11, f + 1) if g in pos]
        q = brilho_rastro(q, rastro)
        escala_px = largura / 1920
        if f in pos:
            cv2.circle(q, tuple(map(int, pos[f])), max(5, int(16 * escala_px)), (0, 165, 255), 3, cv2.LINE_AA)
        for m in quiques:
            if m in pos and 0 <= f - m < 14:
                k = (18 + 4 * (f - m)) * escala_px
                cv2.ellipse(q, tuple(map(int, pos[m])), (int(k), int(k / 2)), 0, 0, 360, (255, 255, 255), 2, cv2.LINE_AA)

        tela = base.copy()
        rec = cv2.resize(q[y0:y0 + ar, x0:x0 + lr], (vl, va), interpolation=cv2.INTER_AREA if esc < 1 else cv2.INTER_CUBIC)
        tela.paste(Image.fromarray(cv2.cvtColor(rec, cv2.COLOR_BGR2RGB)), (vx, topo))
        d = ImageDraw.Draw(tela)
        for lado, p in pessoas.items():
            cx = (p["caixa"][0] + p["caixa"][2]) / 2
            tx, ty = vx + (cx - x0) * esc, topo + (p["caixa"][1] - y0) * esc - 26
            meia = d.textlength(curtos[lado], font=fonte(30)) / 2 + 12
            if vx + meia < tx < vx + vl - meia and topo + 24 < ty < topo + va - 24:
                d.rectangle((tx - meia, ty - 19, tx + meia, ty + 19), fill=COR[lado])
                texto(d, (tx, ty), curtos[lado], 30, TINTA)
        feitos = atual + (1 if f >= rali["fim"] else 0)
        pontos, sets, _ = placar_apos(pontos0, sets0, vencedores[:feitos], LADOS)
        placar(d, l_placar, pontos, sets, saques[atual])
        if varios:
            aviso = f"Ponto {atual + 1} de {len(ralis)}"
            if formato == "transmissao":
                texto(d, (l_placar[0] + 4, l_placar[1] - 26), aviso, 34, ancora="lm")
            else:                              # etiqueta no canto do vídeo
                meia = d.textlength(aviso, font=fonte(32)) + 32
                d.rectangle((vx, topo, vx + meia, topo + 52), fill=PISO)
                texto(d, (vx + 16, topo + 26), aviso, 32, ancora="lm")
        if l_numeros:
            tempo = max(0, min(f, rali["fim"]) - rali["ini"]) / fps if varios else f / fps
            contagens(d, l_numeros, [("golpes", str(sum(b[0] <= f for b in batidas))),
                                     ("quiques", str(sum(m <= f for m in quiques))), ("segundos", f"{tempo:.1f}".replace(".", ","))])
        mesinha(d, l_mesa, f, [m for m in quiques if m <= f and m in onde])
        for lado, regiao in zip(LADOS, cartoes or []):
            x, y, larg, alto = regiao
            meus = str(sum(b[0] <= f and b[1] == lado for b in batidas))
            d.rectangle((x, y, x + larg, y + 8), fill=COR[lado])
            texto(d, (x + larg / 2, y + alto * 0.26), curtos[lado], 38, COR[lado], maximo=larg - 16)
            texto(d, (x + larg / 2, y + alto * 0.68), meus + (" golpe" if meus == "1" else " golpes"), 54, maximo=larg - 16)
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

    saida = Gravador("vertical.mp4", fps, W, H)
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
    golpes = sum(len(r["batidas"]) for r in dentro)
    if varios:
        titulo = "Fim de set" if fim_de_set else "Resumo do jogo"
        numeros = (("pontos", len(dentro)), ("golpes", golpes), ("maior rali", max(len(r["batidas"]) for r in dentro)))
    else:
        titulo = "Fim de set" if fim_de_set else "Resumo do ponto"
        numeros = (("golpes", golpes), ("quiques", len(todos_quiques)), ("segundos", f"{f / fps:.1f}".replace(".", ",")))
    # título, placar, números e a mesa grande com todos os quiques
    xt, yt, tam, r_placar, r_numeros, r_mesa = {
        "vertical": (40, 110, 110, (40, 210, 1000, 104), (40, 510, 1000, 170), (80, 760, 920, 1040)),
        "horizontal": (80, 130, 120, (80, 250, 840, 110), (80, 610, 840, 190), (1060, 80, 760, 880)),
        "transmissao": (80, 130, 120, (80, 250, 840, 110), (80, 610, 840, 190), (1060, 80, 760, 880)),
        "quadrado": (40, 90, 90, (40, 170, 560, 96), (40, 480, 560, 150), (640, 60, 400, 900)),
    }[formato]
    texto(d, (xt, yt), titulo, tam, ancora="lm")
    placar(d, r_placar, pontos, sets)
    contagens(d, r_numeros, [(rotulo, str(valor)) for rotulo, valor in numeros])
    if not varios and vencedores[0]:
        lado = LADOS[vencedores[0] - 1]
        texto(d, (r_numeros[0], r_placar[1] + r_placar[3] * 2 + 46), f"Ponto de {nomes[lado]}", 48, COR[lado], ancora="lm",
              maximo=r_placar[2])
    alvo = caber(r_mesa, prop)
    mesinha(d, alvo, 10 ** 9, todos_quiques, numeros=not varios)
    texto(d, (alvo[0] + alvo[2] / 2, min(H - 26, alvo[1] + alvo[3] + 44)), "onde a bola quicou", 36, CLARO, forte=False)
    for _ in range(int(fps * 3)):
        saida.write(fim)
    saida.release()
    numeros = estatisticas(ralis, fora, vencedores, saques, fundura, onde, LADOS)
    planilha("estatisticas.csv", numeros, nomes, ralis, fora, vencedores, saques, fps)
    no_video = {n: round((min(fim, total - 1) - ini + 1) / fps, 2) for ini, fim, n in faixas}
    with open("resumo.json", "w", encoding="utf-8") as fh:
        resumo = [{"de": round(r["ini"] / fps, 2), "ate": round(r["fim"] / fps, 2), "inicio": inicios.get(n), "no_video": no_video.get(n), "entra": n not in fora, "golpes": len(r["batidas"]),
                   "quiques": len(r["quiques"]), "duracao": round((r["fim"] - r["ini"]) / fps, 1)}
                  for n, r in enumerate(ralis)]
        json.dump({"trechos": [[ini, fim] for ini, fim, _ in faixas], "fps": fps, "recorte": [x0, y0, lr, ar], "manual": bool(marcados), "formato": formato, "ralis": resumo, "nomes": [nomes[l] for l in LADOS], "vencedores": vencedores,
                   "estatisticas": [{"nome": nomes[l], **numeros[l]} for l in LADOS],
                   "inteiro": escritos == f}, fh, ensure_ascii=False)
    print(f"vertical.mp4 pronto ({len(dentro)} ponto(s), {escritos} quadros + resumo).")


if __name__ == "__main__":
    main()
