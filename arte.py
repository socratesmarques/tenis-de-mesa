"""O desenho dos vídeos: a mesa que vira placar, o calor em bolas, a abertura, a passagem de um ponto para o outro e o resumo.
As cores e as formas são as mesmas do site (estilo.css e mesao.js)."""
import math
import os
from functools import lru_cache

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

# azul-marinho no fundo, a mesa um tom acima, linhas em papel e a bola dourada
PISO, MESA, LINHA_MESA, MESA_CLARA = (17, 27, 52), (27, 40, 80), (112, 124, 160), (180, 188, 207)
MESA_MARCADA = (60, 74, 120)                        # o calor atrás dos quiques do ponto, na mesinha
BRANCO, CLARO, TINTA, BOLA = (246, 244, 241), (180, 188, 207), (17, 27, 52), (255, 176, 0)
EU, OUTRO = BOLA, BRANCO                            # os dois jogadores: dourado sou eu
AQUI = os.path.dirname(os.path.abspath(__file__))
FONTES = {True: [os.path.join(AQUI, "fontes", "BarlowCondensed-SemiBold.ttf"), "arialbd.ttf", "DejaVuSans-Bold.ttf"],
          False: [os.path.join(AQUI, "fontes", "BarlowCondensed-Medium.ttf"), "arial.ttf", "DejaVuSans.ttf"]}
MESA_EM_PE = 1.525 / 2.74                          # largura sobre altura da mesa vista de cima, comigo embaixo


@lru_cache(None)
def fonte(tam, forte=True):
    for nome in FONTES[forte]:
        try:
            return ImageFont.truetype(nome, tam)
        except OSError:
            pass
    return ImageFont.load_default(size=tam)


def texto(d, xy, t, tam, cor=BRANCO, ancora="mm", forte=True, maximo=None):
    while maximo and tam > 18 and d.textlength(t, font=fonte(tam, forte)) > maximo:
        tam -= 2
    d.text(xy, t, font=fonte(tam, forte), fill=cor, anchor=ancora)


def misturar(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def macio(t):
    """De 0 a 1 começando e parando devagar."""
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


@lru_cache(512)
def mascara(quatro_raios):
    """Círculo de borda lisa (raio em quartos de pixel)."""
    lado = quatro_raios // 2 + 3
    m = Image.new("L", (lado * 4, lado * 4))
    c = lado * 2
    ImageDraw.Draw(m).ellipse((c - quatro_raios, c - quatro_raios, c + quatro_raios, c + quatro_raios), fill=255)
    return m.resize((lado, lado), Image.LANCZOS)


def circulo(tela, cx, cy, raio, cor, forca=1.0):
    if raio <= 0:
        return
    m = mascara(max(2, round(raio * 4)))
    if forca < 1:
        m = m.point(lambda v: int(v * forca))
    tela.paste(cor, (round(cx - m.width / 2), round(cy - m.height / 2)), m)


def anel(tela, cx, cy, raio, grossura, cor, forca=1.0):
    fora = mascara(max(2, round(raio * 4)))
    dentro = mascara(max(2, round(max(0.5, raio - grossura) * 4)))
    furo = Image.new("L", fora.size)
    furo.paste(dentro, ((fora.width - dentro.width) // 2, (fora.height - dentro.height) // 2))
    m = ImageChops.subtract(fora, furo)
    if forca < 1:
        m = m.point(lambda v: int(v * forca))
    tela.paste(cor, (round(cx - m.width / 2), round(cy - m.height / 2)), m)


# ---- a mesa vista de cima

def mesa_de_cima(tela, regiao, em_pe):
    """O tampo com as linhas claras e a rede passando dos lados."""
    x, y, l, h = regiao
    d = ImageDraw.Draw(tela)
    g = max(3, round(max(l, h) * 0.008))
    d.rectangle((x, y, x + l, y + h), fill=MESA, outline=BRANCO, width=g)
    sobra = max(8, round(max(l, h) * 0.028))
    if em_pe:
        d.line((x + l / 2, y + g, x + l / 2, y + h - g), fill=LINHA_MESA, width=2)
        d.line((x - sobra, y + h / 2, x + l + sobra, y + h / 2), fill=BRANCO, width=g + 1)
    else:
        d.line((x + g, y + h / 2, x + l - g, y + h / 2), fill=LINHA_MESA, width=2)
        d.line((x + l / 2, y - sobra, x + l / 2, y + h + sobra), fill=BRANCO, width=g + 1)


# o calor: a mesa coberta de bolas, maiores e mais claras onde a bola mais quicou
COLUNAS, FILAS, ALCANCE, CHEIO = 17, 30, 0.15, 5
CORES = ((0, (92, 78, 58)), (0.22, (156, 112, 32)), (0.55, (255, 176, 0)), (1, (255, 242, 210)))


def cor_do_calor(t):
    k = next((i for i, (v, _) in enumerate(CORES) if v >= t), len(CORES) - 1) or 1
    (a, x), (b, y) = CORES[k - 1], CORES[k]
    return misturar(x, y, (t - a) / (b - a))


def medir_calor(lugares):
    """Quanto cada bola da grade recebe, de 0 a 1. `lugares`: (x, y) de 0 a 1 na mesa em pé."""
    onde = np.array(lugares, float).reshape(-1, 2)
    perto = lambda quantas, tamanho, v: np.exp(-((np.arange(quantas) + 0.5) / quantas - v[:, None]) ** 2 * tamanho ** 2 / (2 * ALCANCE ** 2))
    soma = perto(FILAS, 2.74, onde[:, 1]).T @ perto(COLUNAS, 1.525, onde[:, 0])
    return soma / max(CHEIO, float(soma.max()))


def pintar_calor(tela, regiao, calor, em_pe, solto=9.0, girada=False, cor=None):
    """`solto`: segundos desde que as bolas começaram a cair, da rede para os fundos. `girada`: eu do outro lado da imagem.
    `cor`: uma só para todas, quando o calor fica atrás de outra coisa."""
    x, y, l, h = regiao
    passo = (l / COLUNAS) if em_pe else (h / COLUNAS)
    for fila in range(FILAS):
        da_rede = abs(fila + 0.5 - FILAS / 2) / (FILAS / 2)
        t = min(1.0, max(0.0, solto / 0.42 - da_rede * 0.9))
        pulo = t * (1 + 0.5 * math.sin(t * math.pi)) if t < 1 else 1
        for coluna in range(COLUNAS):
            v = float(calor[fila, coluna])
            u, w = (coluna + 0.5) / COLUNAS, (fila + 0.5) / FILAS
            if girada:
                u, w = 1 - u, 1 - w
            px, py = (x + u * l, y + w * h) if em_pe else (x + (1 - w) * l, y + u * h)     # deitada: quem está embaixo passa para a esquerda
            if v < 0.04:
                circulo(tela, px, py, max(1, passo * 0.06), BRANCO, 0.2)
            elif pulo:
                circulo(tela, px, py, passo * (0.09 + 0.4 * math.sqrt(v) * pulo), cor or cor_do_calor(v))


# ---- o placar em cima da mesa

SEGUNDOS_DA_VIRADA = 0.75


def placar_na_mesa(tela, regiao, linhas, com_pontos, virada=None):
    """Uma metade da mesa para cada jogador. `linhas`: (nome, cor, sets, pontos, está sacando).
    `virada`: (linha de quem fez o ponto, segundos desde que ele acabou): a metade dele acende e o número sobe."""
    x, y, larg, alto = regiao
    meia = alto / 2
    for i, linha in enumerate(linhas):
        y1, passou = round(y + i * meia), virada[1] if virada and virada[0] == i else 9
        tela.paste(metade_do_placar(larg, round(meia), linha, com_pontos), (x, y1))
        if passou < SEGUNDOS_DA_VIRADA:                # acesa na cor dele; depois a luz sai para a direita
            corte = round(larg * macio((passou - 0.45) / (SEGUNDOS_DA_VIRADA - 0.45)))
            if corte < larg:
                acesa = metade_do_placar(larg, round(meia), linha, com_pontos, True, macio(passou / 0.3))
                tela.paste(acesa.crop((corte, 0, larg, acesa.height)), (x + corte, y1))
    d, g = ImageDraw.Draw(tela), max(4, round(alto * 0.026))
    d.rectangle((x, y, x + larg, y + alto), outline=BRANCO, width=g)
    d.line((x - g * 3, y + meia, x + larg + g * 3, y + meia), fill=BRANCO, width=g + 1)


def metade_do_placar(larg, meia, linha, com_pontos, acesa=False, subiu=1.0):
    """`subiu`: de 0 a 1, o quanto o número novo já tomou o lugar do antigo."""
    nome, cor, sets, pontos, saca = linha
    chao, tinta = (cor, TINTA) if acesa else (MESA, cor)
    metade = Image.new("RGB", (larg, meia), chao)
    d, meio, tam = ImageDraw.Draw(metade), meia / 2, round(meia * 0.92)
    livre, corpo = larg - meia * (3.0 if com_pontos else 0.7), round(meia * 0.52)
    if d.textlength(nome, font=fonte(round(corpo * 0.7))) > livre:         # comprido demais para ler no celular: só o primeiro nome
        nome = nome.split()[0]
    texto(d, (meia * 0.28, meio), nome, corpo, tinta, ancora="lm", maximo=livre)
    if com_pontos:
        if saca:                                       # a bola fica com quem saca
            circulo(metade, larg - meia * 2.32, meio, meia * 0.13, TINTA if acesa else BOLA)
        texto(d, (larg - meia * 1.72, meio), str(sets), round(meia * 0.52), TINTA if acesa else MESA_CLARA)
        cx = larg - meia * 0.72
        texto(d, (cx, meio + (1 - subiu) * meia), str(pontos), tam, tinta)
        if subiu < 1:
            texto(d, (cx, meio - subiu * meia), str(pontos - 1), tam, tinta)
    return metade


def bola_numerada(tela, d, x, y, raio, numero, cor):
    """Um quique com a sua ordem. O contorno na cor da mesa separa duas bolas que caíram quase no mesmo lugar."""
    circulo(tela, x, y, raio + 3, MESA)
    circulo(tela, x, y, raio, cor)
    texto(d, (x, y), str(numero), round(raio * 1.4), TINTA)


def contagens(d, regiao, dados):
    """Números lado a lado, separados por um fio. `dados`: (rótulo, valor, cor)."""
    x, y, larg, alto = regiao
    passo = larg / len(dados)
    for i, (rotulo, valor, cor) in enumerate(dados):
        cx = x + passo * (i + 0.5)
        if i:
            d.line((x + passo * i, y + alto * 0.12, x + passo * i, y + alto * 0.88), fill=CLARO, width=2)
        texto(d, (cx, y + alto * 0.36), valor, round(alto * 0.72), cor, maximo=passo - 16)
        texto(d, (cx, y + alto * 0.87), rotulo, round(max(24, alto * 0.22)), CLARO, forte=False, maximo=passo - 14)


# ---- abertura: a bola quica em cada metade e revela os nomes

SEGUNDOS_DA_ABERTURA = 2.4
QUIQUE_1, QUIQUE_2, CHEGADA = 0.24, 0.54, 0.80       # em fração da abertura


def abertura(t, W, H, nomes, cores, legenda):
    """Um quadro da abertura; t de 0 a 1. nomes[0] fica embaixo (ou à esquerda, nos formatos deitados)."""
    em_pe = H >= W
    tela = Image.new("RGB", (W, H), PISO)
    if em_pe:
        h = min(H * 0.74, W * 0.74 / MESA_EM_PE)
        l = h * MESA_EM_PE
    else:
        l = min(W * 0.70, H * 0.66 / MESA_EM_PE)
        h = l * MESA_EM_PE
    x, y = (W - l) / 2, (H - h) / 2
    mesa_de_cima(tela, tuple(map(round, (x, y, l, h))), em_pe)
    d, menor = ImageDraw.Draw(tela), min(W, H)
    texto(d, (W / 2, y / 2), "Raio-X do Rali", round(menor * 0.05))
    if legenda:
        texto(d, (W / 2, H - y / 2), legenda, round(menor * 0.042), CLARO, forte=False, maximo=W * 0.9)
    na_mesa = (lambda u, v: (x + u * l, y + v * h)) if em_pe else (lambda u, v: (x + (1 - v) * l, y + u * h))
    lugar = (na_mesa(0.5, 0.76), na_mesa(0.5, 0.24))
    raio = menor * 0.026
    for i, quando in enumerate((QUIQUE_1, QUIQUE_2)):
        depois, cheio = (t - quando) * SEGUNDOS_DA_ABERTURA, round((0.17 if em_pe else 0.13) * menor)
        while cheio > 20 and d.textlength(nomes[i], font=fonte(cheio)) > (l if em_pe else l / 2) * 0.8:
            cheio -= 2
        if depois < 0:
            texto(d, lugar[i], nomes[i], cheio, LINHA_MESA)
            continue
        if depois < 0.5:
            anel(tela, *lugar[i], raio * (1 + depois * 14), raio * 0.4 * (1 - depois / 0.5) + 1, cores[i], 1 - depois / 0.5)
        k = min(1, depois / 0.28)
        texto(d, lugar[i], nomes[i], round(cheio * (1 + 0.16 * math.sin(k * math.pi))), cores[i])
    # o caminho da bola: entra por baixo, quica em cada lado e volta ao meio
    pontos = [(0, na_mesa(0.22, 1.32)), (QUIQUE_1, lugar[0]), (QUIQUE_2, lugar[1]), (CHEGADA, (W / 2, H / 2))]

    def onde(t):
        for (ta, a), (tb, b) in zip(pontos, pontos[1:]):
            if t <= tb:
                k = max(0, (t - ta) / (tb - ta))
                return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, math.sin(k * math.pi)
        return *pontos[-1][1], 0

    if t < CHEGADA:
        for j in range(8, 0, -1):
            bx, by, alto = onde(max(0, t - j * 0.009))
            circulo(tela, bx, by, raio * (1 + 0.7 * alto) * (1 - j * 0.09), BOLA, 0.32 * (1 - j / 9))
        bx, by, alto = onde(t)
        circulo(tela, bx + raio * 1.6 * alto, by + raio * 1.6 * alto, raio, TINTA, 0.25)
        circulo(tela, bx, by, raio * (1 + 0.7 * alto), BOLA)
    else:                                          # a bola cresce até cobrir a tela: é a cortina para o primeiro ponto
        k = macio((t - CHEGADA) / (1 - CHEGADA) * 1.12)
        r = raio + k * k * math.hypot(W, H) * 0.52
        ImageDraw.Draw(tela).ellipse((W / 2 - r, H / 2 - r, W / 2 + r, H / 2 + r), fill=BOLA)
    return tela


def abrir_cortina(tela, t):
    """A bola que cobria tudo se abre e mostra o primeiro ponto."""
    W, H = tela.size
    r = macio(t) * math.hypot(W, H) * 0.52
    furo = Image.new("L", (W, H))
    ImageDraw.Draw(furo).ellipse((W / 2 - r, H / 2 - r, W / 2 + r, H / 2 + r), fill=255)
    return Image.composite(tela, Image.new("RGB", (W, H), BOLA), furo)


def passar_a_rede(antiga, nova, t):
    """De um ponto para o outro: a rede varre a imagem, com a bola na frente."""
    W, H = nova.size
    x = round(macio(t) * (W + 80)) - 40
    if x < W:
        a = max(0, x)
        nova.paste(antiga.crop((a, 0, W, H)), (a, 0))
    g = max(6, W // 130)
    d = ImageDraw.Draw(nova)
    d.rectangle((x - g // 2, 0, x + g // 2, H), fill=BRANCO)
    circulo(nova, x, H * (0.5 - 0.22 * math.sin(t * math.pi)), H * 0.045, BOLA)
    return nova


# ---- resumo final, que também vira a imagem para compartilhar

RESUMO = {  # título, placar, números, título do mapa, mesa (centro x, topo, altura), marca, legenda
    "vertical": ((60, 112, 108), (78, 194, 924, 210), (40, 450, 1000, 170), (540, 690, 54, "mm"), (540, 872, 850), (60, 1868, 40, "lm"), (1020, 1868, 40, "rm")),
    "horizontal": ((80, 136, 124), (98, 244, 800, 240), (80, 556, 840, 200), (80, 842, 58, "lm"), (1420, 116, 848), (80, 1016, 40, "lm"), (930, 1016, 40, "rm")),
    "quadrado": ((48, 92, 88), (66, 176, 470, 210), (36, 440, 530, 150), (48, 690, 50, "lm"), (816, 126, 828), (48, 978, 34, "lm"), (48, 1022, 34, "lm")),
}
RESUMO["transmissao"] = RESUMO["horizontal"]


def resumo(s, W, H, formato, titulo, linhas, com_pontos, numeros, calor, bolas, legenda):
    """Um quadro do resumo, `s` segundos depois de ele começar. linhas[0] sou eu, embaixo na mesa.
    `calor`: a grade já medida; `bolas`: em vez dela, os quiques numerados de um ponto só, (x, y, cor)."""
    (tx, ty, tt), placar, lista, (mx, my, mt, onde), (cx, topo, alto), marca, embaixo = RESUMO[formato]
    tela = Image.new("RGB", (W, H), PISO)
    d = ImageDraw.Draw(tela)
    texto(d, (tx, ty), titulo, tt, ancora="lm", maximo=placar[0] + placar[2] - tx)
    placar_na_mesa(tela, placar, linhas, com_pontos)
    conta = macio(s / 0.8)                         # os números sobem do zero
    contagens(d, lista, [(r, (f"{v * conta:.1f}".replace(".", ",") if isinstance(v, float) else str(round(v * conta))), BRANCO) for r, v in numeros])
    texto(d, (mx, my), "Onde a bola quicou", mt, ancora=onde, maximo=lista[2])
    texto(d, (mx, my + mt), "Os números dão a ordem" if bolas else "Bola maior, mais quiques ali" if calor.any() else "Não deu para ver a bola neste vídeo", round(mt * 0.72), CLARO, ancora=onde, forte=False, maximo=lista[2])
    largo = round(alto * MESA_EM_PE)
    regiao = (round(cx - largo / 2), topo, largo, alto)
    mesa_de_cima(tela, regiao, True)
    if bolas:
        for n, (x, y, cor) in enumerate(bolas):
            if s > 0.3 + n * 0.12:
                px, py, r = regiao[0] + x * largo, topo + y * alto, alto * 0.026
                bola_numerada(tela, d, px, py, r, n + 1, cor)
    else:
        pintar_calor(tela, regiao, calor, True, solto=s - 0.25)
        d.line((regiao[0] + largo / 2, topo + 8, regiao[0] + largo / 2, topo + alto - 8), fill=LINHA_MESA, width=1)
    tam = round(alto * 0.05)
    texto(d, (cx, topo - tam * 1.2), linhas[1][0], tam, linhas[1][1], maximo=largo * 1.25)
    texto(d, (cx, topo + alto + tam * 1.2), linhas[0][0], tam, linhas[0][1], maximo=largo * 1.25)
    for (px, py, tam, ancora), frase, forte in ((marca, "Raio-X do Rali", True), (embaixo, legenda, False)):
        texto(d, (px, py), frase, tam, BRANCO if forte else CLARO, ancora=ancora, forte=forte)
    return tela
