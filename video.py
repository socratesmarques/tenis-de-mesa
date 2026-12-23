"""Vídeo pronto para publicar, em quatro formatos (veja TAMANHOS). Lê bola.json, jogadores.json, mesa.json e partida.json.
Uso: python video.py clip.mp4 [--formato horizontal] [--vencedores 1,2]"""
import argparse, csv, json, os, subprocess
from functools import lru_cache
import cv2
import numpy as np
from PIL import Image, ImageDraw
import arte
from arte import AMARELO, BOLA, BRANCO, MENTA, PISO, TINTA, contagens, fonte, texto
from estabilizar import em_paralelo
from eventos import detectar, ralis as separar_ralis

TAMANHOS = {"vertical": (1080, 1920), "horizontal": (1920, 1080), "transmissao": (1920, 1080), "quadrado": (1080, 1080)}
SEGUNDOS_DO_REPLAY, SEGUNDOS_DO_RESUMO, GOLPES_PARA_REPLAY = 3.2, 5, 4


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
    em metros, quem fez cada ponto). Lado, aqui, é a pessoa que começou o vídeo naquela ponta da mesa: num ponto
    "trocado" os dois já mudaram de lado, e as batidas vão para a pessoa certa."""
    with open("pontos.json") as fh:
        p = json.load(fh)
    lista, vencedores = p["pontos"], []
    if os.path.isfile("pontos_meus.json") and os.path.getmtime("pontos_meus.json") >= os.path.getmtime("pontos.json"):
        with open("pontos_meus.json") as fh:   # a pessoa conferiu: tirou o que não era ponto, marcou os que faltavam
            lista = json.load(fh)["pontos"]
        vencedores = [r["vencedor"] for r in lista]
    onde = {q["quadro"]: (q["x"], q["y"]) for r in p["pontos"] for q in r["quiques"] if q["x"] is not None}
    return ({int(k): v for k, v in p["posicoes"].items()},
            [{"ini": r["ini"], "fim": r["fim"], "batidas": [[f, lados[l ^ bool(r.get("trocado"))]] for f, l in r["batidas"]],
              "quiques": [q if isinstance(q, int) else q["quadro"] for q in r["quiques"]],
              **{k: r[k] for k in ("trocado", "placar", "sets", "set", "saca") if r.get(k) is not None}} for r in lista], onde, vencedores)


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
        area = {"vertical": (0, 306, W, 880), "horizontal": (0, 0, 1340, H), "quadrado": (0, 0, W, 610)}[formato]
    if formato == "vertical":
        area = (0, 306, W, min(880, round(W * ar / lr)))
    vx, topo, vl, va = area if formato == "transmissao" else caber(area, lr / ar)
    vl, va = vl // 2 * 2, va // 2 * 2
    esc = vl / lr
    if formato == "vertical":
        y = area[1] + area[3] + 44
        l_placar, l_numeros = (58, 56, 964, 200), (30, y, 1020, 150)
        l_mesa = caber((84, y + 200, 912, H - y - 270), prop)
    elif formato == "horizontal":
        l_placar, l_numeros = (1404, 64, 454, 216), (1376, 340, 508, 130)
        l_mesa = caber((1404, 530, 454, 484), prop)
    elif formato == "quadrado":
        l_placar, l_numeros = (52, 662, 476, 190), (24, 894, 540, 134)
        l_mesa = caber((606, 648, 434, 388), prop)
    else:
        l_placar, l_numeros = (76, H - 60 - 172, 610, 172), None
        l_mesa = caber((W - 76 - 400, H - 60 - 320, 400, 320), prop)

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
    if P.get("troca_em") and len(ralis) > P["troca_em"]:        # os dois podem ter trocado de lado no meio: melhor sem nome do que no jogador errado
        nomes = curtos = dict(zip(LADOS, ("Perto", "Fundo") if "PERTO" in LADOS else ("Esquerda", "Direita")))
        P["eu"] = LADOS[0]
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
    trocado = [bool(r.get("trocado")) for r in ralis]
    do_rali = {q: n for n, r in enumerate(ralis) for q in r["quiques"]}
    todos_quiques = [q for r in dentro for q in r["quiques"] if q in onde]
    if any(r.get("set") != ralis[0].get("set") for r in ralis):      # mais de um set: quem saca é o que a imagem mostrou em cada ponto
        saques = [LADOS[r["saca"] ^ trocado[n]] if "saca" in r and tem_placar else None for n, r in enumerate(ralis)] + [None]
    eu = LADOS.index(P["eu"]) if P.get("eu") in LADOS else 0           # quem fica em cima no placar, embaixo na mesa e em amarelo
    ORDEM = (LADOS[eu], LADOS[1 - eu])
    COR = {ORDEM[0]: AMARELO, ORDEM[1]: MENTA}
    girada = lambda n: bool(eu ^ trocado[n])                          # estou na ponta de lá da imagem neste ponto?
    base = Image.new("RGB", (W, H), PISO)

    def na_imagem(q):
        """Onde desenhar o quique na mesinha, que fica na mesma posição da mesa do vídeo, e a pessoa do lado em que caiu."""
        c, l = float(np.clip(onde[q][0] / 2.74, 0, 1)), float(np.clip(onde[q][1] / 1.525, 0, 1))
        return (l, 1 - c) if fim_vista else (c, 1 - l), LADOS[(c >= 0.5) ^ trocado[do_rali.get(q, 0)]]

    def comigo_embaixo(q):
        """O mesmo quique na mesa em pé, comigo embaixo em todos os sets."""
        c, l = float(np.clip(onde[q][0] / 2.74, 0, 1)), float(np.clip(onde[q][1] / 1.525, 0, 1))
        u, v = l if fim_vista else 1 - l, 1 - c
        return (1 - u, 1 - v) if girada(do_rali.get(q, 0)) else (u, v)

    def fundura(q):
        return min(1.0, abs(onde[q][0] / 2.74 - 0.5) * 2), na_imagem(q)[1]

    def estado(n, depois):
        """Pontos e sets antes ou depois do ponto n."""
        r = ralis[n]
        if not r.get("placar"):
            return placar_apos(pontos0, sets0, vencedores[:n + depois], LADOS)
        p, s, quem = dict(zip(LADOS, r["placar"])), dict(zip(LADOS, r["sets"])), LADOS[vencedores[n] - 1] if vencedores[n] else None
        if not depois or not quem:
            return p, s, False
        p[quem] += 1
        acabou = p[quem] >= 11 and p[quem] - p[LADOS[1 - LADOS.index(quem)]] >= 2 or n + 1 < len(ralis) and ralis[n + 1].get("set") != r.get("set")
        s[quem] += acabou
        return p, s, acabou

    def linhas(n, depois):
        p, s, _ = estado(n, depois)
        return [(nomes[l], COR[l], s[l], p[l], saques[n] == l) for l in ORDEM]

    # o calor vai se formando na mesinha: em cada ponto ela já mostra os quiques dos anteriores
    calores, juntos = {}, []
    for n, r in enumerate(ralis):
        if n not in fora:
            calores[n] = arte.medir_calor(juntos)
            juntos += [comigo_embaixo(q) for q in r["quiques"] if q in onde]

    @lru_cache(4)                                  # numa partida inteira são mais de cem: guarda só os que estão em uso
    def fundo(n):
        """O que não muda durante o ponto: o placar de antes dele e a mesinha com o calor até ali."""
        tela = base.copy()
        if formato != "transmissao":
            arte.placar_na_mesa(tela, l_placar, linhas(n, False), tem_placar)
        arte.mesa_de_cima(tela, l_mesa, fim_vista)
        arte.pintar_calor(tela, l_mesa, calores[n], fim_vista, girada=girada(n), cor=arte.MESA_MARCADA)
        return tela

    de_quem = lambda l: f"golpes de {curtos[l]}" if curtos[l] not in ("Esquerda", "Direita", "Perto", "Fundo") else f"golpes, {curtos[l].lower()}"

    def desenhar(item):
        """Um quadro do vídeo pronto. Não depende dos outros: roda em paralelo. `parte`: entre um quadro e o seguinte, no replay."""
        f, q, atual, pessoas, parte, replay = item
        rali = ralis[atual]
        batidas, quiques = rali["batidas"], rali["quiques"]
        rastro = [(pos[g], 1 - (f - g) / 12) for g in range(f - 11, f + 1) if g in pos]
        bola = pos.get(f)
        if parte and f in pos and f + 1 in pos:
            bola = [a + (b - a) * parte for a, b in zip(pos[f], pos[f + 1])]
            rastro.append((bola, 1))
        q = brilho_rastro(q, rastro)
        escala_px = largura / 1920
        if bola:
            cv2.circle(q, tuple(map(int, bola)), max(5, int(16 * escala_px)), (0, 165, 255), 3, cv2.LINE_AA)
        for m in quiques:
            if m in pos and 0 <= f - m < 14:
                k = (18 + 4 * (f - m)) * escala_px
                cv2.ellipse(q, tuple(map(int, pos[m])), (int(k), int(k / 2)), 0, 0, 360, (255, 255, 255), 2, cv2.LINE_AA)

        tela = fundo(atual).copy()
        rec = cv2.resize(q[y0:y0 + ar, x0:x0 + lr], (vl, va), interpolation=cv2.INTER_AREA if esc < 1 else cv2.INTER_CUBIC)
        if formato == "transmissao":               # aqui a mesinha e o placar ficam por cima da imagem
            mesinha, tela = tela.crop(cheia(l_mesa)), Image.fromarray(cv2.cvtColor(rec, cv2.COLOR_BGR2RGB))
            tela.paste(mesinha, cheia(l_mesa)[:2])
        else:
            tela.paste(Image.fromarray(cv2.cvtColor(rec, cv2.COLOR_BGR2RGB)), (vx, topo))
        d = ImageDraw.Draw(tela)
        for ponta, p in pessoas.items():
            quem = LADOS[LADOS.index(ponta) ^ trocado[atual]]
            cx = (p["caixa"][0] + p["caixa"][2]) / 2
            tx, ty = vx + (cx - x0) * esc, topo + (p["caixa"][1] - y0) * esc - 26
            meia = d.textlength(curtos[quem], font=fonte(30)) / 2 + 12
            if vx + meia < tx < vx + vl - meia and topo + 24 < ty < topo + va - 24:
                d.rectangle((tx - meia, ty - 19, tx + meia, ty + 19), fill=COR[quem])
                texto(d, (tx, ty), curtos[quem], 30, TINTA)
        depois = f >= rali["fim"] or replay
        if depois or formato == "transmissao":
            virada = None if replay or not depois or not vencedores[atual] else (ORDEM.index(LADOS[vencedores[atual] - 1]), (f - rali["fim"]) / fps)
            arte.placar_na_mesa(tela, l_placar, linhas(len(ralis) - 1 if replay else atual, depois), tem_placar, virada)
        aviso = (("Replay do maior rali" if varios else "Replay lento") if replay else f"Set {rali['set']}, ponto {sum(rali['placar']) + 1}" if rali.get("placar")
                 else f"Ponto {atual + 1} de {len(ralis)}" if varios else "")
        if aviso:                                  # etiqueta no canto do vídeo
            meia = d.textlength(aviso, font=fonte(36)) + 36
            canto = (vx, topo) if formato != "transmissao" else (76, 48)
            d.rectangle((canto[0], canto[1], canto[0] + meia, canto[1] + 58), fill=BOLA if replay else PISO)
            texto(d, (canto[0] + 18, canto[1] + 29), aviso, 36, TINTA if replay else BRANCO, ancora="lm")
        if l_numeros:
            tempo = max(0, min(f, rali["fim"]) - rali["ini"]) / fps if varios else f / fps
            contagens(d, l_numeros, [(de_quem(l), str(sum(b[0] <= f and b[1] == l for b in batidas)), COR[l]) for l in ORDEM]
                      + [("segundos", f"{tempo:.1f}".replace(".", ","), BRANCO)])
        x, y, l, h = l_mesa
        r = max(12, round(max(l, h) * 0.034))
        for n, m in enumerate([m for m in quiques if m <= f and m in onde]):
            (u, v), dono = na_imagem(m)
            px, py = x + u * l, y + v * h
            if 0 <= f - m < 14:
                arte.anel(tela, px, py, r + (f - m) * r * 0.2, 4, COR[dono], 1 - (f - m) / 14)
            arte.bola_numerada(tela, d, px, py, r, n + 1, COR[dono])
        return f, atual, tela

    def cheia(regiao):
        """A mesinha com um pedaço do piso em volta, onde cabe a rede, que passa dos lados."""
        x, y, l, h = regiao
        s = max(8, round(max(l, h) * 0.028)) + 10
        return x - s, y - s, x + l + s, y + h + s

    # o rali com mais golpes passa de novo no fim, em câmera lenta
    n_melhor = max((n for n in range(len(ralis)) if n not in fora), key=lambda n: (len(ralis[n]["batidas"]), -n))
    melhor, guardados = ralis[n_melhor], []
    tem_replay = len(melhor["batidas"]) >= GOLPES_PARA_REPLAY
    replay_de = max(melhor["ini"], melhor["fim"] - round(SEGUNDOS_DO_REPLAY * fps))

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
            if tem_replay and replay_de <= f <= melhor["fim"]:
                guardados.append((f, cv2.imencode(".jpg", q, [cv2.IMWRITE_JPEG_QUALITY, 95])[1], pessoas))
            atual = next((n for ini, fim, n in faixas if ini <= f <= fim), None)
            if atual is not None:
                yield f, q, atual, pessoas, 0, False
            f += 1
            lidos[0] = f
            if f % 30 == 0:
                print(f"progresso {f}/{total}", flush=True)

    def quadros_do_replay():
        """Cada quadro duas vezes, a segunda já a meio caminho do seguinte: metade da velocidade, sem tranco."""
        for (f, jpg, pessoas), seguinte in zip(guardados, guardados[1:] + [None]):
            q = cv2.imdecode(jpg, cv2.IMREAD_COLOR)
            yield f, q.copy(), n_melhor, pessoas, 0, True
            if seguinte:
                yield f, cv2.addWeighted(q, 0.5, cv2.imdecode(seguinte[1], cv2.IMREAD_COLOR), 0.5, 0), n_melhor, pessoas, 0.5, True

    saida = Gravador("vertical.mp4", fps, W, H)
    de_abertura = round(arte.SEGUNDOS_DA_ABERTURA * fps)
    chamados, cores = [curtos[l] if len(nomes[l]) > 14 else nomes[l] for l in ORDEM], [COR[l] for l in ORDEM]
    for tela in em_paralelo(lambda k: arte.abertura(k / (de_abertura - 1), W, H, chamados, cores, P.get("legenda", "")), range(de_abertura)):
        saida.write(tela)
    escritos, inicios, lidos = 0, {}, [0]
    cortina, passagem = max(4, round(0.34 * fps)), max(4, round(0.3 * fps))
    so_o_video = (vx, topo, vx + vl, topo + va)
    ultima, antes, desde = None, None, 0
    for f, atual, tela in em_paralelo(desenhar, quadros_do_video()):
        if atual != antes:                         # a rede varre a imagem de um ponto para o outro, sem gastar tempo do vídeo
            saindo, antes, desde = ultima.crop(so_o_video) if ultima else None, atual, 0
        desde += 1
        if atual == min(inicios or [atual]) and f == (ralis[atual]["ini"] + ralis[atual]["fim"]) // 2:
            tela.save("previa.png")
        if saindo is None and desde < cortina:
            tela = arte.abrir_cortina(tela, desde / cortina)
        elif saindo is not None and desde < passagem:
            tela.paste(arte.passar_a_rede(saindo, tela.crop(so_o_video), desde / passagem), (vx, topo))
        inicios.setdefault(atual, round((de_abertura + escritos) / fps, 2))     # onde o ponto começa no vídeo
        saida.write(tela)
        ultima = tela
        escritos += 1
    f, desde, replay_em = lidos[0], 0, None
    if tem_replay and guardados:
        saindo, replay_em = ultima.crop(so_o_video), round((de_abertura + escritos) / fps, 2)
        for _, _, tela in em_paralelo(desenhar, quadros_do_replay()):
            desde += 1
            if desde < passagem:
                tela.paste(arte.passar_a_rede(saindo, tela.crop(so_o_video), desde / passagem), (vx, topo))
            saida.write(tela)

    _, _, fim_de_set = estado(len(ralis) - 1, True)
    golpes = sum(len(r["batidas"]) for r in dentro)
    if varios:
        titulo = "Fim de set" if fim_de_set else "Resumo do jogo"
        numeros = (("pontos", len(dentro)), ("golpes", golpes), ("maior rali", max(len(r["batidas"]) for r in dentro)))
    else:
        titulo = f"Ponto de {curtos[LADOS[vencedores[0] - 1]]}" if vencedores[0] else "Resumo do ponto"
        numeros = (("golpes", golpes), ("quiques", len(todos_quiques)), ("segundos", max(0, ralis[0]["fim"] - ralis[0]["ini"]) / fps))
    final = [linha[:4] + (False,) for linha in linhas(len(ralis) - 1, True)]
    calor = arte.medir_calor([comigo_embaixo(q) for q in todos_quiques])
    bolas = None if varios else [(*comigo_embaixo(q), COR[na_imagem(q)[1]]) for q in todos_quiques]
    pintar = lambda s: arte.resumo(s, W, H, formato, titulo, final, tem_placar, numeros, calor, bolas, P.get("legenda", ""))
    mexendo = round(1.8 * fps)
    for tela in em_paralelo(lambda k: pintar(k / fps), range(mexendo)):
        saida.write(tela)
    parada = pintar(9)
    parada.save("resumo.png", optimize=True)
    for _ in range(round(SEGUNDOS_DO_RESUMO * fps) - mexendo):
        saida.write(parada)
    saida.release()
    numeros = estatisticas(ralis, fora, vencedores, saques, fundura, onde, LADOS)
    planilha("estatisticas.csv", numeros, nomes, ralis, fora, vencedores, saques, fps)
    no_video = {n: round((min(fim, total - 1) - ini + 1) / fps, 2) for ini, fim, n in faixas}
    with open("resumo.json", "w", encoding="utf-8") as fh:
        resumo = [{"de": round(r["ini"] / fps, 2), "ate": round(r["fim"] / fps, 2), "inicio": inicios.get(n), "no_video": no_video.get(n), "entra": n not in fora, "golpes": len(r["batidas"]),
                   "quiques": len(r["quiques"]), "duracao": round((r["fim"] - r["ini"]) / fps, 1)}
                  for n, r in enumerate(ralis)]
        json.dump({"trechos": [[ini, fim] for ini, fim, _ in faixas], "fps": fps, "recorte": [x0, y0, lr, ar], "manual": bool(marcados), "formato": formato, "ralis": resumo, "nomes": [nomes[l] for l in LADOS], "vencedores": vencedores,
                   "estatisticas": [{"nome": nomes[l], **numeros[l]} for l in ORDEM], "placar": bool(tem_placar),
                   "inteiro": escritos == f, "abertura": round(de_abertura / fps, 3), "replay": {"ponto": n_melhor + 1, "inicio": replay_em} if replay_em else None}, fh, ensure_ascii=False)
    print(f"vertical.mp4 pronto ({len(dentro)} ponto(s), {escritos} quadros + resumo).")


if __name__ == "__main__":
    main()
