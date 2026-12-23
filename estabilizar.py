"""Fica só com a câmera principal e alinha os quadros (câmera de TV que se mexe).
Lê o vídeo em passadas, sem guardar quadros na memória. Gera o clipe e um .json ao lado."""
import json, os, sys, threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np


def quadros(caminho, quais=None):
    """(índice, quadro) em sequência; com `quais`, só os índices pedidos."""
    cap = cv2.VideoCapture(caminho)
    i = 0
    while True:
        ok, q = cap.read()
        if not ok:
            break
        if quais is None or i in quais:
            yield i, q
        i += 1


def em_paralelo(funcao, itens):
    """Como map(), usando todos os núcleos, na ordem e com poucos quadros na memória."""
    nucleos = os.cpu_count() or 4
    with ThreadPoolExecutor(nucleos) as grupo:
        espera = deque()
        for item in itens:
            espera.append(grupo.submit(funcao, item))
            if len(espera) > nucleos * 2:
                yield espera.popleft().result()
        while espera:
            yield espera.popleft().result()


def pequeno(q):
    return cv2.resize(q, (64, 36), interpolation=cv2.INTER_AREA)


def examinar(caminho):
    """Miniatura de cada quadro e quais não são repetição do anterior (gravação de tela)."""
    minis, novos, ant = [], [], None
    for i, q in quadros(caminho):
        h, w = q.shape[:2]
        meio = cv2.cvtColor(q[h // 7:h * 7 // 10, w // 4:w * 3 // 4], cv2.COLOR_BGR2GRAY)
        if ant is None or np.count_nonzero(cv2.absdiff(meio, ant) > 25) > meio.size * 0.003:
            novos.append(i)
            ant = meio
        minis.append(pequeno(q))
    return np.array(minis), novos


def sequencias(validos, minimo, folga=3):
    """Trechos contínuos [ini, fim) com pelo menos `minimo` quadros; falhas curtas não cortam."""
    validos = list(validos)
    ultimo = None
    for i, v in enumerate(validos):
        if v:
            if ultimo is not None and 1 < i - ultimo <= folga + 1:
                validos[ultimo + 1:i] = [True] * (i - ultimo - 1)
            ultimo = i
    achados, ini = [], None
    for i, v in enumerate(validos + [False]):
        if v and ini is None:
            ini = i
        elif not v and ini is not None:
            if i - ini >= minimo:
                achados.append((ini, i))
            ini = None
    return achados


def mais_tipico(minis):
    """Qual miniatura é a mais parecida com a câmera que aparece na maior parte do vídeo."""
    fundo = np.median(minis[::max(1, len(minis) // 60)], axis=0).astype(np.int16)
    return max(range(len(minis)), key=lambda i: (np.abs(minis[i] - fundo).max(axis=2) < 30).mean())


class Cena:
    """Uma imagem de referência, com que as outras são comparadas e alinhadas."""
    def __init__(self, ref):
        self.h, self.w = ref.shape[:2]
        self.mini = pequeno(ref).astype(np.int16)
        reduz = min(1.0, 960 / self.w)
        self.S = np.diag([reduz, reduz, 1.0])
        self.Smini = np.diag([64 / self.w, 36 / self.h, 1.0])
        self.local = threading.local()    # cada núcleo com o seu detector
        # ignora o que é fixo na TELA (placar embaixo à esquerda, logos no canto)
        self.mascara = np.full((round(self.h * reduz), round(self.w * reduz)), 255, np.uint8)
        mh, mw = self.mascara.shape
        self.mascara[int(0.74 * mh):, :int(0.34 * mw)] = 0
        self.mascara[:int(0.14 * mh), int(0.78 * mw):] = 0
        self.k, self.d = self.pontos(ref)

    def pontos(self, q):
        g = cv2.cvtColor(cv2.resize(q, self.mascara.shape[::-1], interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        if not hasattr(self.local, "orb"):
            self.local.orb, self.local.casar = cv2.ORB_create(2500), cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        return self.local.orb.detectAndCompute(g, self.mascara)

    def alinhar(self, q):
        """Matriz que leva o quadro até a referência, ou None se for outra cena."""
        k, d = self.pontos(q)
        par = self.local.casar.match(d, self.d) if d is not None and self.d is not None else []
        if len(par) < 40:
            return None
        a = np.float32([k[x.queryIdx].pt for x in par])
        b = np.float32([self.k[x.trainIdx].pt for x in par])
        H, dentro = cv2.findHomography(a, b, cv2.RANSAC, 2)
        if H is None or dentro.sum() < 40:
            return None
        H = np.linalg.inv(self.S) @ H @ self.S
        mini = cv2.warpPerspective(pequeno(q), self.Smini @ H @ np.linalg.inv(self.Smini), (64, 36),
                                   borderMode=cv2.BORDER_REPLICATE)
        return H if (np.abs(mini - self.mini).max(axis=2) < 30).mean() >= 0.75 else None

    def levar(self, q, H):
        """O quadro visto da mesma posição que a referência."""
        cantos = np.float32([[[0, 0], [self.w, 0], [self.w, self.h], [0, self.h]]])
        if np.abs(cv2.perspectiveTransform(cantos, H) - cantos).max() > 0.7:
            return cv2.warpPerspective(q, H, (self.w, self.h), borderMode=cv2.BORDER_REPLICATE)
        return q


def main(entrada, saida):
    cap = cv2.VideoCapture(entrada)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    minis, novos = examinar(entrada)
    if not len(minis):
        sys.exit(f"Não consegui ler {entrada}")
    repetidos = len(novos) <= 0.85 * len(minis)     # só então os quadros repetidos saem
    usados = novos if repetidos else list(range(len(minis)))
    fps_real = fps * len(usados) / len(minis)

    ref_i = usados[mais_tipico(minis[usados])]
    _, ref = next(quadros(entrada, {ref_i}))
    h, w = ref.shape[:2]
    cena = Cena(ref)

    matrizes = {}
    for n, (i, m) in enumerate(em_paralelo(lambda x: (x[0], cena.alinhar(x[1])), quadros(entrada, set(usados)))):
        matrizes[i] = m
        if n % 30 == 0:
            print(f"progresso {n}/{2 * len(usados)}", flush=True)       # a outra metade é a gravação
    trechos = sequencias([matrizes[i] is not None for i in usados], max(10, int(fps_real)))
    if not trechos:
        sys.exit("Não achei um trecho contínuo com a mesma câmera")

    escolhidos, cortes, H = [], [], np.eye(3)
    for ini, fim in trechos:
        cortes.append(len(escolhidos))
        escolhidos += usados[ini:fim]
    out = cv2.VideoWriter(saida, cv2.VideoWriter_fourcc(*"mp4v"), fps_real, (w, h))
    for n, (i, q) in enumerate(quadros(entrada, set(escolhidos))):
        if n % 30 == 0:
            print(f"progresso {len(usados) + n}/{2 * len(usados)}", flush=True)
        H = matrizes[i] if matrizes[i] is not None else H
        out.write(cena.levar(q, H))
    out.release()
    inteiro = not repetidos and len(trechos) == 1
    with open(os.path.splitext(saida)[0] + ".json", "w") as f:
        json.dump({"continuo": inteiro, "inicio": usados[trechos[0][0]] / fps,
                   "duracao": len(escolhidos) / fps_real, "cortes": cortes,
                   "tempos": [round(i / fps, 3) for i in escolhidos]}, f)     # instante original de cada quadro
    if len(escolhidos) < len(usados):
        print(f"Ficaram {len(escolhidos)} de {len(usados)} quadros, em {len(trechos)} trecho(s) "
              "da câmera principal.")
    print(f"{len(escolhidos)} quadros alinhados em {saida} ({fps_real:.0f} fps reais)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "clip.mp4")
