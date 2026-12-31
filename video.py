"""Vídeo pronto para publicar, em quatro formatos (veja TAMANHOS). Lê bola.json, jogadores.json, mesa.json e partida.json.
O som é posto depois, pelo som.py: aqui só se anota em que instante entra cada efeito e cada pedaço do som do jogo.
Uso: python video.py clip.mp4 [--formato horizontal] [--vencedores 1,2]"""
import argparse, csv, glob, json, os, subprocess, sys, threading
import math
from functools import lru_cache
import cv2
import numpy as np
import arte
from arte import BOLA, COMP, EU, LARG, OUTRO, TINTA
import ao_vivo
import velocidade
from eventos import detectar, ralis as separar_ralis
from trajeto import Camera

TAMANHOS = {"vertical": (1080, 1920), "horizontal": (1920, 1080), "transmissao": (1920, 1080), "quadrado": (1080, 1080)}
SEGUNDOS_DO_REPLAY, SEGUNDOS_DO_RESUMO, GOLPES_PARA_REPLAY = 2.8, 6, 3
ALVO = {"vertical": 0.74, "horizontal": 4 / 3, "transmissao": 16 / 9, "quadrado": 1.22}      # largura sobre altura que a imagem do jogo procura ter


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


def caixa_do_jogo(jogadores, mesa):
    """O retângulo em que cabem a mesa e os dois jogadores, sem os poucos quadros em que alguém correu para longe."""
    xs = [p[0] for p in mesa["pontos"]]
    ys = [p[1] for p in mesa["pontos"]]
    caixas = np.array([p["caixa"] for q in jogadores.values() for p in q.values()], float)
    x1, x2, y1, y2 = min(xs), max(xs), min(ys), max(ys)
    if len(caixas):
        x1, y1 = min(x1, np.percentile(caixas[:, 0], 3)), min(y1, np.percentile(caixas[:, 1], 3))
        x2, y2 = max(x2, np.percentile(caixas[:, 2], 97)), max(y2, np.percentile(caixas[:, 3], 97))
    return x1, y1, x2, y2


def enquadrar(jogadores, mesa, largura, altura):
    """Recorte com bastante folga, para rever cada ponto no site (tira bordas, barras e placares)."""
    x1, y1, x2, y2 = caixa_do_jogo(jogadores, mesa)
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    lr, ar = (x2 - x1) * 1.3, (y2 - y1) * 1.25
    if largura >= altura:                    # horizontal: proporção entre 4:3 e 16:9
        lr, ar = max(lr, ar * 4 / 3), max(ar, lr * 9 / 16)
    lr, ar = min(lr, largura), min(ar, altura)
    x0 = int(np.clip(cx - lr / 2, 0, largura - lr))
    y0 = int(np.clip(cy - ar / 2, 0, altura - ar))
    return x0, y0, int(lr), int(ar)


def enquadrar_de_perto(jogadores, mesa, largura, altura, alvo):
    """Recorte do vídeo pronto: o jogo o maior possível, com lugar para o nome em cima da cabeça. A proporção é a `alvo` se a imagem
    tiver de onde tirar; senão, a mais próxima que não corta ninguém."""
    x1, y1, x2, y2 = caixa_do_jogo(jogadores, mesa)
    precisa, alto = (x2 - x1) * 1.12, (y2 - y1) * 1.16
    ar = min(altura, max(alto, precisa / alvo))
    lr = min(largura, max(precisa, ar * alvo))
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2 - (y2 - y1) * 0.04
    return int(np.clip(cx - lr / 2, 0, largura - lr)), int(np.clip(cy - ar / 2, 0, altura - ar)), int(lr), int(ar)


def arrumar(formato, proporcao, pes, vista_de_tras, com_placar):
    """Onde fica cada coisa na tela: (x, y, largura, altura); nos números, (x, y, altura). `proporcao`: a do recorte do jogo; `pes`: em
    que parte da altura dele ficam os pés de quem está mais perto, que nada pode tapar. O painel sobe até ali, por cima do chão."""
    W, H = TAMANHOS[formato]
    par = lambda v: int(v) // 2 * 2
    if formato == "horizontal":                            # a imagem à esquerda, da altura da tela, e o painel do lado
        vl = min(1500, H * proporcao)
        va = par(min(H, vl / proporcao))
        vl = par(vl)
        x = vl + 34
        larg = min(560, W - 44 - x)
        return {"video": (0, (H - va) // 2, vl, va), "some": None, "placar": (x + 6, 60, larg - 12, 190 if com_placar else 150), "velocimetro": (x, 268, larg, 290),
                "golpes": (x + 6, 566, 76), "mesa": (x - 12, 656, larg + 24, 384)}
    if formato == "transmissao":
        hp = 168 if com_placar else 92
        y = H - 56 - hp - 22 - 206
        return {"video": (0, 0, W, H), "some": None, "placar": (64, H - 56 - hp, 560, hp), "chapa": (64, y, 560, 206), "golpes": (92, y + 40, 126),
                "velocimetro": (262, y + 8, 346, 190), "mesa": (W - 56 - 450, H - 40 - 300, 450, 300)}
    maior, sobe, painel = (1460, 260, 650) if formato == "vertical" else (900, 150, 292 if com_placar else 252)
    va = min(maior, W / proporcao)
    vl, va = par(min(W, va * proporcao)), par(va)
    y = round(min(max(pes * va + 16, va - sobe), va - 10, H - painel))
    onde = {"video": ((W - vl) // 2, 0, vl, va), "some": (max(0, y - 120), min(va, y + 40))}
    if formato == "quadrado":
        hp = 140 if com_placar else 88
        alto = min(126, H - 44 - hp - 26 - y)
        return {**onde, "placar": (50, H - 44 - hp, 548, hp), "golpes": (50, y, alto), "velocimetro": (250, y - 14, 330, alto + 26),
                "mesa": (640, y, 400, H - 36 - y)}
    hp = 184 if com_placar else 104
    onde["placar"], y = (70, y, W - 140, hp), y + hp + 44
    if vista_de_tras and H - y < 700:                      # a mesa vista de trás é quase quadrada: cabe ao lado dos números
        return {**onde, "velocimetro": (64, y - 14, 400, min(330, H - 190 - y)), "golpes": (74, min(y + 336, H - 178), 112), "mesa": (490, y - 10, 550, H - 60 - y)}
    return {**onde, "velocimetro": (64, y - 18, 430, 262), "golpes": (640, y + 34, 160), "mesa": (50, y + 256, W - 100, H - 70 - y - 256)}


def golpes_de(rali):
    """As batidas da troca de bola. O saque põe a bola em jogo e não conta como golpe."""
    return rali["batidas"][1:] if rali.get("com_saque") else rali["batidas"]


def escolher_replays(ralis, fora, mais_rapidas):
    """Os ralis que passam de novo em câmera lenta: os de mais golpes e, entre iguais, o da bola mais rápida. Um só num vídeo curto,
    até três numa partida inteira. O maior de todos vem primeiro."""
    servem = sorted((n for n, r in enumerate(ralis) if n not in fora and len(golpes_de(r)) >= GOLPES_PARA_REPLAY), key=lambda n: (-len(golpes_de(ralis[n])), -mais_rapidas[n], n))
    quantos = len(ralis) - len(fora)
    return servem[:1 if quantos < 8 else 2 if quantos < 20 else 3]


COR, CONTRASTE = 1.12, 1.07
REALCE = np.column_stack([CONTRASTE * (COR * np.eye(3)[::-1] + (1 - COR) * np.float64([[0.114, 0.587, 0.299]])), np.full(3, 112 * (1 - CONTRASTE))]).astype(np.float32)


def cores_do_video(quadro, onde=None):
    """A imagem do celular com um pouco mais de cor e de contraste. Já sai em RGB, escrita em `onde` se for dado."""
    return cv2.transform(quadro, REALCE, onde)


def ampliar(quadro, x, y, esc, larg, alto):
    """O pedaço da imagem que começa em (x, y), `esc` vezes maior. O começo pode cair no meio de um pixel: procura, um pouco antes, um
    pixel inteiro que depois de ampliado caia no lugar certo. Assim a câmera anda lisa, com a nitidez da conta boa e 6 vezes mais rápido."""
    def comeco(v):
        i = min(range(int(v), max(-1, int(v) - 24), -1), key=lambda i: abs((v - i) * esc - round((v - i) * esc)))
        return i, round((v - i) * esc)

    (a, ox), (b, oy) = comeco(x), comeco(y)
    pedaco = quadro[b:b + math.ceil((alto + oy) / esc) + 2, a:a + math.ceil((larg + ox) / esc) + 2]
    maior = cv2.resize(pedaco, None, fx=esc, fy=esc, interpolation=cv2.INTER_AREA if esc < 1 else cv2.INTER_CUBIC)[oy:oy + alto, ox:ox + larg]
    if maior.shape[:2] != (alto, larg):
        maior = cv2.copyMakeBorder(maior, 0, alto - maior.shape[0], 0, larg - maior.shape[1], cv2.BORDER_REPLICATE)
    return maior


def andar_da_imagem(a, b):
    """Para onde cada pedaço da imagem foi, de um quadro ao seguinte, medido numa cópia pequena."""
    p = min(1.0, 480 / a.shape[1])
    a, b = (cv2.cvtColor(cv2.resize(q, None, fx=p, fy=p, interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY) for q in (a, b))
    fluxo = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST).calc(a, b, None)
    return cv2.GaussianBlur(fluxo, (0, 0), 1.5)


def entre_dois(a, b, t, fluxo):
    """O quadro que a câmera não gravou, entre `a` e `b`: cada pedaço da imagem anda pelo caminho que fez."""
    (h, w), (hp, wp) = a.shape[:2], fluxo.shape[:2]
    escala = np.float32([w / wp, h / hp])
    chao = np.stack(np.meshgrid((np.arange(wp, dtype=np.float32) + 0.5) * escala[0] - 0.5, (np.arange(hp, dtype=np.float32) + 0.5) * escala[1] - 0.5), 2)
    levar = lambda q, anda: cv2.remap(q, cv2.resize(chao + fluxo * escala * np.float32(anda), (w, h), interpolation=cv2.INTER_LINEAR), None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return cv2.addWeighted(levar(a, -t), 1 - t, levar(b, 1 - t), t, 0)


class Leitor:
    """Os quadros do clipe por número. Em sequência é direto; para longe, salta."""

    def __init__(self, caminho):
        self.cap, self.vez, self.ultimo = cv2.VideoCapture(caminho), 0, None

    def ler(self, f):
        if self.ultimo and self.ultimo[0] == f:
            return self.ultimo[1]
        if not 0 <= f - self.vez <= 90:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, f)
            self.vez = f
        while self.vez < f and self.cap.grab():        # abrir a imagem custa mais do que pular
            self.vez += 1
        ok, q = self.cap.read()
        self.vez += 1
        if ok:
            self.ultimo = f, q
        elif not self.ultimo:
            raise SystemExit("Não consegui ler o vídeo estabilizado.")
        return self.ultimo[1]                          # o arquivo acabou um pouco antes do que dizia: fica o último quadro


def dividir(pesos, partes):
    """Corta a fila em pedaços seguidos de trabalho parecido. Devolve [(de, até), ...]."""
    soma = np.concatenate([[0], np.cumsum(pesos)])
    cortes = [int(np.searchsorted(soma, soma[-1] * k / partes)) for k in range(partes)] + [len(pesos)]
    return [(a, b) for a, b in zip(cortes, cortes[1:]) if b > a]


def rotulos(jogadores, pontas, total):
    """Onde fica o nome de cada jogador, sem tremer: a média de um instante em volta. {ponta: [meio, topo da cabeça, presença]} por quadro."""
    prontos = {}
    for ponta in pontas:
        v = np.zeros((total, 3), np.float32)
        for f, q in jogadores.items():
            if ponta in q and int(f) < total:
                x1, y1, x2, _ = q[ponta]["caixa"]
                v[int(f)] = (x1 + x2) / 2, y1, 1
        soma = cv2.blur(np.float32(v * v[:, 2:]).reshape(-1, 1, 3), (1, 9), borderType=cv2.BORDER_CONSTANT)[:, 0]
        prontos[ponta] = np.column_stack([soma[:, :2] / np.maximum(soma[:, 2:], 1e-6), soma[:, 2]])
    return prontos


# do vermelho, verde e azul para o brilho e as duas diferenças de cor que o vídeo guarda (BT.709, de 16 a 235)
BRILHO, CORES = np.float64([0.2126, 0.7152, 0.0722]), np.eye(3)
PARA_YUV = np.column_stack([np.stack([BRILHO * 219, (CORES[2] - BRILHO) / 1.8556 * 224, (CORES[0] - BRILHO) / 1.5748 * 224]) / 255, (16, 128, 128)])


class Gravador:
    """MP4 H.264, que toca em qualquer celular e navegador (cai para mp4v sem ffmpeg)."""

    def __init__(self, caminho, fps, W, H, sozinho=False):
        """`sozinho`: num núcleo só, quando há outros pedaços sendo gravados ao mesmo tempo."""
        try:
            import imageio_ffmpeg
            self.p = subprocess.Popen(
                [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709",
                 "-s", f"{W}x{H}", "-r", f"{fps:.3f}", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", *(["-threads", "1"] if sozinho else []),
                 "-crf", "19", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                 "-movflags", "+faststart", caminho], stdin=subprocess.PIPE)
            self.cv, self.planos = None, [np.zeros(t, np.uint8) for t in ((H, W, 3), (H, W), (H // 2, W // 2, 3))]      # a mesma memória para todos os quadros
        except ImportError:
            self.p, self.cv = None, cv2.VideoWriter(caminho, cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))

    def write(self, img):
        if self.p:                                 # a conversão de cor é feita aqui: o ffmpeg leva 5 vezes mais, e assim vai metade dos dados
            inteiro, brilho, meio = self.planos
            cv2.transform(np.asarray(img), PARA_YUV, inteiro)
            self.p.stdin.write(cv2.extractChannel(inteiro, 0, brilho))
            for cor in cv2.split(cv2.resize(inteiro, meio.shape[1::-1], meio, interpolation=cv2.INTER_AREA))[1:]:
                self.p.stdin.write(cor)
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


def quem_a_pessoa_disse(ralis, saques, lados):
    """Onde a pessoa corrigiu quem sacou, vale o que ela disse (None: não sabe), e não a conta de quem é a vez."""
    ditos = [(lados[r["saca"] ^ bool(r.get("trocado"))] if "saca" in r else None) if r.get("saque_dito") else s for r, s in zip(ralis, saques)]
    return ditos + saques[len(ditos):]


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
              **{k: r[k] for k in ("trocado", "placar", "sets", "set", "saca", "saque_dito") if r.get(k) is not None}} for r in lista], onde, vencedores)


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
        for _, lado in golpes_de(r):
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
                    "Pontos sacando", "Ganhos no saque", "Bola mais rápida (km/h, estimativa)"])
        for lado, e in numeros.items():
            w.writerow([nomes[lado], *e.values()])
        w.writerow([])
        w.writerow(["Ponto", "Começo (s)", "Fim (s)", "Golpes", "Quiques", "Saque", "Vencedor", "No vídeo"])
        lados = list(numeros)
        for n, r in enumerate(ralis):
            w.writerow([n + 1, decimal(r["ini"] / fps), decimal(r["fim"] / fps), len(golpes_de(r)), len(r["quiques"]),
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


def montar(args, partes, quantos, fps, tudo, tamanho):
    """Um processo por núcleo, cada um com o seu pedaço, e no fim eles são colados sem gravar de novo."""
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        exe, partes = None, 1
    if partes < 2:
        saida = Gravador("vertical.mp4", fps, *tamanho)
        for tela in tudo():
            saida.write(tela)
        return saida.release()
    for resto in glob.glob("pedaco_*.mp4"):            # de uma montagem que foi interrompida
        os.remove(resto)
    nomes, feitos, trava = [f"pedaco_{k + 1}.mp4" for k in range(partes)], [0], threading.Lock()
    obras = [subprocess.Popen([sys.executable, os.path.abspath(__file__), *args, f"--pedaco={k + 1}/{partes}"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                              env=dict(os.environ, PYTHONIOENCODING="utf-8", IMAGEIO_FFMPEG_EXE=exe)) for k in range(partes)]

    def acompanhar(obra, sobra):
        for linha in obra.stdout:
            if linha.startswith("feitos "):
                with trava:
                    feitos[0] += int(linha[7:])
                    print(f"progresso {min(feitos[0], quantos)}/{quantos}", flush=True)
            else:
                sobra.append(linha.rstrip())

    sobras = [[] for _ in obras]
    ouvintes = [threading.Thread(target=acompanhar, args=x, daemon=True) for x in zip(obras, sobras)]
    try:
        for o in ouvintes:
            o.start()
        for o in ouvintes:
            o.join()
        for obra, sobra in zip(obras, sobras):
            if obra.wait():
                raise SystemExit("\n".join(["A montagem parou no meio.", *sobra[-12:]]))
        with open("pedacos.txt", "w") as fh:
            fh.write("".join(f"file '{n}'\n" for n in nomes))
        if subprocess.run([exe, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "pedacos.txt", "-c", "copy", "-movflags", "+faststart", "vertical.mp4"]).returncode:
            raise SystemExit("O ffmpeg não conseguiu juntar o vídeo.")
    finally:
        for obra in obras:
            if obra.poll() is None:
                obra.kill()
                obra.wait()
        for n in [*nomes, "pedacos.txt"]:
            if os.path.exists(n):
                os.remove(n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", nargs="?", default="clip.mp4")
    ap.add_argument("--formato", default="vertical", choices=list(TAMANHOS))
    ap.add_argument("--vencedores", default="", help="quem fez cada ponto, ex.: 1,2,0 (0 = não sei)")
    ap.add_argument("--fora", default="", help="pontos que não entram no vídeo, ex.: 2,5")
    ap.add_argument("--trechos", default="", help='pontos marcados à mão, em segundos: "3.5-9,20-31"')
    ap.add_argument("--sem-video", action="store_true", help="só os números, a imagem do resumo e as miniaturas: o vídeo fica para depois")
    ap.add_argument("--pedaco", default="", help="uso interno: monta só uma parte do vídeo, ex.: 2/6")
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
    para_rever = P.get("recorte") or enquadrar(jog, mesa, largura, altura)
    if formato != "vertical":
        para_rever = enquadrar_16_9(para_rever, largura, altura)
    x0, y0, lr, ar = P.get("recorte") or enquadrar_de_perto(jog, mesa, largura, altura, ALVO[formato])
    if formato == "transmissao":
        x0, y0, lr, ar = enquadrar_16_9((x0, y0, lr, ar), largura, altura)

    cortes, tempos = [], []
    if os.path.isfile("clip.json"):
        with open("clip.json") as fh:
            clipe = json.load(fh)
            cortes, tempos = clipe.get("cortes", []), clipe.get("tempos") or []        # quando cada quadro foi filmado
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
    if P.get("troca_em") and len(ralis) > P["troca_em"] and not all("trocado" in r for r in ralis):        # os dois podem ter trocado de lado no meio: melhor sem nome do que no jogador errado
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
    saques = quem_a_pessoa_disse(ralis, saques, LADOS)
    eu = LADOS.index(P["eu"]) if P.get("eu") in LADOS else 0           # quem fica em cima no placar, embaixo na mesa e em dourado
    ORDEM = (LADOS[eu], LADOS[1 - eu])
    COR = {ORDEM[0]: EU, ORDEM[1]: OUTRO}
    girada = lambda n: bool(eu ^ trocado[n])                          # estou na ponta de lá da imagem neste ponto?
    ponta_de = lambda n, lado: LADOS.index(lado) ^ trocado[n]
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

    # um ponto começa com saque quando a primeira bola quica primeiro do lado de quem bateu
    for n, r in enumerate(ralis):
        quicou = next((q for q in r["quiques"] if q in onde and r["batidas"] and q > r["batidas"][0][0]), None)
        r["com_saque"] = quicou is not None and int(onde[quicou][0] >= COMP / 2) == ponta_de(n, r["batidas"][0][1])

    # o calor vai se formando na mesinha: em cada ponto ela já mostra os quiques dos anteriores
    calores, juntos = {}, []
    for n, r in enumerate(ralis):
        if n not in fora:
            calores[n] = arte.medir_calor(juntos)
            juntos += [comigo_embaixo(q) for q in r["quiques"] if q in onde]

    # cada quique em metros, a partir do meio da mesa, e o caminho da bola em cada ponto
    lado_y = -1 if fim_vista else 1
    no_meio = lambda q: (float(np.clip(onde[q][0], -0.05, COMP + 0.05)) - COMP / 2, lado_y * (float(np.clip(onde[q][1], -0.05, LARG + 0.05)) - LARG / 2))
    caminhos = [arte.Caminho([(f, ponta_de(n, l)) for f, l in r["batidas"]], [(q, *no_meio(q)) for q in r["quiques"] if q in onde], fps) for n, r in enumerate(ralis)]
    cores = [tuple(COR[LADOS[p ^ t]] for p in (0, 1)) for t in trocado]             # a cor de quem está em cada ponta, ponto a ponto
    autor = lambda n, q: cores[n][caminhos[n].de_quem(q)]                            # de quem é a bola que quicou aqui
    volta = np.linalg.inv(Hm)
    nomes_no_ar = rotulos(jog, LADOS, total)

    def medir_velocidades():
        """Os km/h de cada golpe e os de cada quadro, ponto por ponto. A montagem em pedaços lê o que já foi medido."""
        if a.pedaco and os.path.isfile("velocidades.json"):
            with open("velocidades.json") as fh:
                return json.load(fh)
        nada = {"golpes": [[None] * len(r["batidas"]) for r in ralis], "quadros": [None] * len(ralis)}
        if achados and not marcados:
            try:
                camera = Camera(mesa["pontos"], largura, altura)
                segundo = (lambda f: np.interp(f, np.arange(len(tempos)), tempos)) if len(tempos) >= total > 1 else (lambda f: np.float64(f) / fps)
                for n, r in enumerate(ralis):
                    golpes, voos = velocidade.medir_ponto(camera, pos, segundo, fps, [(f, ponta_de(n, l)) for f, l in r["batidas"]], [(q, *onde[q]) for q in r["quiques"] if q in onde])
                    ate = min(total - 1, r["fim"] + round(1.2 * fps))
                    marca = velocidade.curva(voos, segundo, fps, r["ini"], ate) if r["batidas"] and ate > r["ini"] else None
                    nada["golpes"][n] = [m and m["kmh"] for m in golpes]
                    nada["quadros"][n] = marca and [[round(float(v), 2) for v in c] for c in marca]
            except (cv2.error, TypeError, ValueError, np.linalg.LinAlgError):
                pass
        if not a.pedaco:
            with open("velocidades.json.part", "w") as fh:
                json.dump(nada, fh)
            os.replace("velocidades.json.part", "velocidades.json")
        return nada

    medidas = medir_velocidades()
    kmh, marcas = medidas["golpes"], [q and np.float64(q) for q in medidas["quadros"]]
    # a escala do velocímetro serve para o vídeo inteiro: vai até a dezena par logo acima da bola mais rápida
    pico = max([float(q[0].max()) for n, q in enumerate(marcas) if q is not None and n not in fora], default=0)
    teto = max(60, 20 * math.ceil((pico + 2) / 20))

    def marcando(n, t):
        """O que o velocímetro mostra no ponto `n`, no quadro `t`: (km/h agora, a maior até aqui, quanto a medida é firme)."""
        if marcas[n] is None:
            return 0.0, 0.0, 0.0
        i, (v, firme) = t - ralis[n]["ini"], marcas[n]
        em = lambda x: float(np.interp(i, np.arange(len(x)), x, left=0, right=0))
        return em(v), float(v[:int(max(0, min(i, len(v) - 1))) + 1].max()) if i >= 0 else 0.0, em(firme)

    mais_rapidas = [max([v for v in vs if v], default=0) for vs in kmh]

    def camera_da_mesinha():
        """A mesa desenhada fica no ângulo em que a câmera do vídeo vê a de verdade, só um pouco mais do alto. Em pé, no formato
        deitado: ali ela é vista de trás de mim."""
        try:
            x, y, z = Camera(mesa["pontos"], largura, altura).lugar - (COMP / 2, LARG / 2, 0)
            return math.degrees(math.atan2(lado_y * y, x)), float(np.clip(math.degrees(math.atan2(z, math.hypot(x, y))), 40, 58))
        except (cv2.error, TypeError, ValueError):
            return (180, 48) if fim_vista else (-90, 48)

    giro, subida = camera_da_mesinha()
    de_tras = formato == "horizontal"
    pes = (caixa_do_jogo(jog, mesa)[3] - y0) / ar
    L = arrumar(formato, lr / ar, pes, de_tras or abs(math.cos(math.radians(giro))) > 0.75, tem_placar)
    (vx, topo, vl, va), l_mesa, l_placar = L["video"], L["mesa"], L["placar"]
    mesinhas = [arte.Mesa(l_mesa, 180 * (1 - ponta) if de_tras else giro, 52 if de_tras else subida) for ponta in (0, 1)]
    mesinha = lambda n: mesinhas[girada(n)]
    um = cv2.VideoCapture(a.video)
    um.set(cv2.CAP_PROP_POS_FRAMES, (ralis[faixas[0][2]]["ini"] + ralis[faixas[0][2]]["fim"]) // 2)
    ok, q = um.read()
    retrato = cores_do_video(q[y0:y0 + ar, x0:x0 + lr] if ok else np.zeros((9, 16, 3), np.uint8))
    cenario = arte.cenario(retrato, W, H)
    base = arte.ambiente(retrato, W, H, (vx, topo, vl, va)) if formato != "transmissao" else np.zeros((H, W, 3), np.uint8)       # a luz do vídeo se espalha pelo fundo
    escuro = np.repeat(np.repeat(np.linspace(255, 70, 500).astype(np.uint8)[:, None], W, axis=1)[..., None], 3, axis=2)      # embaixo da imagem cheia, para ler o placar

    @lru_cache(4)                                  # numa partida inteira são mais de cem: guarda só os que estão em uso
    def fundo(n):
        """A mesinha com o calor até ali, que não muda durante o ponto: (x, y, imagem de 4 canais)."""
        largo = max(160, round(mesinha(n).metro() * LARG * 1.5))
        tampo = arte.riscar_tampo(largo)
        arte.pintar_calor(tampo, (0, 0, largo, tampo.shape[0]), calores[n], cor=arte.MESA_MARCADA)
        preto, branco = (np.full((H, W, 3), v, np.uint8) for v in (0, 255))        # desenhada no preto e no branco, sobra o que é dela
        for papel in (preto, branco):
            arte.por_mesa(papel, mesinha(n), tampo, eu ^ trocado[n])
        x, y = max(0, l_mesa[0] - 80), max(0, l_mesa[1] - 60)
        return x, y, np.ascontiguousarray(np.dstack([preto, 255 - cv2.subtract(branco, preto).min(axis=2)])[y:, x:])

    @lru_cache(8)
    def linhas(n, depois):
        p, s, _ = estado(n, depois)
        return [(nomes[l], COR[l], s[l], p[l], saques[n] == l) for l in ORDEM]

    def enquadre(n, quanto, k):
        """O pedaço da imagem que aparece no ponto `n`. No jogo a câmera chega devagar, `quanto` de 0 a 1; no replay ela vai até perto da
        bola, `k` de 0 a 1."""
        if k is None:
            z, m = 1 + 0.05 * arte.macio(quanto), 0.0
        else:
            m = arte.macio(k * 1.25)
            z = 1.05 + 0.25 * m
        l, h, (cx, cy) = lr / z, ar / z, perto_de(n) if k is not None else (0, 0)
        meio_x, meio_y, livre = x0 + lr / 2, y0 + ar / 2, (L["some"][0] / va if L["some"] else 1.0)       # no replay, o meio é o da parte que o painel não cobre
        return float(np.clip(meio_x + (cx - meio_x) * m - l / 2, x0, x0 + lr - l)), float(np.clip(meio_y + (cy - meio_y) * m - h * (0.5 + (livre / 2 - 0.5) * m), y0, y0 + ar - h)), l

    @lru_cache(4)
    def perto_de(n):
        """O meio do caminho da bola no trecho do ponto que passa de novo."""
        return np.median([pos[g] for g in range(replay_de(n), ralis[n]["fim"] + 1) if g in pos] or [(x0 + lr / 2, y0 + ar / 2)], axis=0)

    replay_de = lambda n: max(ralis[n]["ini"], ralis[n]["fim"] - round(SEGUNDOS_DO_REPLAY * fps))
    tela = np.zeros((H, W, 3), np.uint8)           # sempre a mesma: pedir memória nova a cada quadro custa caro
    trecho = {n: (ini, min(fim, total - 1)) for ini, fim, n in faixas}
    em_ordem = [n for _, _, n in faixas]
    ganhou = lambda n: LADOS[vencedores[n] - 1] if vencedores[n] else None
    lugar = vx, topo, vl, va

    def desenhar(f, q, atual, parte=0.0, k=None):
        """Um quadro do vídeo pronto, que vale até o próximo ser desenhado. `parte`: entre um quadro e o seguinte, no replay;
        `k`: em que parte do replay está, de 0 a 1."""
        rali, caminho, t, replay = ralis[atual], caminhos[atual], f + parte, k is not None
        ini, fim = trecho[atual]
        x1, y1, l1 = enquadre(atual, (f - ini) / max(1, fim - ini), k)
        esc = vl / l1
        if formato != "transmissao":
            np.copyto(tela, base)
        cores_do_video(ampliar(q, x1, y1, esc, vl, va), tela[topo:topo + va, vx:vx + vl])
        na_tela = lambda p: np.asarray(p, float).reshape(-1, 2) * esc + (vx - x1 * esc, topo - y1 * esc)
        grosso = max(5.0, va / 120) * (1.15 if replay else 1)

        # deitado na mesa de verdade: onde a bola quicou
        for m in rali["quiques"]:
            passou = (t - m) / fps
            if m in onde and 0 <= passou < (99 if replay else 1.3):
                roda = lambda raio, lados=40: na_tela(cv2.perspectiveTransform(np.float32([[(onde[m][0] + raio * math.cos(v), onde[m][1] + raio * math.sin(v)) for v in np.linspace(0, 2 * math.pi, lados, endpoint=False)]]), volta)[0])
                fica = max(0.55, 1 - passou / 1.3) if replay else 1 - passou / 1.3
                arte.linha(tela, roda(0.035, 20), autor(atual, m), max(3, round(grosso * 0.7)), fica, True)
                if passou < 0.6:
                    arte.linha(tela, roda(0.05 + 0.24 * arte.freando(passou / 0.6)), arte.BRANCO, max(2, round(grosso * 0.4 * (1 - passou))), 1 - passou / 0.6, True)

        # a bola e o rastro dela, na cor de quem bateu; no replay o caminho fica aceso por mais tempo, como numa foto de longa exposição
        if rali["ini"] - 0.25 * fps <= t <= rali["fim"] + 0.3 * fps:
            de = max(replay_de(atual), f - round(1.3 * fps)) if replay else f - round(0.42 * fps)
            quadros = [g for g in range(de, f + 1) if g in pos]
            pontos = [pos[g] for g in quadros]
            if parte and quadros and quadros[-1] == f and f + 1 in pos:
                quadros.append(f + parte)
                pontos.append([a + (b - a) * parte for a, b in zip(pos[f], pos[f + 1])])
            quebras = {*rali["quiques"], *(b[0] for b in rali["batidas"])}
            cortes = [0] + [i for i in range(1, len(quadros)) if quadros[i] - quadros[i - 1] > 4] + [len(quadros)]
            for a, b in zip(cortes, cortes[1:]):
                if b - a > 1:
                    curva, de_onde = arte.suave(pontos[a:b], {i for i in range(b - a) if quadros[a + i] in quebras})
                    tempos = np.interp(de_onde, np.arange(b - a), quadros[a:b])
                    arte.rastro_de_luz(tela, na_tela(curva), [cores[atual][caminho.de_quem(v)] for v in tempos], grosso, lugar, 1.0 if b == len(quadros) else 0.5, (0.42, 0.34) if replay else (0.1, 0.15))
            if quadros and quadros[-1] == t:
                (bx, by), bateu = na_tela(pontos[-1])[0], [t - b[0] for b in rali["batidas"] if 0 <= t - b[0] < 0.22 * fps]
                if vx < bx < vx + vl and topo < by < topo + va:
                    pulso = 1 - bateu[-1] / (0.22 * fps) if bateu else 0
                    r = grosso * (1.25 + 0.9 * pulso)
                    arte.clarao(tela, bx, by, r * 4.5, cores[atual][caminho.de_quem(t)], 0.35 + 0.5 * pulso)
                    arte.circulo(tela, bx, by, r, BOLA, grossura=max(2, round(grosso * 0.36)))
                    arte.circulo(tela, bx, by, grosso * 0.5, arte.BRANCO)

        # quem é quem: o nome no começo do ponto e depois só uma seta na cor de cada um, até a bola parar (aí eles saem andando)
        no_comeco, jogando = 0.0 if replay else 1 - arte.macio(((f - ini) / fps - 1.9) / 0.3), 1 - arte.macio((t - rali["fim"]) / fps / 0.3)
        for ponta, v in nomes_no_ar.items():
            cx, cabeca, presente = v[min(f, total - 1)] * (1 - parte) + v[min(f + 1, total - 1)] * parte if parte else v[min(f, total - 1)]
            if presente > 0.05 and jogando:
                quem, tam = LADOS[LADOS.index(ponta) ^ trocado[atual]], max(26, round(va / 32))
                (tx, ty), meia, forca = na_tela((cx, cabeca))[0], arte.largura(curtos[quem], tam) / 2 + tam, min(1.0, float(presente) * 1.3) * jogando
                if vx - meia < tx < vx + vl + meia:      # com a cabeça fora da imagem, o nome espera na beirada
                    y = max(topo + tam * 2.4, ty - tam * 0.25)
                    arte.seta(tela, tx, y, COR[quem], tam, forca * (1 - no_comeco))
                    arte.etiqueta(tela, float(np.clip(tx, vx + meia, vx + vl - meia)), y, curtos[quem], COR[quem], tam, forca * no_comeco, bico=ty > topo + tam * 2)

        # a imagem se desfaz no painel, que vem por cima dela
        if formato == "transmissao":
            cv2.multiply(tela[H - 500:], escuro, tela[H - 500:], scale=1 / 255)
        elif L["some"]:
            arte.derreter(tela, base, *L["some"])
        x, y, camada = fundo(atual)
        arte.colar(tela, x, y, camada)

        if "chapa" in L:
            arte.chapa(tela, L["chapa"])
        dados = [b for b in rali["batidas"] if b[0] <= t]
        desde, ultimo = ((t - dados[-1][0]) / fps, COR[dados[-1][1]]) if dados else (9.0, arte.BRANCO)
        depois = f >= rali["fim"] or replay
        virada = (ORDEM.index(ganhou(atual)), (f - rali["fim"]) / fps) if depois and not replay and ganhou(atual) else None
        arte.placar_na_mesa(tela, l_placar, linhas(atual, depois), tem_placar, virada)
        ja = len(dados) - bool(dados and rali["com_saque"])
        arte.numero(tela, *L["golpes"], str(ja), "golpe" if ja == 1 else "golpes", ultimo, arte.salto(desde) if ja else 0.0)
        if pico:                             # sem nenhuma medida boa no vídeo inteiro, nem se fala em velocidade
            agora, maior, firme = marcando(atual, t)
            arte.velocimetro(tela, L["velocimetro"], agora, maior, teto, ultimo, firme)
        if varios:
            arte.fita(tela, (vx + 28, topo + 22, vl - 56, 8), [COR[ganhou(n)] if ganhou(n) else None for n in em_ordem], em_ordem.index(atual), 1.0 if replay else (f - ini) / max(1, fim - ini))
        frase = (("Replay do maior rali" if varios and atual == replays[0] else "Replay") if replay else f"Set {rali['set']}, ponto {sum(rali['placar']) + 1}" if rali.get("placar")
                 else f"Ponto {em_ordem.index(atual) + 1} de {len(em_ordem)}" if varios else "")
        if frase:
            arte.aviso(tela, vx + 28, topo + (46 if varios else 28), frase, *((BOLA, TINTA) if replay else ()))
        if virada:
            arte.faixa_do_ponto(tela, vx + vl / 2, topo + va * 0.5, f"Ponto de {curtos[ganhou(atual)]}", COR[ganhou(atual)], round(va / 14), virada[1], vl * 0.8)

        mesa_, caidos = mesinha(atual), [m for m in rali["quiques"] if m <= t and m in onde]
        for n, m in enumerate(caidos):
            x, y = no_meio(m)
            if n < len(caidos) - 5:                # só os últimos levam número: com todos, um tapa o outro
                px, py = mesa_.ver([(x, y, 0)])[0]
                arte.circulo(tela, px, py, max(4, mesa_.metro((x, y, 0)) * 0.026), autor(atual, m), 0.75)
            else:
                arte.quique_na_mesa(tela, mesa_, x, y, n + 1, autor(atual, m), (t - m) / fps, raio=0.068)
        arte.bola_na_mesa(tela, mesa_, caminho, t, cores[atual])
        return tela

    _, _, fim_de_set = estado(len(ralis) - 1, True)
    golpes = sum(len(golpes_de(r)) for r in dentro)
    if varios:
        titulo = "Fim de set" if fim_de_set else "Resumo do jogo"
        destaques = (("pontos", len(dentro)), ("golpes", golpes), ("golpes no maior rali", max(len(golpes_de(r)) for r in dentro)))
    else:
        titulo = f"Ponto de {curtos[LADOS[vencedores[0] - 1]]}" if vencedores[0] else "Resumo do ponto"
        destaques = (("golpes", golpes), ("quiques", len(todos_quiques)), ("segundos", max(0, ralis[0]["fim"] - ralis[0]["ini"]) / fps))
    numeros = estatisticas(ralis, fora, vencedores, saques, fundura, onde, LADOS)
    for lado, e in numeros.items():
        e["mais_rapida"] = max([v for n, r in enumerate(ralis) if n not in fora for v, b in zip(kmh[n], r["batidas"]) if v and b[1] == lado], default=0)
    no_fundo = lambda e: 100 * e["longas"] / max(1, e["curtas"] + e["medias"] + e["longas"])
    contra = [(rotulo, *(quanto(numeros[l]) for l in ORDEM)) for rotulo, quanto in (
        ("golpes", lambda e: e["golpes"]), ("bola mais rápida, em km/h estimados", lambda e: e["mais_rapida"]), ("bolas que caíram no fundo da mesa, em %", no_fundo))]
    contra = [x for x in contra if x[1] and x[2] or x[0] == "golpes"]
    final = [linha[:4] + (False,) for linha in linhas(len(ralis) - 1, True)]
    bolas = None if varios else [(*comigo_embaixo(q), autor(do_rali[q], q)) for q in todos_quiques]
    de_resumo = round(max(SEGUNDOS_DO_RESUMO, arte.quando_cai(len(bolas or [])) + 1.5) * fps)
    pintar = lambda s: arte.resumo(s, W, H, formato, titulo, final, tem_placar, destaques, contra, [comigo_embaixo(q) for q in todos_quiques], bolas, P.get("legenda", ""), cenario, de_resumo / fps)

    # o roteiro: um item por quadro do vídeo pronto, na ordem. Cada um se desenha sem depender dos outros,
    # então vários processos montam ao mesmo tempo, um pedaço cada
    de_abertura, cortina, passagem = round(arte.SEGUNDOS_DA_ABERTURA * fps), max(4, round(0.42 * fps)), max(4, round(0.36 * fps))
    replays, blocos = escolher_replays(ralis, fora, mais_rapidas), []            # bloco: (replay ou jogo, ponto, [(quadro, parte dele)])
    for ini, fim, n in faixas:
        blocos.append(("jogo", n, [(f, 0.0) for f in range(ini, min(fim, total - 1) + 1)]))
        if n in replays:                           # logo depois do ponto, entre um quadro e o seguinte: metade da velocidade e, no fim, um quarto
            lances = [(f, j / passos) for f in range(replay_de(n), min(ralis[n]["fim"], total - 1)) for passos in [4 if ralis[n]["fim"] - f <= 0.45 * fps else 2] for j in range(passos)]
            blocos += [("replay", n, lances)] if lances else []
    roteiro, comecos = [("abertura", k) for k in range(de_abertura)], []
    for b, (_, _, lances) in enumerate(blocos):
        comecos.append(len(roteiro))
        roteiro += [("bloco", b, i) for i in range(len(lances))]
    comeco_do_resumo = len(roteiro)
    roteiro += [("resumo", k) for k in range(de_resumo)]
    chamados, cor_deles = [curtos[l] if len(nomes[l]) > 14 else nomes[l] for l in ORDEM], [COR[l] for l in ORDEM]
    leitor, meio = Leitor(a.video), np.zeros((altura, largura, 3), np.uint8)

    @lru_cache(1)
    def ida(f):
        """O que aparece de dois quadros seguidos do replay e o que andou entre eles."""
        q, seguinte = (leitor.ler(g)[y0:y0 + ar, x0:x0 + lr] for g in (f, f + 1))
        return q, seguinte, andar_da_imagem(q, seguinte)

    def do_bloco(b, i):
        """O quadro `i` de um ponto ou de um replay, sem as passagens."""
        tipo, n, lances = blocos[b]
        f, parte = lances[i]
        if tipo == "jogo":
            return desenhar(f, leitor.ler(f), n)
        q, seguinte, fluxo = ida(f)
        meio[y0:y0 + ar, x0:x0 + lr] = entre_dois(q, seguinte, parte, fluxo) if parte else q
        return desenhar(f, meio, n, parte, i / len(lances))

    @lru_cache(1)
    def despedida(b):
        """O último quadro de antes de uma passagem."""
        return do_bloco(b, len(blocos[b][2]) - 1).copy()

    def quadro_pronto(item):
        tipo, k, *i = item
        if tipo == "abertura":
            return arte.abertura(k / (de_abertura - 1), W, H, chamados, cor_deles, P.get("legenda", ""), cenario)
        if tipo == "resumo":
            tela = pintar(k / fps)
            return arte.passar_a_rede(despedida(len(blocos) - 1), tela, (k + 1) / passagem) if k + 1 < passagem else tela
        desde = i[0] + 1
        saindo = despedida(k - 1) if k and desde < passagem else None
        tela = do_bloco(k, i[0])
        if saindo is not None:                     # a rede varre a imagem de um ponto para o outro, sem gastar tempo do vídeo
            tela = arte.passar_a_rede(saindo, tela, desde / passagem)
        return arte.abrir_cortina(tela, desde / cortina) if k == 0 and desde < cortina else tela

    def anotar_o_som():
        """Em que segundo do vídeo pronto entra cada pedaço do som do jogo e cada efeito. `batidas` só toca se o vídeo original não tiver som."""
        em = lambda quadro: round(quadro / fps, 3)
        abre = arte.SEGUNDOS_DA_ABERTURA
        efeitos, batidas, jogo = [[round(abre * arte.QUIQUE_1, 3), "quique", 1.0], [round(abre * arte.QUIQUE_2, 3), "quique", 1.0], [round(abre * arte.CHEGADA, 3), "abre", 1.0]], [], []
        for (tipo, n, lances), comeco in zip(blocos, comecos):
            r = ralis[n]
            lances_dele = sorted([(f, "raquete") for f, _ in r["batidas"]] + [(q, "quique") for q in r["quiques"]])
            quando = lambda f: em(comeco + next((i for i, (g, _) in enumerate(lances) if g >= f), len(lances) - 1))
            vistos = [(f, som) for f, som in lances_dele if lances[0][0] <= f <= lances[-1][0]]
            if tipo == "jogo":
                jogo.append([em(comeco), lances[0][0], lances[-1][0]])
                batidas += [[quando(f), som, 1.0] for f, som in vistos]
                efeitos += [[quando(r["fim"]), "ponto", 1.0]] if ganhou(n) else []
            else:
                efeitos += [[em(comeco), "mergulho", 1.0]] + [[quando(f), som + "_lento", 1.0] for f, som in vistos]
            if comeco != comecos[0]:
                efeitos.append([em(comeco), "rede", 1.0])
        s = em(comeco_do_resumo)
        efeitos.append([s, "rede", 1.0])
        cai = [arte.quando_cai(n) for n in range(len(bolas))] if bolas else [arte.CAINDO[0] + arte.CAINDO[1] * n / len(todos_quiques) for n in range(len(todos_quiques))]
        antes = -1.0
        for n, quando in enumerate(cai):
            if quando - antes >= 0.09:             # mais juntas que isto elas viram um chiado
                antes = quando
                efeitos.append([round(s + quando, 3), "gota", round(n / max(1, len(cai) - 1), 3)])
        efeitos.append([round(s + (cai[-1] if cai else 0.6) + 0.25, 3), "acorde", 1.0])
        return {"dura": em(len(roteiro)), "jogo": jogo, "efeitos": sorted(efeitos), "batidas": batidas}

    pesos = [{"abertura": 1.6, "resumo": 0.95}.get(x[0]) or {"jogo": 1.0, "replay": 1.7}[blocos[x[1]][0]] for x in roteiro]
    if a.pedaco:
        qual, quantos = map(int, a.pedaco.split("/"))
        cv2.setNumThreads(1)
        de, ate = dividir(pesos, quantos)[qual - 1]
        saida = Gravador(f"pedaco_{qual}.mp4", fps, W, H, True)
        for i in range(de, ate):
            tela = quadro_pronto(roteiro[i])
            saida.write(tela)
            if roteiro[i][0] == "bloco" and roteiro[i][2] >= max(cortina, passagem):      # parada no meio da abertura ou da troca, a imagem parece um defeito
                ao_vivo.mostrar(tela, rgb=True)
            if (i - de) % 10 == 9:
                print("feitos 10", flush=True)
        return saida.release()
    if not a.sem_video:
        montar(sys.argv[1:], len(dividir(pesos, max(1, min(os.cpu_count() or 1, 8)))), len(roteiro), fps, lambda: map(quadro_pronto, roteiro), (W, H))

    f = (ralis[faixas[0][2]]["ini"] + ralis[faixas[0][2]]["fim"]) // 2
    cv2.imwrite("previa.png", cv2.cvtColor(desenhar(f, leitor.ler(f), faixas[0][2]), cv2.COLOR_RGB2BGR))
    cv2.imwrite("resumo.png", cv2.cvtColor(pintar(99), cv2.COLOR_RGB2BGR), [cv2.IMWRITE_PNG_COMPRESSION, 7])
    x0, y0, lr, ar = para_rever
    for f in sorted(meios):                        # miniatura de cada ponto, para a página
        cv2.imwrite(f"rali_{meios[f] + 1}.jpg", cv2.resize(leitor.ler(f)[y0:y0 + ar, x0:x0 + lr], (320, round(320 * ar / lr))))
    planilha("estatisticas.csv", numeros, nomes, ralis, fora, vencedores, saques, fps)
    inicios = {n: round(comeco / fps, 2) for (tipo, n, _), comeco in zip(blocos, comecos) if tipo == "jogo"}                # onde cada ponto começa no vídeo
    no_video = {n: round((fim - ini + 1) / fps, 2) for n, (ini, fim) in trecho.items()}
    escritos = sum(fim - ini + 1 for ini, fim in trecho.values())
    with open("resumo.json", "w", encoding="utf-8") as fh:
        resumo = [{"de": round(r["ini"] / fps, 2), "ate": round(r["fim"] / fps, 2), "inicio": inicios.get(n), "no_video": no_video.get(n), "entra": n not in fora, "golpes": len(golpes_de(r)),
                   "quiques": len(r["quiques"]), "duracao": round((r["fim"] - r["ini"]) / fps, 1), "velocidades": kmh[n]}
                  for n, r in enumerate(ralis)]
        json.dump({"trechos": [[ini, fim] for ini, fim, _ in faixas], "fps": fps, "recorte": [x0, y0, lr, ar], "manual": bool(marcados), "formato": formato, "ralis": resumo, "nomes": [nomes[l] for l in LADOS], "vencedores": vencedores,
                   "estatisticas": [{"nome": nomes[l], **numeros[l]} for l in ORDEM], "placar": bool(tem_placar),
                   "inteiro": escritos == total, "abertura": round(de_abertura / fps, 3), "som": anotar_o_som(),
                   "replays": [{"ponto": n + 1, "inicio": round(comeco / fps, 2)} for (tipo, n, _), comeco in zip(blocos, comecos) if tipo == "replay"]}, fh, ensure_ascii=False)
    print(f"{'Números prontos' if a.sem_video else 'vertical.mp4 pronto'} ({len(dentro)} ponto(s), {escritos} quadros + resumo).")


if __name__ == "__main__":
    main()
