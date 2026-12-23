"""Fica só com a câmera principal e alinha os quadros (câmera de TV que se mexe).
Lê o vídeo em passadas, sem guardar quadros na memória. Gera o clipe e um .json ao lado.
Com o celular apoiado, o caso mais comum, uma passada basta para medir tudo; se ele nem tremeu, nada é gravado de novo."""
import json, os, shutil, sys, threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
import ao_vivo


def quadros(caminho, quais=None):
    """(índice, quadro) em sequência; com `quais`, só os índices pedidos."""
    cap = cv2.VideoCapture(caminho)
    i, ate = 0, max(quais, default=-1) if quais is not None else None
    while (ate is None or i <= ate) and cap.grab():
        if quais is None or i in quais:            # abrir a imagem custa mais do que pular
            ok, q = cap.retrieve()
            if not ok:
                break
            yield i, q
        i += 1


def adiantar(itens, quantos=8):
    """Os mesmos itens, na mesma ordem, buscados com antecedência: enquanto um quadro é gravado, os próximos já vão sendo abertos."""
    itens, fim = iter(itens), object()
    with ThreadPoolExecutor(1) as um:                  # um só: quem lê o vídeo não pode ser chamado por dois ao mesmo tempo
        espera = deque(um.submit(next, itens, fim) for _ in range(quantos))
        while (item := espera.popleft().result()) is not fim:
            espera.append(um.submit(next, itens, fim))
            yield item


def em_paralelo(funcao, itens):
    """Como map(), usando todos os núcleos, na ordem e com poucos quadros na memória."""
    nucleos = os.cpu_count() or 4
    with ThreadPoolExecutor(nucleos) as grupo:
        espera = deque()
        for item in adiantar(itens):
            espera.append(grupo.submit(funcao, item))
            if len(espera) > nucleos * 2:
                yield espera.popleft().result()
        while espera:
            yield espera.popleft().result()


def pequeno(q):
    return cv2.resize(q, (64, 36), interpolation=cv2.INTER_AREA)


FIRME = np.eye(3)                                      # a matriz de quem não precisa se mexer


class Tripe:
    """Mede o tremor de um celular apoiado seguindo cantos bem visíveis e espalhados, em vez de procurar tudo de novo a cada quadro.
    Nos vídeos medidos erra 0,15 pixel, contra 0,3 a 0,4 de casar a imagem inteira, e é 20 vezes mais rápido. Só serve para tremor pequeno."""
    FOLGA = 0.45 / 1920                            # em larguras da imagem, nos cantos. Medido: até aí, deixar quieto erra o mesmo que alinhar
    LIMITE = 6 / 1920                              # daí para cima a câmera andou, e quem resolve é a Cena

    def __init__(self, ref):
        self.h, self.w = ref.shape[:2]
        self.k = min(1.0, 960 / self.w)
        self.ref = self.cinza(ref)
        a, l = self.ref.shape
        self.cantos, self.p = np.float32([[0, 0], [l, 0], [l, a], [0, a]]), []
        for y in range(6):                         # um pouco de cada parte da imagem: se um jogador tapa uma, as outras respondem
            for x in range(8):
                area = np.zeros((a, l), np.uint8)
                area[y * a // 6:(y + 1) * a // 6, x * l // 8:(x + 1) * l // 8] = 255
                achados = cv2.goodFeaturesToTrack(self.ref, 4, 0.02, 8, mask=area)
                self.p += [] if achados is None else list(achados)
        self.p = np.float32(self.p).reshape(-1, 1, 2)

    def cinza(self, q):
        return cv2.cvtColor(cv2.resize(q, (round(self.w * self.k), round(self.h * self.k)), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)

    def medir(self, q):
        """Matriz que leva o quadro até a referência: FIRME se não tremeu, None se mexeu demais ou se não deu para ter certeza."""
        if len(self.p) < 40:
            return None
        agora, vistos, _ = cv2.calcOpticalFlowPyrLK(self.ref, self.cinza(q), self.p, None, winSize=(15, 15), maxLevel=1)
        bons = vistos.ravel() == 1
        bons[bons] = np.linalg.norm((agora - self.p)[bons, 0], axis=1) < 4          # o que andou muito é gente passando
        if bons.sum() < 0.5 * len(self.p):
            return None
        M, dentro = cv2.estimateAffinePartial2D(self.p[bons], agora[bons], method=cv2.RANSAC, ransacReprojThreshold=0.5)
        if M is None or dentro.sum() < 0.45 * len(self.p):
            return None
        tremor = float(np.linalg.norm(self.cantos @ M[:, :2].T + M[:, 2] - self.cantos, axis=1).max()) / self.k / self.w
        if tremor > self.LIMITE:
            return None
        E = np.diag([self.k, self.k, 1.0])
        return FIRME if tremor < self.FOLGA else np.linalg.inv(E) @ np.linalg.inv(np.vstack([M, [0, 0, 1]])) @ E


def examinar(caminho):
    """Miniatura de cada quadro, quais não são repetição do anterior (gravação de tela), a matriz do tremor de cada um
    (None: não deu para medir assim) e o quadro com que foram comparados: o do meio, porque no começo o celular ainda balança."""
    minis, novos, matrizes, ant = [], [], [], None
    cap = cv2.VideoCapture(caminho)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.set(cv2.CAP_PROP_POS_FRAMES, total // 2)
    ok, ref = cap.read()
    tripe = Tripe(ref) if ok else None

    def olhar(par):
        i, q = par
        h, w = q.shape[:2]
        return cv2.cvtColor(q[h // 7:h * 7 // 10, w // 4:w * 3 // 4], cv2.COLOR_BGR2GRAY), pequeno(q), tripe.medir(q) if tripe else None

    def todos():
        for i, q in quadros(caminho):
            ao_vivo.mostrar(q)
            yield i, q

    for i, (meio, mini, M) in enumerate(em_paralelo(olhar, todos())):
        if ant is None or cv2.countNonZero(cv2.compare(cv2.absdiff(meio, ant), 25, cv2.CMP_GT)) > meio.size * 0.003:
            novos.append(i)
            ant = meio
        minis.append(mini)
        matrizes.append(M)
        avanco(50, 75, i, total)
    return np.array(minis), novos, matrizes, total // 2


def avanco(de, ate, i, total):
    """Quanto falta de "Preparando o vídeo". A primeira metade é do rastrear.py, que converte o arquivo."""
    if i % 30 == 0:
        print(f"progresso {round(10 * (de + (ate - de) * min(1, i / max(1, total))))}/1000", flush=True)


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


def mesma_cena(mini, ref):
    return (np.abs(mini.astype(np.int16) - ref).max(axis=2) < 30).mean() >= 0.75


class Cena:
    """Uma imagem de referência, com que as outras são comparadas e alinhadas."""
    def __init__(self, ref):
        self.h, self.w = ref.shape[:2]
        self.mini, self.tripe = pequeno(ref).astype(np.int16), Tripe(ref)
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
        pouco = self.tripe.medir(q)
        if pouco is not None and mesma_cena(pequeno(q), self.mini):
            return pouco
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
        if not mesma_cena(mini, self.mini):
            return None
        cantos = np.float32([[[0, 0], [self.w, 0], [self.w, self.h], [0, self.h]]])
        return H if np.abs(cv2.perspectiveTransform(cantos, H) - cantos).max() > 0.7 else FIRME


def levar(q, H):
    """O quadro visto da mesma posição que a referência."""
    return q if H is FIRME else cv2.warpPerspective(q, H, q.shape[1::-1], flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def ligar(de, para):
    """O mesmo arquivo com outro nome, sem ocupar o disco duas vezes. Onde não dá, copia."""
    if os.path.exists(para):
        os.remove(para)
    try:
        os.link(de, para)
    except OSError:
        shutil.copy(de, para)


def main(entrada, saida):
    cv2.setNumThreads(1)                               # quem divide o trabalho entre os núcleos é o em_paralelo
    cap = cv2.VideoCapture(entrada)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    minis, novos, tremor, meio = examinar(entrada)
    if not len(minis):
        sys.exit(f"Não consegui ler {entrada}")
    repetidos = len(novos) <= 0.85 * len(minis)     # só então os quadros repetidos saem
    usados = novos if repetidos else list(range(len(minis)))
    fps_real = fps * len(usados) / len(minis)

    ref_i = usados[mais_tipico(minis[usados])]
    ref_i = meio if meio < len(minis) and mesma_cena(minis[meio], minis[ref_i]) else ref_i
    ref_mini = minis[ref_i].astype(np.int16)
    matrizes = {i: tremor[i] for i in usados if ref_i == meio and tremor[i] is not None and mesma_cena(minis[i], ref_mini)}
    faltam = set(usados) - set(matrizes)               # outra cena, ou a câmera andou: compara a imagem inteira
    if faltam:
        cena = Cena(next(quadros(entrada, {ref_i}))[1])
        for n, (i, m) in enumerate(em_paralelo(lambda x: (x[0], cena.alinhar(x[1])), quadros(entrada, faltam))):
            matrizes[i] = m
            avanco(75, 90, n, len(faltam))
    trechos = sequencias([matrizes[i] is not None for i in usados], max(10, int(fps_real)))
    if not trechos:
        sys.exit("Não achei um trecho contínuo com a mesma câmera")

    escolhidos, cortes = [], []
    for ini, fim in trechos:
        cortes.append(len(escolhidos))
        escolhidos += usados[ini:fim]
    if len(escolhidos) == len(minis) and all(matrizes[i] is None or matrizes[i] is FIRME for i in escolhidos):
        ligar(entrada, saida)                          # nada a corrigir: o clipe é o próprio vídeo, sem perder qualidade numa gravação a mais
    else:
        def com_matriz():
            H = FIRME
            for i, q in quadros(entrada, set(escolhidos)):
                H = matrizes[i] if matrizes[i] is not None else H
                yield q, H

        out = cv2.VideoWriter(saida, cv2.VideoWriter_fourcc(*"mp4v"), fps_real, (int(cap.get(3)), int(cap.get(4))))
        for n, q in enumerate(em_paralelo(lambda x: levar(*x), com_matriz())):
            avanco(90 if faltam else 75, 100, n, len(escolhidos))
            ao_vivo.mostrar(q)
            out.write(q)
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
