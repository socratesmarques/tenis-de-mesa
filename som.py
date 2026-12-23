"""O som do vídeo pronto: o do jogo, cortado junto com a imagem, e os efeitos (a rede que passa, a bola, o ponto, o replay e o resumo).
Todos os efeitos são feitos aqui, por conta: nenhum arquivo de fora, nada com dono."""
import json
import os
import subprocess
import wave
from functools import lru_cache

import numpy as np

TAXA = 48000
PEDACO = 20                               # segundos misturados por vez: uma partida inteira não cabe na memória
ENTRA, SAI = 0.03, 0.18                   # o som do jogo não começa nem acaba de repente


def tempo(segundos):
    return np.arange(round(segundos * TAXA)) / TAXA


def sorteio(n, semente):
    return np.random.default_rng(semente).normal(0, 1, n)


def sopro(segundos, notas, larga, semente):
    """Um chiado de vento que sobe e desce: `notas` são as frequências por onde ele passa, `larga` a largura dele em oitavas."""
    n, janela = round(segundos * TAXA), 1024
    ruido, saida = sorteio(n + 2 * janela, semente), np.zeros(n + 2 * janela)
    f, peso = np.maximum(np.fft.rfftfreq(janela, 1 / TAXA), 1), np.hanning(janela)
    for i in range(0, n + janela, janela // 2):
        centro = np.exp(np.interp(i / n, np.linspace(0, 1, len(notas)), np.log(notas)))
        faixa = np.fft.rfft(ruido[i:i + janela] * peso) * np.exp(-(np.log2(f / centro) / larga) ** 2)
        saida[i:i + janela] += np.fft.irfft(faixa, janela)
    return normal(saida[janela // 2:janela // 2 + n])


def normal(x):
    return x / max(1e-9, np.abs(x).max())


def lados(x, de=0.0, ate=0.0):
    """Um som nos dois ouvidos, andando de um lado (-1) para o outro (1)."""
    v = (np.linspace(de, ate, len(x)) + 1) * np.pi / 4
    return np.stack([x * np.cos(v), x * np.sin(v)], 1) * np.sqrt(2)


def sala(x, segundos, quanto, semente=3):
    """O eco de um lugar grande."""
    t = tempo(segundos)
    cauda = np.stack([sorteio(len(t), semente + k) * np.exp(-6.5 * t / segundos) for k in (0, 1)], 1)
    n = len(x) + len(t)
    tamanho = 1 << int(np.ceil(np.log2(n)))
    molhado = np.fft.irfft(np.fft.rfft(x, tamanho, axis=0) * np.fft.rfft(cauda, tamanho, axis=0), tamanho, axis=0)[:n]
    saida = np.zeros((n, 2))
    saida[:len(x)] = x
    return saida + molhado / max(1e-9, np.abs(molhado).max()) * quanto * np.abs(x).max()


def batida(notas, some, estalo, semente):
    """Uma pancada seca: `notas` [(frequência, força)] que somem em `some` segundos, com um estalo no começo."""
    t = tempo(some * 6)
    corpo = sum(forca * np.sin(2 * np.pi * f * t) * np.exp(-t / some * (0.6 + 0.4 * f / notas[0][0])) for f, forca in notas)
    return normal(corpo + estalo * sorteio(len(t), semente) * np.exp(-t / 0.0016)) * np.minimum(1, t / 0.0004)


def tecla(f, dura=0.9):
    """Uma nota de madeira, como a de uma marimba."""
    t = tempo(dura)
    return (np.sin(2 * np.pi * f * t) * np.exp(-t * 5.5) + 0.28 * np.sin(2 * np.pi * f * 3.93 * t) * np.exp(-t * 16) + 0.08 * np.sin(2 * np.pi * f * 9.2 * t) * np.exp(-t * 40)) * np.minimum(1, t / 0.002)


def juntos(*partes):
    """[(quando, som)] num som só."""
    saida = np.zeros((max(round(q * TAXA) + len(x) for q, x in partes), 2))
    for q, x in partes:
        i = round(q * TAXA)
        saida[i:i + len(x)] += x
    return saida


ESCALA = [392.0 * 2 ** (n / 12) for n in (0, 2, 4, 7, 9, 12, 14, 16, 19, 21, 24)]        # cinco notas que combinam em qualquer ordem


@lru_cache(64)
def efeito(nome, valor=1.0):
    """(som em dois canais, segundos que ele começa antes do instante marcado)."""
    x, antes = desenhar(nome, valor)
    fim = min(len(x), TAXA // 100)
    x[len(x) - fim:] *= np.linspace(1, 0, fim)[:, None]        # sem isto o corte no fim dá um estalo
    return x, antes


def desenhar(nome, valor):
    if nome == "quique":                               # a bola na mesa: clara e curta
        return lados(batida([(1180, 1), (2350, 0.5), (3900, 0.25)], 0.012, 0.35, 11)) * 0.8, 0.0
    if nome == "raquete":                              # na borracha: mais grave
        return lados(batida([(760, 1), (1490, 0.45), (260, 0.5)], 0.014, 0.5, 12)) * 0.9, 0.0
    if nome in ("quique_lento", "raquete_lento"):      # no replay tudo é grave e ecoa
        notas = [(430, 1), (870, 0.4)] if nome == "quique_lento" else [(170, 1), (92, 0.9), (340, 0.35)]
        return sala(lados(batida(notas, 0.05 if nome == "quique_lento" else 0.08, 0.12, 13)), 1.1, 0.35) * (0.55 if nome == "quique_lento" else 1.0), 0.0
    if nome == "rede":                                 # a passagem de um ponto para o outro
        x = sopro(0.46, (350, 2600, 900), 0.55, 21)
        return lados(x * np.sin(np.pi * np.linspace(0, 1, len(x)) ** 0.8) ** 1.6, -0.8, 0.8) * 0.5, 0.06
    if nome == "abre":                                 # a bola vem até a câmera, cobre a tela e se abre no primeiro ponto
        x = sopro(1.05, (180, 900, 3400, 700), 0.7, 22)
        t = np.linspace(0, 1, len(x))
        x *= np.where(t < 0.5, (t / 0.5) ** 2.2, np.clip((1 - t) / 0.5, 0, 1) ** 1.6)
        return juntos((0.0, lados(x) * 0.6), (0.5, sala(lados(batida([(74, 1), (148, 0.4)], 0.13, 0.05, 23)), 0.7, 0.2) * 0.8)), 0.0
    if nome == "mergulho":                             # entra a câmera lenta: um grave que desce
        t = tempo(0.9)
        grave = np.sin(2 * np.pi * np.cumsum(58 + 110 * np.exp(-t * 5)) / TAXA) * np.exp(-t * 3.6) * np.minimum(1, t / 0.01)
        return lados(grave) * 0.9, 0.0
    if nome == "ponto":                                # alguém fez o ponto: duas notas subindo
        return sala(juntos((0.0, lados(tecla(587.3), -0.2, -0.2)), (0.11, lados(tecla(880.0), 0.2, 0.2))), 0.8, 0.12) * 0.62, 0.0
    if nome == "gota":                                 # cada quique que cai no mapa do resumo; `valor`: em que parte do jogo
        return lados(tecla(ESCALA[min(len(ESCALA) - 1, int(valor * len(ESCALA)))], 0.5), valor - 0.5, valor - 0.5) * 0.26, 0.0
    if nome == "acorde":                               # fim
        return sala(juntos(*[(i * 0.05, lados(tecla(f, 1.6), p, p)) for i, (f, p) in enumerate(((293.7, -0.4), (440.0, 0.4), (587.3, -0.1), (740.0, 0.2)))]), 1.6, 0.2) * 0.42, 0.0
    raise ValueError(nome)


def altura_dos_efeitos(leitor, pedacos):
    """Quanto o som do jogo é alto, para os efeitos não gritarem num vídeo baixo nem sumirem num ginásio cheio."""
    fortes = []
    for _, de, n in pedacos[:40]:
        x = ler(leitor, de, min(n, 4 * TAXA)).mean(axis=1)
        x = x[:len(x) // 2400 * 2400].reshape(-1, 2400)
        fortes += list(np.sqrt((x * x).mean(axis=1)))
    return float(np.clip(2.4 * np.percentile(fortes, 85), 0.16, 0.5)) if fortes else 0.4


def ler(leitor, de, n):
    """`n` amostras a partir de `de`, em dois canais; o que não existe é silêncio."""
    x = np.zeros((n, 2), np.float32)
    a, b = max(0, de), min(leitor.getnframes(), de + n) if leitor else 0
    if b > a:
        leitor.setpos(a)
        x[a - de:b - de] = np.frombuffer(leitor.readframes(b - a), "<i2").reshape(-1, 2) / 32768
    return x


def misturar(saida, dura, jogo=None, pedacos=(), efeitos=()):
    """Escreve o som inteiro em `saida`. `jogo`: o som original aberto, ou None; `pedacos`: [(segundo no vídeo pronto, primeira
    amostra do original, quantas)]; `efeitos`: [(segundo, nome, valor)]."""
    total = round(dura * TAXA)
    forca = altura_dos_efeitos(jogo, pedacos) if jogo else 0.4
    lista = []
    for quando, nome, valor in efeitos:
        som, antes = efeito(nome, round(valor, 2))
        lista.append((round((quando - antes) * TAXA), som))
    with wave.open(saida, "wb") as s:
        s.setparams((2, 2, TAXA, 0, "NONE", ""))
        for ini in range(0, total, PEDACO * TAXA):
            fim = min(total, ini + PEDACO * TAXA)
            tela = np.zeros((fim - ini, 2))
            for quando, de, n in pedacos:
                p = round(quando * TAXA)
                a, b = max(ini, p), min(fim, p + n)
                if a < b:
                    k = np.arange(a - p, b - p)
                    volume = np.minimum(1, np.minimum((k + 1) / (ENTRA * TAXA), (n - k) / (SAI * TAXA)))
                    tela[a - ini:b - ini] += ler(jogo, de + a - p, b - a) * volume[:, None]
            for p, som in lista:
                a, b = max(ini, p), min(fim, p + len(som))
                if a < b:
                    tela[a - ini:b - ini] += som[a - p:b - p] * forca
            alto = np.abs(tela)
            tela = np.where(alto > 0.8, np.sign(tela) * (0.8 + 0.2 * np.tanh((alto - 0.8) / 0.2)), tela)      # o que passaria do limite se curva em vez de estourar
            s.writeframes(np.int16(np.round(tela * 32767)).tobytes())


def por_no_video(pasta, original, exe):
    """Mistura o som do jogo com os efeitos, como o video.py anotou em resumo.json, e junta ao vídeo pronto."""
    with open(os.path.join(pasta, "resumo.json"), encoding="utf-8") as f:
        r = json.load(f)
    i = {}
    if os.path.isfile(os.path.join(pasta, "clip.json")):
        with open(os.path.join(pasta, "clip.json")) as f:
            i = json.load(f)
    roteiro, tempos = r["som"], i.get("tempos")
    inteiro, pronto = os.path.join(pasta, "som.wav"), os.path.join(pasta, "som_pronto.wav")
    mudo, com = os.path.join(pasta, "vertical.mp4"), os.path.join(pasta, "com_som.mp4")
    if i:                                                  # sem saber de que segundo saiu cada quadro, o som do jogo não casa
        subprocess.run([exe, "-v", "quiet", "-y", "-i", original, "-vn", "-af", "aresample=48000:async=1:first_pts=0", "-ac", "2", "-c:a", "pcm_s16le", inteiro])
    try:
        jogo, pedacos = None, []
        if os.path.isfile(inteiro):
            jogo = wave.open(inteiro)
            for quando, ini, fim in roteiro["jogo"]:
                de = tempos[ini] if tempos else i["inicio"] + ini / r["fps"]
                pedacos.append((quando, round(de * TAXA), round((fim - ini + 1) / r["fps"] * TAXA)))
        try:
            misturar(pronto, roteiro["dura"], jogo, pedacos, roteiro["efeitos"] + ([] if jogo else roteiro["batidas"]))
        finally:
            if jogo:
                jogo.close()
        if subprocess.run([exe, "-v", "error", "-y", "-i", mudo, "-i", pronto, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", "apad", "-shortest", "-c:a", "aac", "-b:a", "160k",
                           "-movflags", "+faststart", com]).returncode == 0:
            os.replace(com, mudo)
    finally:
        for arquivo in (inteiro, pronto):
            if os.path.exists(arquivo):
                os.remove(arquivo)
