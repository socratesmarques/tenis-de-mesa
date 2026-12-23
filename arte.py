"""O desenho dos vídeos: a mesa em três dimensões, a velocidade da bola, o placar, a abertura, a passagem de um ponto para o outro
e o resumo. As cores e as formas são as mesmas do site (estilo.css e mesao.js). As imagens são numpy, em RGB."""
import math
import os
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# azul-marinho no fundo, a mesa um tom acima, linhas em papel e a bola dourada
PISO, MESA, LINHA_MESA, MESA_CLARA = (17, 27, 52), (27, 40, 80), (112, 124, 160), (180, 188, 207)
TAMPO, BORDA = (38, 56, 110), (12, 19, 38)          # o tampo com a luz em cima, e a lateral da mesa na sombra
MESA_MARCADA = (88, 104, 162)                       # o calor atrás dos quiques do ponto, na mesinha
BRANCO, CLARO, TINTA, BOLA = (246, 244, 241), (180, 188, 207), (17, 27, 52), (255, 176, 0)
EU, OUTRO = BOLA, BRANCO                            # os dois jogadores: dourado sou eu
AQUI = os.path.dirname(os.path.abspath(__file__))
FONTES = {True: [os.path.join(AQUI, "fontes", "BarlowCondensed-SemiBold.ttf"), "arialbd.ttf", "DejaVuSans-Bold.ttf"],
          False: [os.path.join(AQUI, "fontes", "BarlowCondensed-Medium.ttf"), "arial.ttf", "DejaVuSans.ttf"]}
COMP, LARG = 2.74, 1.525                            # a mesa, em metros
MESA_EM_PE = LARG / COMP                            # largura sobre altura da mesa vista de cima, comigo embaixo


# ---- texto, com cada palavra desenhada uma vez só

@lru_cache(None)
def fonte(tam, forte=True):
    for nome in FONTES[forte]:
        try:
            return ImageFont.truetype(nome, tam)
        except OSError:
            pass
    return ImageFont.load_default(size=tam)


@lru_cache(4096)
def largura(t, tam, forte=True):
    return fonte(tam, forte).getlength(t)


@lru_cache(4096)
def letreiro(t, tam, forte, ancora):
    """(máscara, quanto andar para a direita, quanto andar para baixo) do texto preso por `ancora`."""
    x1, y1, x2, y2 = (int(v) for v in fonte(tam, forte).getbbox(t, anchor=ancora))
    m = Image.new("L", (max(1, x2 - x1 + 4), max(1, y2 - y1 + 4)))
    ImageDraw.Draw(m).text((2 - x1, 2 - y1), t, font=fonte(tam, forte), fill=255, anchor=ancora)
    return np.asarray(m), x1 - 2, y1 - 2


def tinta(tela, x, y, mascara, cor, forca=1.0):
    """Pinta `cor` através da máscara (0 a 255), com o canto em (x, y). O que cai fora da tela é ignorado."""
    x, y = round(x), round(y)
    a, b, c, d = max(0, x), max(0, y), min(tela.shape[1], x + mascara.shape[1]), min(tela.shape[0], y + mascara.shape[0])
    if a >= c or b >= d or forca <= 0:
        return
    aqui, m = tela[b:d, a:c], mascara[b - y:d - y, a - x:c - x]
    if forca < 1:
        m = cv2.convertScaleAbs(m, alpha=forca)
    aqui[:] = cv2.add(cv2.multiply(aqui, cv2.cvtColor(255 - m, cv2.COLOR_GRAY2BGR), scale=1 / 255), em_cor(m, tuple(cor)))


def em_cor(m, cor):
    """A máscara de 0 a 255 na cor dada."""
    return cv2.transform(m, np.float32([[v / 255] for v in cor]))


def texto(tela, xy, t, tam, cor=BRANCO, ancora="mm", forte=True, maximo=None, forca=1.0):
    while maximo and tam > 18 and largura(t, tam, forte) > maximo:
        tam -= 2
    m, dx, dy = letreiro(t, int(tam), forte, ancora)
    tinta(tela, xy[0] + dx, xy[1] + dy, m, cor, forca)


def misturar(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def macio(t):
    """De 0 a 1 começando e parando devagar."""
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def freando(t):
    """De 0 a 1: sai rápido e para devagar."""
    return 1 - (1 - min(1.0, max(0.0, t))) ** 3


# ---- formas de borda lisa, com precisão de 1/16 de pixel

def _px(v):
    return tuple(int(round(float(a) * 16)) for a in v)


def circulo(tela, cx, cy, raio, cor, forca=1.0, grossura=-1):
    if raio <= 0.2 or forca <= 0:
        return
    if forca >= 1:
        cv2.circle(tela, _px((cx, cy)), int(raio * 16), cor, grossura, cv2.LINE_AA, 4)
        return
    r = int(raio + abs(grossura) + 3)
    m = np.zeros((2 * r + 1, 2 * r + 1), np.uint8)
    x, y = math.floor(cx), math.floor(cy)
    cv2.circle(m, _px((r + cx - x, r + cy - y)), int(raio * 16), 255, grossura, cv2.LINE_AA, 4)
    tinta(tela, x - r, y - r, m, cor, forca)


def linha(tela, pontos, cor, grossura=1, forca=1.0, fechada=False):
    """Linha por vários pontos. Com `forca` menor que 1 ela fica transparente por igual, sem escurecer onde se cruza."""
    p = np.asarray(pontos, float).reshape(-1, 2)
    if len(p) < 2 or not np.isfinite(p).all() or forca <= 0:
        return
    if forca >= 1:
        cv2.polylines(tela, [np.round(p * 16).astype(np.int32)], fechada, cor, grossura, cv2.LINE_AA, 4)
        return
    folga = grossura + 3
    x1, y1 = np.floor(np.maximum(p.min(0) - folga, 0)).astype(int)
    x2, y2 = np.ceil(np.minimum(p.max(0) + folga, tela.shape[1::-1])).astype(int)
    if x2 <= x1 or y2 <= y1:
        return
    m = np.zeros((y2 - y1, x2 - x1), np.uint8)
    cv2.polylines(m, [np.round((p - (x1, y1)) * 16).astype(np.int32)], fechada, 255, grossura, cv2.LINE_AA, 4)
    tinta(tela, x1, y1, m, cor, forca)


def poligono(tela, pontos, cor):
    cv2.fillConvexPoly(tela, np.round(np.asarray(pontos, float) * 16).astype(np.int32), cor, cv2.LINE_AA, 4)


@lru_cache(1024)
def placa(larg, alto, raio):
    """Máscara de um retângulo de cantos redondos."""
    m = Image.new("L", (larg * 4, alto * 4))
    ImageDraw.Draw(m).rounded_rectangle((0, 0, larg * 4 - 1, alto * 4 - 1), raio * 4, fill=255)
    return np.asarray(m.resize((larg, alto), Image.LANCZOS))


def colar(tela, x, y, camada):
    """Cola uma imagem de 4 canais, já multiplicada pela transparência."""
    a, b, c, d = max(0, x), max(0, y), min(tela.shape[1], x + camada.shape[1]), min(tela.shape[0], y + camada.shape[0])
    if a >= c or b >= d:
        return
    camada, aqui = camada[b - y:d - y, a - x:c - x], tela[b:d, a:c]
    aqui[:] = cv2.add(cv2.multiply(aqui, cv2.cvtColor(255 - cv2.extractChannel(camada, 3), cv2.COLOR_GRAY2BGR), scale=1 / 255), cv2.cvtColor(camada, cv2.COLOR_RGBA2RGB))


def acender(aqui, brilho):
    """Soma luz sem estourar: o dourado continua dourado em vez de virar amarelo."""
    aqui[:] = cv2.add(aqui, cv2.multiply(255 - aqui, brilho, scale=1 / 255))


def clarao(tela, cx, cy, raio, cor, forca):
    """Luz que some para os lados."""
    m = luz(int(max(4, round(raio / 4) * 4)))
    x, y = round(cx - m.shape[1] / 2), round(cy - m.shape[0] / 2)
    a, b, c, d = max(0, x), max(0, y), min(tela.shape[1], x + m.shape[1]), min(tela.shape[0], y + m.shape[0])
    if a < c and b < d:
        acender(tela[b:d, a:c], em_cor(m[b - y:d - y, a - x:c - x], tuple(v * forca for v in cor)))


@lru_cache(64)
def luz(raio):
    v = np.arange(-raio, raio + 1, dtype=np.float32) / raio
    return np.uint8(np.round(255 * np.clip(1 - np.sqrt(v[:, None] ** 2 + v[None] ** 2), 0, 1) ** 2))


# ---- o fundo: a luz do próprio vídeo escapando da imagem para o azul-marinho

def ambiente(quadro, W, H, lugar, alcance=0.5):
    """`lugar`: (x, y, largura, altura) do vídeo na tela. A imagem se espalha borrada, some com a distância e fica azul-marinho."""
    x, y, l, a = (v / 8 for v in lugar)
    w, h = W // 8, H // 8
    pequeno = cv2.resize(quadro, (max(1, round(l)), max(1, round(a))), interpolation=cv2.INTER_AREA)
    cima, lado = max(0, round(y)), max(0, round(x))
    cheio = cv2.copyMakeBorder(pequeno, cima, max(0, h - cima - pequeno.shape[0]), lado, max(0, w - lado - pequeno.shape[1]), cv2.BORDER_REFLECT_101 if min(pequeno.shape[:2]) > max(w, h) else cv2.BORDER_REPLICATE)
    cheio = cv2.GaussianBlur(cv2.resize(cheio, (w, h)), (0, 0), w / 14).astype(np.float32)
    cinza = cheio.mean(axis=2, keepdims=True)
    cor = (cinza + (cheio - cinza) * 0.55) * np.float32([0.44, 0.52, 0.78])         # puxa para o marinho
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    fora = np.hypot(np.maximum(np.maximum(x - xx, xx - x - l), 0), np.maximum(np.maximum(y - yy, yy - y - a), 0)) / max(w, h)
    forca = (np.exp(-fora * 5.5) * alcance)[..., None]
    base = np.float32(PISO) * (1 - 0.35 * np.clip(fora * 1.6, 0, 1))[..., None]
    base = cv2.resize(base * (1 - forca) + cor * forca, (W, H), interpolation=cv2.INTER_CUBIC)
    base += np.random.default_rng(7).normal(0, 1.1, (H, W, 1)).astype(np.float32)   # um grão bem fino: sem ele o degradê sai em faixas
    return np.clip(base, 0, 255).astype(np.uint8)


def derreter(tela, base, de, ate):
    """A imagem some aos poucos no fundo, entre as alturas `de` e `ate`; daí para baixo é só fundo."""
    tela[de:ate] = cv2.blendLinear(tela[de:ate], base[de:ate], *sumindo(ate - de, tela.shape[1]))
    tela[ate:] = base[ate:]


@lru_cache(4)
def sumindo(alto, larg):
    v = np.linspace(1, 0, alto, dtype=np.float32)
    v = np.repeat((v * v * (3 - 2 * v))[:, None], larg, axis=1)
    return v, 1 - v


def cenario(quadro, W, H):
    """Um quadro do próprio jogo, desfocado e no azul da marca: o fundo da abertura e do resumo. Sai pequeno e com sobra dos lados, para poder andar."""
    w, h = round(W * 1.12 / 4), round(H * 1.12 / 4)
    k = max(w / quadro.shape[1], h / quadro.shape[0])
    q = cv2.resize(quadro, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
    y, x = (q.shape[0] - h) // 2, (q.shape[1] - w) // 2
    q = cv2.GaussianBlur(q[y:y + h, x:x + w], (0, 0), W / 420).astype(np.float32)
    cinza = q @ np.float32([0.3, 0.59, 0.11])
    q = np.float32((9, 15, 34)) + cinza[..., None] / 255 * np.float32((52, 78, 158)) + q * 0.07
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    q *= np.clip(1.12 - 0.62 * np.hypot((xx / w - 0.5) * 1.5, (yy / h - 0.5) * 1.5), 0.3, 1)[..., None]
    return np.clip(q, 0, 255).astype(np.uint8)


def por_cenario(fundo, W, H, t, escuro=1.0):
    """O cenário andando devagar; t de 0 a 1."""
    z = 4 * (1.0 + 0.05 * t)
    h, w = fundo.shape[:2]
    M = np.float32([[z, 0, W / 2 - z * (w / 2 + 0.012 * w * (t - 0.5))], [0, z, H / 2 - z * h / 2]])
    return cv2.warpAffine(cv2.convertScaleAbs(fundo, alpha=escuro) if escuro != 1 else fundo, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


# ---- a mesa em três dimensões

class Mesa:
    """A mesa vista por uma câmera nossa. Metros a partir do meio do tampo: x ao longo da mesa (a ponta 0 é a negativa), y na
    largura, z para cima. `giro`: de que lado a câmera está (180: atrás da ponta 0; -90: ao lado, com a ponta 0 à esquerda).
    `subida`: 90 é vista de cima. `teto`: a altura que precisa caber na região."""

    def __init__(self, regiao, giro=180.0, subida=45.0, longe=5.2, teto=0.32, escala=None, centro=None):
        g, s = math.radians(giro), math.radians(subida)
        frente = -np.float64([math.cos(s) * math.cos(g), math.cos(s) * math.sin(g), math.sin(s)])
        direita = np.float64([-math.sin(g), math.cos(g), 0])
        self.giro, self.subida, self.eixos, self.longe = giro, subida, np.stack([direita, -np.cross(direita, frente), frente]), longe
        self.escala, self.centro = 1.0, np.zeros(2)
        a, b, sobra = COMP / 2, LARG / 2, 0.16
        cantos = np.float64([(x, y, z) for x in (-a, a) for y in (-b, b) for z in (-0.05, teto * math.cos(s))] + [(0, -b - sobra, 0.15), (0, b + sobra, 0.15)])
        p = self.ver(cantos)
        x, y, l, h = regiao
        menor, maior = p.min(0), p.max(0)
        self.escala = escala or min(l / (maior[0] - menor[0]), h / (maior[1] - menor[1]))
        self.centro = np.float64(centro) if centro is not None else np.float64([x + l / 2, y + h / 2]) - (menor + maior) / 2 * self.escala

    def ver(self, p):
        """Metros -> pixels."""
        q = np.asarray(p, float).reshape(-1, 3) @ self.eixos.T
        return q[:, :2] / (self.longe + q[:, 2:]) * self.escala + self.centro

    def metro(self, p=(0, 0, 0)):
        """Quantos pixels tem um metro naquele lugar."""
        return self.escala / (self.longe + float(np.dot(p, self.eixos[2])))

    def roda(self, x, y, raio, z=0.0, lados=48):
        """Um círculo deitado na mesa."""
        t = np.linspace(0, 2 * math.pi, lados, endpoint=False)
        return self.ver(np.stack([x + raio * np.cos(t), y + raio * np.sin(t), np.full(lados, z)], 1))

    def tampo(self, eu=0):
        """Os cantos do tampo na imagem, na ordem de uma textura em pé com a ponta `eu` embaixo."""
        k = 1 if eu == 0 else -1
        return np.float32(self.ver([(k * COMP / 2, k * LARG / 2, 0), (k * COMP / 2, -k * LARG / 2, 0), (-k * COMP / 2, -k * LARG / 2, 0), (-k * COMP / 2, k * LARG / 2, 0)]))


def deitar(tela, textura, cantos, forca=1.0):
    """Cola uma textura de 4 canais nos quatro cantos dados: é assim que as linhas e os nomes ficam pintados na mesa."""
    cantos, h, w = np.float32(cantos), *textura.shape[:2]
    x1, y1 = np.floor(np.maximum(cantos.min(0) - 2, 0)).astype(int)
    x2, y2 = np.ceil(np.minimum(cantos.max(0) + 2, tela.shape[1::-1])).astype(int)
    if x2 <= x1 or y2 <= y1:
        return
    M = cv2.getPerspectiveTransform(np.float32([(0, 0), (w, 0), (w, h), (0, h)]), cantos - np.float32([x1, y1]))
    camada = cv2.warpPerspective(textura, M, (int(x2 - x1), int(y2 - y1)), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))
    colar(tela, int(x1), int(y1), camada if forca >= 1 else cv2.convertScaleAbs(camada, alpha=max(0.0, forca)))


def riscar_tampo(larg):
    """A textura do tampo em pé, para pintar em cima."""
    return tampo_liso(larg).copy()


@lru_cache(4)
def tampo_liso(larg):
    """A luz caindo de um lado, as linhas brancas e a linha do meio."""
    alto = round(larg / MESA_EM_PE)
    yy, xx = np.mgrid[0:alto, 0:larg].astype(np.float32)
    claro = np.clip(1.12 - 0.42 * np.hypot((xx / larg - 0.32) * 0.9, yy / alto - 0.24), 0, 1.2)[..., None]
    t = np.clip(np.float32(TAMPO) * claro, 0, 255).astype(np.uint8)
    g = max(2, round(larg * 0.022))
    cv2.rectangle(t, (0, 0), (larg - 1, alto - 1), BRANCO, g * 2 - 1)
    cv2.line(t, (larg // 2, g), (larg // 2, alto - g), LINHA_MESA, max(1, round(larg * 0.007)), cv2.LINE_AA)
    return t


def com_borda(t):
    """Quarto canal cheio, com um fio transparente em volta para a beirada sair lisa."""
    a = np.full(t.shape[:2], 255, np.uint8)
    a[[0, -1]] = a[:, [0, -1]] = 0
    return np.dstack([cv2.bitwise_and(t, t, mask=a), a])


@lru_cache(4)
def malha(larg, alto):
    """A rede: a fita branca em cima e os fios."""
    t = np.zeros((alto, larg, 4), np.uint8)
    t[:] = [round(v * 0.16) for v in BRANCO] + [round(255 * 0.16)]
    fio = [round(v * 0.42) for v in BRANCO] + [round(255 * 0.42)]
    t[:, ::max(3, alto // 7)] = t[::max(3, alto // 7)] = fio
    t[:max(2, round(alto * 0.17))] = [*BRANCO, 255]
    t[:, [0, -1]] = 0
    return t


def sombra_da_mesa(tela, mesa):
    a, b, z = COMP / 2, LARG / 2, -0.42 * math.cos(math.radians(mesa.subida))
    p = mesa.ver([(-a, -b, z), (a, -b, z), (a, b, z), (-a, b, z)])
    folga = int(mesa.metro() * 0.35)
    x1, y1 = np.floor(np.maximum(p.min(0) - folga, 0)).astype(int)
    x2, y2 = np.ceil(np.minimum(p.max(0) + folga, tela.shape[1::-1])).astype(int)
    if x2 - x1 < 16 or y2 - y1 < 16:
        return
    m = np.zeros(((y2 - y1) // 8, (x2 - x1) // 8), np.uint8)
    cv2.fillConvexPoly(m, np.round((p - (x1, y1)) / 8).astype(np.int32), 255, cv2.LINE_AA)
    m = cv2.resize(cv2.GaussianBlur(m, (0, 0), max(1.0, folga / 24)), (int(x2 - x1), int(y2 - y1)), interpolation=cv2.INTER_CUBIC)
    tinta(tela, x1, y1, m, (5, 9, 20), 0.6)


def por_mesa(tela, mesa, textura=None, eu=0, rede=True):
    """A mesa inteira: a sombra no chão, a lateral, o tampo e a rede. `textura`: o tampo já pintado, em pé, com a ponta `eu` embaixo."""
    sombra_da_mesa(tela, mesa)
    a, b = COMP / 2, LARG / 2
    if mesa.subida < 88:
        cantos = [(-a, -b), (a, -b), (a, b), (-a, b)]
        for (x1, y1), (x2, y2) in zip(cantos, cantos[1:] + cantos[:1]):          # as laterais viradas para a câmera
            fora = np.float64([(x1 + x2) / 2, (y1 + y2) / 2, 0])
            if fora @ mesa.eixos[2] < 0:
                poligono(tela, mesa.ver([(x1, y1, 0), (x2, y2, 0), (x2, y2, -0.06), (x1, y1, -0.06)]), BORDA)
    if textura is None:
        textura = riscar_tampo(max(120, round(mesa.metro() * LARG * 1.4)))
    deitar(tela, com_borda(textura), mesa.tampo(eu))
    if rede:
        por_rede(tela, mesa)


def por_rede(tela, mesa):
    b, alta = LARG / 2 + 0.15, 0.1525 * min(1.0, (90 - mesa.subida) / 12)
    if alta < 0.02:                                    # de cima só se vê a fita
        linha(tela, mesa.ver([(0, -b, 0), (0, b, 0)]), BRANCO, max(2, round(mesa.metro() * 0.026)))
        return
    cantos = mesa.ver([(0, -b, alta), (0, b, alta), (0, b, 0), (0, -b, 0)])
    if cv2.contourArea(np.float32(cantos)) > 400:         # quase de perfil, sobra só a fita
        deitar(tela, malha(360, 40), cantos)
    linha(tela, cantos[:2], BRANCO, max(2, round(mesa.metro() * 0.02)))
    for p, q in ((0, 3), (1, 2)):
        linha(tela, cantos[[p, q]], BRANCO, max(2, round(mesa.metro() * 0.016)))


# o calor: a mesa coberta de bolas, maiores e mais claras onde a bola mais quicou
COLUNAS, FILAS, ALCANCE, CHEIO = 17, 30, 0.15, 5
CORES = ((0, (92, 78, 58)), (0.22, (156, 112, 32)), (0.55, (255, 176, 0)), (1, (255, 242, 210)))


def cor_do_calor(t):
    k = next((i for i, (v, _) in enumerate(CORES) if v >= t), len(CORES) - 1) or 1
    (a, x), (b, y) = CORES[k - 1], CORES[k]
    return misturar(x, y, (t - a) / (b - a))


def medir_calor(lugares, cheio=None):
    """Quanto cada bola da grade recebe, de 0 a 1. `lugares`: (x, y) de 0 a 1 na mesa em pé. `cheio`: quanto vale 1, para comparar dois mapas."""
    onde = np.array(lugares, float).reshape(-1, 2)
    perto = lambda quantas, tamanho, v: np.exp(-((np.arange(quantas) + 0.5) / quantas - v[:, None]) ** 2 * tamanho ** 2 / (2 * ALCANCE ** 2))
    soma = perto(FILAS, COMP, onde[:, 1]).T @ perto(COLUNAS, LARG, onde[:, 0])
    return soma / (cheio or teto_do_calor(soma))


def teto_do_calor(soma):
    return max(CHEIO, float(soma.max()))


def pintar_calor(tela, regiao, calor, cor=None):
    """Na mesa em pé, vista de cima. `cor`: uma só para todas, quando o calor fica atrás de outra coisa."""
    x, y, l, h = regiao
    passo = l / COLUNAS
    for fila in range(FILAS):
        for coluna in range(COLUNAS):
            v = float(calor[fila, coluna])
            px, py = x + (coluna + 0.5) / COLUNAS * l, y + (fila + 0.5) / FILAS * h
            if v < 0.04:
                circulo(tela, px, py, max(1, passo * 0.06), misturar(TAMPO, BRANCO, 0.2))
            else:
                circulo(tela, px, py, passo * (0.09 + 0.4 * math.sqrt(v)), cor or cor_do_calor(v))


# ---- por onde a bola andou

class Caminho:
    """A bola sobre a mesa em qualquer instante do ponto. Os quiques e os golpes são os que a análise mediu; entre um e outro vai
    o caminho mais simples: reta vista de cima, com o pulo de uma bola. É desenho, não medida: nenhum número sai daqui.
    `golpes`: [(quadro, ponta)]; `quiques`: [(quadro, x, y)], em metros a partir do meio da mesa."""
    ATRAS = COMP / 2 + 0.34                            # onde a raquete encontra a bola, atrás da mesa

    def __init__(self, golpes, quiques, fps):
        lances = sorted([(f, 0, p) for f, p in golpes] + [(f, 1, (x, y)) for f, x, y in quiques], key=lambda e: (e[0], e[1]))
        self.fps, self.golpes, self.quiques, p = fps, sorted(golpes), sorted(quiques), []
        for i, (f, quicou, o_que) in enumerate(lances):
            if quicou:
                p.append((f, *o_que, 0.0))
                continue
            x, y = self.ATRAS * (1 if o_que else -1), 0.0
            depois = [e[2] for e in lances[i + 1:i + 3] if e[1]]
            if len(p) >= 2 and lances[i - 1][1] and abs(p[-1][1] - p[-2][1]) > 0.3:       # a bola quicou e seguiu reto até a raquete
                y = p[-1][2] + (p[-1][2] - p[-2][2]) / (p[-1][1] - p[-2][1]) * (x - p[-1][1])
            elif len(depois) == 2 and lances[i + 1][1] and abs(depois[1][0] - depois[0][0]) > 0.3:      # saque: a reta dos dois quiques, para trás
                y = depois[0][1] + (depois[1][1] - depois[0][1]) / (depois[1][0] - depois[0][0]) * (x - depois[0][0])
            elif depois:
                y = depois[0][1] * 0.5
            p.append((f, x, float(np.clip(y, -1.0, 1.0)), 0.24))
        if len(p) >= 2 and lances[-1][1] and abs(p[-1][1] - p[-2][1]) > 0.3:       # depois do último quique ela segue e some
            (f1, x1, y1, _), (f2, x2, y2, _) = p[-2:]
            x = math.copysign(self.ATRAS + 0.3, x2 - x1)
            p.append((f2 + 0.45 * fps, x, float(np.clip(y2 + (y2 - y1) / (x2 - x1) * (x - x2), -1.2, 1.2)), 0.1))
        self.p = np.float64(p).reshape(-1, 4)
        self.quando, self.pontas = np.float64([f for f, _ in self.golpes]), [p for _, p in self.golpes] or [0]
        d = np.diff(self.p[:, 0]) / fps if len(p) else np.zeros(0)
        self.pulo = np.clip(9.81 * d * d / 8, 0.04, 0.5)

    def em(self, t):
        """(x, y, z) em cada instante de `t`, em quadros. Fora do ponto, NaN."""
        t, q = np.atleast_1d(np.float64(t)), self.p
        if len(q) < 2:
            return np.full((len(t), 3), np.nan)
        i = np.clip(np.searchsorted(q[:, 0], t, "right") - 1, 0, len(q) - 2)
        dura = np.maximum(q[i + 1, 0] - q[i, 0], 1e-6)
        k = (t - q[i, 0]) / dura
        onde = q[i, 1:] + (q[i + 1, 1:] - q[i, 1:]) * k[:, None]
        onde[:, 2] += 4 * self.pulo[i] * k * (1 - k)
        onde[(t < q[0, 0]) | (t > q[-1, 0])] = np.nan
        return onde

    def de_quem(self, t):
        """A ponta de quem bateu por último. Antes do primeiro golpe, a de quem vai sacar."""
        return self.pontas[max(0, int(np.searchsorted(self.quando, t, "right")) - 1)]


def bola_na_mesa(tela, mesa, caminho, t, cores, rastro=0.5, raio=0.042):
    """A bola viva, com a sombra no tampo e o rastro. `cores`: a de cada ponta."""
    quando = np.linspace(t - rastro * caminho.fps, t, 26)
    p = caminho.em(quando)
    bons = np.isfinite(p[:, 0])
    if bons.sum() < 2:
        return
    v = mesa.ver(np.nan_to_num(p))
    for i in range(1, len(v)):
        if bons[i] and bons[i - 1]:
            k = i / len(v)
            linha(tela, v[i - 1:i + 1], cores[caminho.de_quem(quando[i])], max(1, round(mesa.metro() * 0.022 * k)), 0.75 * k)
    if not bons[-1]:
        return
    x, y, z = p[-1]
    if abs(x) < COMP / 2 and abs(y) < LARG / 2:
        linha(tela, mesa.roda(x, y, raio * (1 + z), lados=20), (4, 7, 16), max(2, round(mesa.metro() * raio)), 0.35, True)
    r = max(3.0, mesa.metro(p[-1]) * raio)
    clarao(tela, *v[-1], r * 4.5, BOLA, 0.5)
    circulo(tela, *v[-1], r, BOLA)
    circulo(tela, v[-1][0] - r * 0.28, v[-1][1] - r * 0.32, r * 0.34, (255, 232, 176))


def quique_na_mesa(tela, mesa, x, y, numero, cor, desde, raio=0.075):
    """Um quique numerado, com a onda que ele faz ao cair."""
    if desde < 0:
        return
    if desde < 0.6:
        linha(tela, mesa.roda(x, y, raio * (1 + 3.2 * freando(desde / 0.6))), cor, max(1, round(mesa.metro() * 0.014)), 1 - desde / 0.6, True)
    (cx, cy), r = mesa.ver([(x, y, 0)])[0], mesa.metro((x, y, 0)) * raio * (1 + 0.5 * math.sin(min(1, desde / 0.22) * math.pi))
    bola_numerada(tela, cx, cy, max(10, r), numero, cor)


def bola_numerada(tela, x, y, raio, numero, cor):
    """Um quique com a sua ordem. O contorno na cor da mesa separa duas bolas que caíram quase no mesmo lugar."""
    circulo(tela, x, y, raio + max(2, raio * 0.16), TAMPO)
    circulo(tela, x, y, raio, cor)
    texto(tela, (x, y), str(numero), max(10, round(raio * 1.45)), TINTA)


# ---- os golpes e a velocidade da bola

def salto(desde):
    """De 1 a 0 logo depois de um golpe."""
    return max(0.0, 1 - desde / 0.28) if desde >= 0 else 0.0


def numero(tela, x, y, alto, valor, legenda, cor, pulo=0.0, forca=1.0):
    """Um número grande com a legenda embaixo, preso à esquerda. `pulo`: de 1 a 0, logo depois de mudar."""
    texto(tela, (x, y + alto * 0.38), valor, round(alto * 0.84 * (1 + 0.14 * pulo) / 2) * 2, misturar(BRANCO, cor, min(1, 0.25 + pulo * 1.4)), ancora="lm", forca=forca)
    texto(tela, (x, y + alto * 0.90), legenda, max(24, round(alto * 0.22)), CLARO, ancora="lm", forte=False, forca=forca)


def barras(tela, regiao, golpes, desde, maximo, cabem=12):
    """Uma barra por golpe, da altura da velocidade da bola e na cor de quem bateu; sem medida, fica só um ponto. `golpes`: [(km/h ou None, cor)]."""
    x, y, larg, alto = regiao
    passo, chao = larg / cabem, y + alto
    linha(tela, [(x, chao + 1), (x + larg, chao + 1)], BRANCO, 2, 0.35)
    novos = golpes[-cabem:]
    for i, (kmh, cor) in enumerate(novos):
        ultimo = i == len(novos) - 1
        x1, l = round(x + i * passo + passo * 0.16), max(4, round(passo * 0.68))
        if kmh is None:
            circulo(tela, x1 + l / 2, chao - l * 0.4, max(3.0, l * 0.24), cor, 1.0 if ultimo else 0.6)
            continue
        h = max(6, round(alto * (0.12 + 0.88 * min(1, kmh / maximo)) * (freando(desde / 0.22) if ultimo else 1)))
        tinta(tela, x1, chao - h, placa(l, h, min(l, h) // 4), cor, 1.0 if ultimo else 0.5)


@lru_cache(64)
def sombra_do_texto(t, tam, ancora):
    m, dx, dy = letreiro(t, tam, True, ancora)
    f = round(tam * 0.4)
    return cv2.convertScaleAbs(cv2.GaussianBlur(cv2.copyMakeBorder(m, f, f, f, f, cv2.BORDER_CONSTANT, value=0), (0, 0), tam * 0.12), alpha=2.2), dx - f, dy - f


def texto_no_video(tela, xy, t, tam, cor, forca=1.0, ancora="mm"):
    """Letra solta em cima da imagem, com uma sombra em volta para ler em qualquer fundo."""
    m, dx, dy = sombra_do_texto(t, int(tam), ancora)
    tinta(tela, xy[0] + dx, xy[1] + dy, m, (4, 7, 16), 0.75 * forca)
    texto(tela, xy, t, int(tam), cor, ancora=ancora, forca=forca)


def velocidade_na_bola(tela, x, y, kmh, cor, desde, dura, tam, lugar):
    """A velocidade saindo de onde a raquete encontrou a bola: aparece com um salto, sobe um pouco e some."""
    if not 0 <= desde < dura:
        return
    vx, vy, vl, va = lugar
    forca = min(1.0, desde / 0.06) * (1 - macio((desde - dura + 0.25) / 0.25))
    maior = round(tam * (1 + 0.35 * (1 - freando(desde / 0.18))) / 2) * 2
    n, pequena = str(kmh), round(tam * 0.46)
    meia = (largura(n, tam) + largura("km/h", pequena) + tam * 0.16) / 2
    x = float(np.clip(x, vx + meia + 12, vx + vl - meia - 12))
    y = float(np.clip(y - tam * (1.25 + 0.35 * freando(desde / dura)), vy + tam, vy + va - tam))
    texto_no_video(tela, (x - meia, y), n, maior, cor, forca, "lm")
    texto_no_video(tela, (x + meia, y + tam * 0.16), "km/h", pequena, BRANCO, forca, "rm")


def fita(tela, regiao, pontos, atual, quanto):
    """Um traço para cada ponto do vídeo, que vai enchendo. `pontos`: a cor de quem ganhou cada um, ou None; `quanto`: de 0 a 1, do atual."""
    x, y, larg, alto = regiao
    passo = larg / len(pontos)
    vao = 0 if passo < 5 else max(2, min(8, round(passo * 0.12)))
    for i, cor in enumerate(pontos):
        a, b = x + i * passo, x + (i + 1) * passo - vao
        poligono_ou_fio(tela, a, b, y, alto, BRANCO, 0.28)
        if i <= atual:
            poligono_ou_fio(tela, a, a + (b - a) * (1 if i < atual else min(1.0, max(0.0, quanto))), y, alto, cor if cor and i < atual else BRANCO, 1.0)


def poligono_ou_fio(tela, a, b, y, alto, cor, forca):
    a, b = round(a), round(b)
    if b > a:
        tinta(tela, a, y, placa(b - a, alto, alto // 2) if b - a > alto else np.full((alto, b - a), 255, np.uint8), cor, forca)


def chapa(tela, regiao, forca=0.82):
    """Um fundo escuro atrás dos números, quando eles ficam em cima da imagem."""
    x, y, l, a = regiao
    tinta(tela, x, y, placa(l, a, 14), PISO, forca)


def faixa_do_ponto(tela, meio, y, t, cor, tam, desde, largo):
    """De quem foi o ponto: a faixa abre do meio para os lados e a frase aparece dentro."""
    abre = freando(desde / 0.28)
    if abre <= 0:
        return
    while tam > 24 and largura(t, tam) + tam * 1.6 > largo:
        tam -= 2
    larg, alto = round(largura(t, tam) + tam * 1.6), round(tam * 1.7)
    m = placa(larg, alto, round(tam * 0.3))
    corte = round(larg / 2 * (1 - abre))
    if larg - 2 * corte > 4:
        tinta(tela, round(meio - larg / 2) + corte, round(y - alto / 2), m[:, corte:larg - corte], cor)
        texto(tela, (meio, y), t, tam, TINTA, forca=macio((desde - 0.12) / 0.16))


# ---- o placar em cima da mesa

SEGUNDOS_DA_VIRADA = 0.75


def placar_na_mesa(tela, regiao, linhas, com_pontos, virada=None):
    """Uma metade da mesa para cada jogador. `linhas`: (nome, cor, sets, pontos, está sacando).
    `virada`: (linha de quem fez o ponto, segundos desde que ele acabou): a metade dele acende e o número sobe."""
    x, y, larg, alto = regiao
    if not com_pontos and larg > 5 * alto:                                # sem placar basta um nome de cada lado da rede
        for i, (nome, cor, *_) in enumerate(linhas):
            tela[y:y + alto, x + i * (larg // 2):x + (i + 1) * (larg // 2)] = lado_do_placar(larg // 2, alto, nome, cor)
        g = max(4, round(alto * 0.055))
        cv2.rectangle(tela, (x + g // 2, y + g // 2), (x + larg // 2 * 2 - g // 2 - 1, y + alto - g // 2 - 1), BRANCO, g)
        cv2.rectangle(tela, (x + larg // 2 - g // 2, y - g * 2), (x + larg // 2 + g // 2, y + alto + g * 2), BRANCO, -1)
        return
    meia = alto // 2
    for i, linha_ in enumerate(linhas):
        y1, passou = y + i * meia, virada[1] if virada and virada[0] == i else 9
        tela[y1:y1 + meia, x:x + larg] = metade_do_placar(larg, meia, linha_, com_pontos)
        if passou < SEGUNDOS_DA_VIRADA:                # acesa na cor dele; depois a luz sai para a direita
            corte = round(larg * macio((passou - 0.45) / (SEGUNDOS_DA_VIRADA - 0.45)))
            if corte < larg:
                tela[y1:y1 + meia, x + corte:x + larg] = metade_do_placar(larg, meia, linha_, com_pontos, True, round(macio(passou / 0.3), 2))[:, corte:]
    g = max(4, round(alto * 0.026))
    cv2.rectangle(tela, (x + g // 2, y + g // 2), (x + larg - g // 2 - 1, y + meia * 2 - g // 2 - 1), BRANCO, g)
    cv2.rectangle(tela, (x - g * 3, y + meia - g // 2), (x + larg + g * 3, y + meia + g // 2), BRANCO, -1)


@lru_cache(8)
def lado_do_placar(larg, alto, nome, cor):
    lado, corpo = np.empty((alto, larg, 3), np.uint8), round(alto * 0.52)
    lado[:] = MESA
    if largura(nome, round(corpo * 0.7)) > larg * 0.84:
        nome = nome.split()[0]
    texto(lado, (larg / 2, alto / 2), nome, corpo, cor, maximo=larg * 0.84)
    lado.flags.writeable = False
    return lado


@lru_cache(64)
def metade_do_placar(larg, meia, linha_, com_pontos, acesa=False, subiu=1.0):
    """`subiu`: de 0 a 1, o quanto o número novo já tomou o lugar do antigo."""
    nome, cor, sets, pontos, saca = linha_
    metade = np.empty((meia, larg, 3), np.uint8)
    metade[:] = cor if acesa else MESA
    por_cima, meio, tam = TINTA if acesa else cor, meia / 2, round(meia * 0.92)
    livre, corpo = larg - meia * (3.0 if com_pontos else 0.7), round(meia * 0.52)
    if largura(nome, round(corpo * 0.7)) > livre:      # comprido demais para ler no celular: só o primeiro nome
        nome = nome.split()[0]
    texto(metade, (meia * 0.28, meio), nome, corpo, por_cima, ancora="lm", maximo=livre)
    if com_pontos:
        if saca:                                       # a bola fica com quem saca
            circulo(metade, larg - meia * 2.32, meio, meia * 0.13, TINTA if acesa else BOLA)
        texto(metade, (larg - meia * 1.72, meio), str(sets), round(meia * 0.52), TINTA if acesa else MESA_CLARA)
        cx = larg - meia * 0.72
        texto(metade, (cx, meio + (1 - subiu) * meia), str(pontos), tam, por_cima)
        if subiu < 1:
            texto(metade, (cx, meio - subiu * meia), str(pontos - 1), tam, por_cima)
    metade.flags.writeable = False
    return metade


def contagens(tela, regiao, dados):
    """Números lado a lado, separados por um fio. `dados`: (rótulo, valor, cor)."""
    x, y, larg, alto = regiao
    passo = larg / len(dados)
    for i, (rotulo, valor, cor) in enumerate(dados):
        cx = x + passo * (i + 0.5)
        if i:
            cv2.line(tela, (round(x + passo * i), round(y + alto * 0.12)), (round(x + passo * i), round(y + alto * 0.88)), misturar(PISO, CLARO, 0.6), 2)
        texto(tela, (cx, y + alto * 0.36), valor, round(alto * 0.72), cor, maximo=passo - 16)
        texto(tela, (cx, y + alto * 0.87), rotulo, round(max(24, alto * 0.22)), CLARO, forte=False, maximo=passo - 14)


def etiqueta(tela, x, y, t, cor, tam=30, forca=1.0, bico=True):
    """O nome em cima do jogador, com um bico apontando para ele. (x, y): a ponta do bico."""
    larg, alto = round(largura(t, tam)) + round(tam * 0.9), round(tam * 1.32)
    b = round(tam * 0.3) if bico else 0
    m = np.zeros((alto + b, larg), np.uint8)
    m[:alto] = placa(larg, alto, round(tam * 0.3))
    if b:
        poligono(m, [(larg / 2 - b, alto - 1), (larg / 2 + b, alto - 1), (larg / 2, alto + b)], 255)
    x0, y0 = x - larg / 2, y - alto - b
    tinta(tela, x0 + 2, y0 + 3, m, (4, 7, 16), 0.35 * forca)
    tinta(tela, x0, y0, m, cor, forca)
    texto(tela, (round(x0) + larg / 2, round(y0) + alto / 2), t, tam, TINTA, forca=forca)


def seta(tela, x, y, cor, tam=30, forca=1.0):
    """Só o bico da etiqueta, quando o nome já foi lido. (x, y): a ponta."""
    m, b = np.zeros((round(tam * 0.62), round(tam * 0.9)), np.uint8), tam * 0.06
    poligono(m, [(b, b), (m.shape[1] - b, b), (m.shape[1] / 2, m.shape[0] - b)], 255)
    x0, y0 = x - m.shape[1] / 2, y - m.shape[0]
    tinta(tela, x0 + 2, y0 + 3, m, (4, 7, 16), 0.4 * forca)
    tinta(tela, x0, y0, m, cor, forca)


def aviso(tela, x, y, t, cor=PISO, por_cima=BRANCO, tam=34):
    """Etiqueta de canto."""
    larg, alto = round(largura(t, tam)) + round(tam * 1.1), round(tam * 1.6)
    tinta(tela, x, y, placa(larg, alto, round(tam * 0.34)), cor, 0.92)
    texto(tela, (x + larg / 2, y + alto / 2), t, tam, por_cima)


NOME = "AI Table Tennis"


def marca(tela, x, y, tam, forca=1.0):
    """O símbolo e o nome. (x, y): o meio da altura, à esquerda. Devolve a largura."""
    alto, larg = tam * 0.62, tam * 1.02
    g = max(2, round(tam * 0.06))
    linha(tela, [(x, y - alto / 2), (x + larg, y - alto / 2), (x + larg, y + alto / 2), (x, y + alto / 2)], BRANCO, g, forca, True)
    linha(tela, [(x + larg / 2, y - alto * 0.72), (x + larg / 2, y + alto * 0.72)], BRANCO, g, forca)
    circulo(tela, x + larg * 0.75, y, tam * 0.16, BOLA, forca)
    texto(tela, (x + larg + tam * 0.34, y), NOME, round(tam), BRANCO, ancora="lm", forca=forca)
    return larg + tam * 0.34 + largura(NOME, round(tam))


# ---- a bola no vídeo de verdade

def rastro_de_luz(tela, pontos, cores, grosso, lugar, brilho=1.0, fim=(0.12, 0.15)):
    """O caminho da bola como um rastro de luz que afina. `pontos`: do mais antigo ao mais novo, em pixels da tela;
    `cores`: a de cada um; `lugar`: (x, y, largura, altura) do vídeo, de onde a luz não sai; `fim`: a força e a grossura na ponta antiga."""
    if len(pontos) < 2:
        return
    vx, vy, vl, va = lugar
    p, n = np.asarray(pontos, float), len(pontos)
    folga = int(grosso * 6 + 12)
    x1, y1 = np.floor(np.maximum(p.min(0) - folga, (vx, vy))).astype(int)
    x2, y2 = np.ceil(np.minimum(p.max(0) + folga, (vx + vl, vy + va))).astype(int)
    if x2 - x1 < 8 or y2 - y1 < 8:
        return
    w, h = int(x2 - x1), int(y2 - y1)
    camada, q = np.zeros((h * 2, w * 2, 4), np.uint8), np.round((p - (x1, y1)) * 32).astype(int)      # no dobro do tamanho: a linha pode afinar de meio em meio pixel
    for i in range(1, n):
        k = i / (n - 1)
        forte = fim[0] + (1 - fim[0]) * k * k
        cv2.line(camada, tuple(map(int, q[i - 1])), tuple(map(int, q[i])), [int(c * forte) for c in cores[i]] + [int(255 * forte)], max(1, round(2 * grosso * (fim[1] + (1 - fim[1]) * k))), cv2.LINE_8, 4)
    camada = cv2.resize(camada, (w, h), interpolation=cv2.INTER_AREA)
    aqui = tela[y1:y2, x1:x2]
    halo = cv2.GaussianBlur(cv2.resize(camada[..., :3], (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA), (0, 0), max(1.0, grosso * 0.45))
    acender(aqui, cv2.convertScaleAbs(cv2.resize(halo, (w, h)), alpha=1.8 * brilho))
    colar(tela, int(x1), int(y1), camada)


def suave(pontos, quebras, partes=4):
    """Curva que passa por todos os pontos, um por quadro. Nas `quebras` (quique e golpe) o bico fica; no resto ela é lisa.
    Devolve (pontos, a que índice cada um pertence)."""
    p, n = np.asarray(pontos, float), len(pontos)
    if n < 3:
        return p, np.arange(n, dtype=float)
    saida, donos = [], []
    for i in range(n - 1):
        a = p[i + 1] - p[i] if i == 0 or i in quebras else (p[i + 1] - p[i - 1]) / 2
        b = p[i + 1] - p[i] if i + 1 == n - 1 or i + 1 in quebras else (p[i + 2] - p[i]) / 2
        for k in np.arange(partes) / partes:
            k2, k3 = k * k, k * k * k
            saida.append((2 * k3 - 3 * k2 + 1) * p[i] + (k3 - 2 * k2 + k) * a + (3 * k2 - 2 * k3) * p[i + 1] + (k3 - k2) * b)
            donos.append(i + k)
    return np.array(saida + [p[-1]]), np.array(donos + [n - 1.0])


# ---- abertura: a bola quica em cada metade e acende o nome pintado nela

SEGUNDOS_DA_ABERTURA = 2.6
QUIQUE_1, QUIQUE_2, CHEGADA = 0.30, 0.56, 0.80       # em fração da abertura


@lru_cache(2)
def tampo_com_nomes(nomes, cores, larg=760):
    """Três tampos em pé, com nomes[0] embaixo: ninguém aceso, o primeiro aceso, os dois."""
    alto, prontos = round(larg / MESA_EM_PE), []
    for acesos in range(3):
        t = riscar_tampo(larg)
        for i, nome in enumerate(nomes):
            tam = round(larg * 0.30)
            while tam > 24 and largura(nome, tam) > larg * 0.84:
                tam -= 2
            m, _, _ = letreiro(nome, tam, True, "mm")
            m = cv2.resize(m, (m.shape[1], round(m.shape[0] * 1.55)), interpolation=cv2.INTER_CUBIC)       # mais alto: deitado na mesa ele encolhe
            aceso = acesos > i
            tinta(t, larg / 2 - m.shape[1] / 2, alto * (0.75 if i == 0 else 0.25) - m.shape[0] / 2, m, cores[i] if aceso else misturar(TAMPO, BRANCO, 0.16))
        prontos.append(t)
    return prontos


def abertura(t, W, H, nomes, cores, legenda, fundo):
    """Um quadro da abertura; t de 0 a 1. A câmera começa em cima da mesa, como no símbolo, e desce enquanto a bola joga. `fundo`: o cenario()."""
    em_pe, tela = H >= W, por_cenario(fundo, W, H, t * 0.6, 0.45 + 0.55 * macio(t / 0.3))
    desce = macio(t / 0.62)
    regiao = (W * 0.07, H * 0.2, W * 0.86, H * 0.58) if em_pe else (W * 0.14, H * 0.15, W * 0.72, H * 0.74)
    subida, giro = 88 - (46 if em_pe else 52) * desce, 180 + 10 * (1 - desce) - 7 * t
    mesa = Mesa(regiao, giro, subida, longe=4.6 - 0.5 * macio(t), teto=0.1)
    acesos = (t >= QUIQUE_1) + (t >= QUIQUE_2)
    por_mesa(tela, mesa, tampo_com_nomes(tuple(nomes), tuple(cores))[acesos])
    # a bola: sai de trás de mim, quica no meu lado, passa a rede, quica no outro e volta na direção da câmera
    lances = ((0.02, (-2.3, 0.34, 0.5)), (QUIQUE_1, (-0.68, 0.0, 0.0)), (QUIQUE_2, (0.68, 0.0, 0.0)), (CHEGADA, (0.1, 0.0, 0.75)))

    def onde(t):
        for (ta, a), (tb, b) in zip(lances, lances[1:]):
            if t <= tb:
                k = max(0.0, (t - ta) / (tb - ta))
                p = np.float64(a) + (np.float64(b) - a) * k
                p[2] += (0.5 if tb < CHEGADA else 0.1) * 4 * k * (1 - k)
                return p
        return np.float64(lances[-1][1])

    for (x, y, _), quando, cor in ((lances[1][1], QUIQUE_1, cores[0]), (lances[2][1], QUIQUE_2, cores[1])):
        depois = (t - quando) * SEGUNDOS_DA_ABERTURA
        if 0 <= depois < 0.7:
            for atraso in (0, 0.12):
                k = (depois - atraso) / 0.55
                if 0 < k < 1:
                    linha(tela, mesa.roda(x, y, 0.08 + 0.62 * freando(k)), cor, max(2, round(mesa.metro() * 0.018 * (1 - k))), 1 - k, True)
            clarao(tela, *mesa.ver([(x, y, 0)])[0], mesa.metro() * 0.9, cor, 0.5 * (1 - depois / 0.7) ** 2)
    menor, some = min(W, H), 1 - macio((t - CHEGADA) / 0.08)
    tam = round(menor * 0.052)
    larg = tam * 1.36 + largura(NOME, tam)
    marca(tela, (W - larg) / 2, H * (0.1 if em_pe else 0.085), tam, macio(t / 0.12) * some)
    if legenda:
        texto(tela, (W / 2, H * (0.9 if em_pe else 0.925)), legenda, round(menor * 0.042), CLARO, forte=False, maximo=W * 0.9, forca=macio((t - 0.12) / 0.14) * some)
    if t < CHEGADA:
        antes = np.stack([onde(max(0.02, t - j * 0.006)) for j in range(16, -1, -1)])
        v = mesa.ver(antes)
        rastro_de_luz(tela, v, [BOLA] * len(v), mesa.metro() * 0.05, (0, 0, W, H), 0.8)
        p = antes[-1]
        if abs(p[0]) < COMP / 2:
            linha(tela, mesa.roda(p[0], p[1], 0.04 + 0.04 * p[2], lados=24), (4, 7, 16), max(3, round(mesa.metro() * 0.05)), 0.4 / (1 + 2 * p[2]), True)
        r = mesa.metro(p) * 0.062
        clarao(tela, *v[-1], r * 5, BOLA, 0.55)
        circulo(tela, *v[-1], r, BOLA)
        circulo(tela, v[-1][0] - r * 0.3, v[-1][1] - r * 0.34, r * 0.32, (255, 232, 176))
    else:                                          # ela vem até a câmera e cobre a tela: é a cortina para o primeiro ponto
        k = ((t - CHEGADA) / (1 - CHEGADA) * 1.08) ** 2.2
        cx, cy = mesa.ver([lances[-1][1]])[0]
        cx, cy = cx + (W / 2 - cx) * min(1, k), cy + (H / 2 - cy) * min(1, k)
        r = mesa.metro(lances[-1][1]) * 0.062
        circulo(tela, cx, cy, r + k * math.hypot(W, H) * 0.56, BOLA)
    return tela


def abrir_cortina(tela, t):
    """A bola que cobria tudo se abre e mostra o primeiro ponto."""
    H, W = tela.shape[:2]
    r = macio(t) * math.hypot(W, H) * 0.52
    m = np.zeros((H, W), np.uint8)
    circulo(m, W / 2, H / 2, r, 255)
    fora = np.empty_like(tela)
    fora[:] = BOLA
    fora[m == 255] = 0
    dentro = cv2.multiply(tela, cv2.cvtColor(m, cv2.COLOR_GRAY2BGR), scale=1 / 255)
    return cv2.add(dentro, cv2.multiply(fora, cv2.cvtColor(255 - m, cv2.COLOR_GRAY2BGR), scale=1 / 255))


def passar_a_rede(antiga, nova, t):
    """De um ponto para o outro: a rede varre a imagem, com a bola na frente. A imagem que sai é empurrada por ela."""
    H, W = nova.shape[:2]
    x, saida = round(macio(t) * (W + 80)) - 40, nova.copy()
    if x < W:
        a, anda = max(0, x), max(0, round(x * 0.12))
        saida[:, a:] = antiga[:, max(0, a - anda):W - anda] if anda else antiga[:, a:]
    if x > 0:                                          # a sombra da rede no que acabou de aparecer
        s = min(x, W // 9)
        fim = min(W, x)
        if fim > x - s:
            r = np.linspace(1, 0.45, s, dtype=np.float32)[:max(0, fim - (x - s))]
            pedaco = saida[:, x - s:fim]
            pedaco[:] = (pedaco * r[None, :pedaco.shape[1], None]).astype(np.uint8)
    g = max(6, W // 130)
    cv2.rectangle(saida, (x - g // 2, 0), (x + g // 2, H), BRANCO, -1)
    cy = H * (0.5 - 0.22 * math.sin(t * math.pi))
    for j in range(7, 0, -1):
        circulo(saida, x - j * W * 0.012 * math.sin(t * math.pi), cy + j * 1.5, H * 0.045 * (1 - j * 0.1), BOLA, 0.22)
    circulo(saida, x, cy, H * 0.045, BOLA)
    return saida


# ---- resumo final, que também vira a imagem para compartilhar

RESUMO = {  # título, placar (x, y, largura), números, comparação, título do mapa, mesa (centro x, topo, altura), marca, legenda
    "vertical": ((60, 104, 100), (78, 176, 924), (40, 436, 1000, 150), (78, 614, 924, 94), (540, 930, 46, "mm"), (540, 1072, 722), (60, 1872, 38), (1020, 1872, 36, "rm")),
    "horizontal": ((80, 116, 108), (98, 196, 800), (80, 424, 836, 164), (98, 626, 800, 92), None, (1420, 116, 848), (80, 1022, 38), (916, 1022, 36, "rm")),
    "quadrado": ((48, 88, 78), (62, 146, 470), (40, 356, 514, 130), (48, 540, 498, 100), None, (808, 150, 760), (48, 968, 34), (48, 1016, 32, "lm")),
}
RESUMO["transmissao"] = RESUMO["horizontal"]
SEGUNDOS_ATE_CIMA = 1.0                               # a câmera leva este tempo para subir até a vista de cima
CAINDO = (0.9, 2.8)                                   # quando o primeiro quique do jogo cai no mapa, e em quanto tempo caem todos


def comparar(tela, regiao, linhas, s):
    """Os dois lado a lado: uma barra de cada um, saindo do meio. `linhas`: (o quê, eu, o outro); `s`: segundos desde o começo."""
    x, y, larg, passo = regiao
    tam, meio = round(passo * 0.54), x + larg / 2
    livre, letra = larg / 2 - tam * 1.9, round(passo * 0.36)
    while letra > 20 and max(largura(l[0], letra, False) for l in linhas) > larg * 0.76:
        letra -= 1
    for i, (rotulo, *valores) in enumerate(linhas):
        cresce, topo = freando((s - 0.35 - i * 0.14) / 0.8), y + i * passo
        texto(tela, (meio, topo + passo * 0.24), rotulo, letra, CLARO, forte=False, forca=min(1, cresce * 2))
        for lado, (valor, cor) in enumerate(zip(valores, (EU, OUTRO))):
            fim, ganha = x + larg * lado, valor >= max(valores)
            texto(tela, (fim, topo + passo * 0.5), str(round(valor * cresce)), tam, cor, ancora="rm" if lado else "lm", forca=min(1, cresce * 2) * (1 if ganha else 0.72))
            grossa = max(8, round(passo * 0.16))
            tinta(tela, meio + 4 if lado else meio - 4 - livre, topo + passo * 0.6, placa(round(livre), grossa, grossa // 2), BRANCO, 0.12)
            tudo = round(livre * valor / max(1, *valores) * cresce)
            if tudo > grossa:
                tinta(tela, meio + 4 if lado else meio - 4 - tudo, topo + passo * 0.6, placa(tudo, grossa, grossa // 2), cor, 1 if ganha else 0.6)


def resumo(s, W, H, formato, titulo, linhas, com_pontos, numeros, contra, quiques, bolas, legenda, fundo, dura):
    """Um quadro do resumo, `s` segundos depois de ele começar. linhas[0] sou eu, embaixo na mesa. `numeros`: [(o quê, valor)];
    `contra`: [(o quê, eu, o outro)]; `quiques`: (x, y) de todos, na ordem do jogo; `bolas`: em vez deles, os de um ponto só,
    numerados, (x, y, cor); `fundo`: o cenario(); `dura`: quantos segundos ele fica na tela."""
    (tx, ty, tt), (px, py, pl), lista, comparacao, mapa, (cx, topo, alto), (rx, ry, rt), (lx, ly, lt, preso) = RESUMO[formato]
    largo, tela = round(alto * MESA_EM_PE), por_cenario(fundo, W, H, min(1.0, s / dura), 0.8)
    texto(tela, (tx, ty), titulo, tt, ancora="lm", maximo=pl)
    pa = round(pl * (0.24 if W != H else 0.31))
    if not com_pontos:
        pa //= 2 if W != H else 1
        py += round(pl * 0.06)
    placar_na_mesa(tela, (px, py, pl, pa // 2 * 2), linhas, com_pontos)
    conta = freando(s / 1.0)                       # os números sobem do zero
    contagens(tela, lista, [(r, (f"{v * conta:.1f}".replace(".", ",") if isinstance(v, float) else str(round(v * conta))), BRANCO) for r, v in numeros])
    comparar(tela, comparacao, contra, s)
    if mapa:
        mx, my, mt, onde = mapa
        texto(tela, (mx, my), "Onde a bola quicou", mt, ancora=onde)
    # a mesa chega deitada, como no vídeo, e a câmera sobe até ficar em cima dela
    sobe, regiao = freando(s / SEGUNDOS_ATE_CIMA), (cx - largo / 2, topo, largo, alto)
    parada = Mesa(regiao, 180, 90, longe=5.2, escala=alto / COMP * 5.2, centro=(cx, topo + alto / 2))
    mesa = parada if sobe >= 1 else Mesa(regiao, 180 + 16 * (1 - sobe), 38 + 52 * sobe, longe=5.2, escala=parada.escala, centro=parada.centro)
    textura = riscar_tampo(largo)
    caiu = len(quiques) * (s - CAINDO[0]) / CAINDO[1]  # o jogo inteiro passa de novo: cada quique cai no lugar em que caiu, na ordem
    if not bolas:
        teto = teto_do_calor(medir_calor(quiques, 1.0))
        pintar_calor(textura, (0, 0, largo, alto), medir_calor(quiques[:max(0, math.ceil(caiu))], teto))
        cv2.line(textura, (largo // 2, 8), (largo // 2, alto - 8), LINHA_MESA, 1)
    if sobe >= 1:
        sombra_da_mesa(tela, mesa)
        x, y = round(regiao[0]), topo
        tela[y:y + textura.shape[0], x:x + largo] = textura
        por_rede(tela, mesa)
    else:
        por_mesa(tela, mesa, textura)
    if not bolas and quiques and sobe > 0.9:
        for n in range(max(0, math.ceil(caiu) - 60), min(len(quiques), math.ceil(caiu))):
            desde = (caiu - n) / len(quiques) * CAINDO[1]
            if 0 <= desde < 0.45:
                x, y = (0.5 - quiques[n][1]) * COMP, (0.5 - quiques[n][0]) * LARG
                linha(tela, mesa.roda(x, y, 0.04 + 0.2 * freando(desde / 0.45), lados=28), BRANCO, max(2, round(alto / 260)), 0.8 * (1 - desde / 0.45), True)
    if bolas:
        lugar = [((0.5 - y) * COMP, (0.5 - x) * LARG) for x, y, _ in bolas]
        for n in range(1, len(bolas)):             # o caminho de um quique ao outro acende e se apaga: todos juntos viram um nó
            k, some = freando((s - quando_cai(n) + 0.11) / 0.11), 1 - (s - quando_cai(n)) / 0.6
            if k > 0 and some > 0:
                a, b = np.float64(lugar[n - 1]), np.float64(lugar[n])
                linha(tela, mesa.ver([(*a, 0), (*(a + (b - a) * k), 0)]), bolas[n][2], 3, 0.7 * min(1.0, some))
        for n, (x, y) in enumerate(lugar):
            quique_na_mesa(tela, mesa, x, y, n + 1, bolas[n][2], s - quando_cai(n), raio=0.071)
    tam, nomes = round(alto * 0.05), macio((s - 0.5) / 0.4)
    texto(tela, (cx, topo - tam * 0.75 - alto * 0.032), linhas[1][0], tam, linhas[1][1], maximo=largo * 1.25, forca=nomes)
    texto(tela, (cx, topo + alto + tam * 0.75 + alto * 0.032), linhas[0][0], tam, linhas[0][1], maximo=largo * 1.25, forca=nomes)
    marca(tela, rx, ry, rt)
    texto(tela, (lx, ly), legenda, lt, CLARO, ancora=preso, forte=False, maximo=lista[2] * 0.62 if preso == "rm" else lista[2])
    return tela


def quando_cai(n):
    """Em que segundo do resumo aparece o quique de número n de um ponto só."""
    return 0.6 + n * 0.14
