"""Fica só com a câmera principal e alinha os quadros (câmera de TV que se mexe).
Lê o vídeo em passadas, sem guardar quadros na memória. Gera o clipe e um .json ao lado.
Com o celular apoiado, o caso mais comum, uma passada basta para medir tudo; se ele nem tremeu, nada é gravado de novo."""
import json, os, re, shutil, subprocess, sys, threading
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
        self.ref_sem_luz = self.sem_luz(self.ref)

    def cinza(self, q):
        return cv2.cvtColor(cv2.resize(q, (round(self.w * self.k), round(self.h * self.k)), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)

    @staticmethod
    def sem_luz(cinza):
        """Cada ponto comparado com a vizinhança: o desenho fica, a luz e a cor do momento saem."""
        f = cinza.astype(np.float32)
        media = cv2.blur(f, (31, 31))
        varia = np.sqrt(np.maximum(cv2.blur(f * f, (31, 31)) - media * media, 9))
        return np.uint8(np.clip(128 + 42 * (f - media) / varia, 0, 255))

    def procurar(self, cinza, ref=None):
        """Onde está agora cada canto da referência, e quais deles valem."""
        agora, vistos, _ = cv2.calcOpticalFlowPyrLK(self.ref if ref is None else ref, cinza, self.p, None, winSize=(15, 15), maxLevel=1)
        bons = vistos.ravel() == 1
        bons[bons] = np.linalg.norm((agora - self.p)[bons, 0], axis=1) < 4          # o que andou muito é gente passando
        return agora, bons

    def afinar(self, q, H):
        """Melhora uma matriz aproximada: leva o quadro por ela, numa cópia pequena, e mede nos cantos o que ainda falta. None se não der."""
        if len(self.p) < 40:
            return None
        E = np.diag([self.k, self.k, 1.0])
        G = E @ H @ np.linalg.inv(E)
        agora, bons = self.procurar(cv2.warpPerspective(self.cinza(q), G, self.ref.shape[::-1], borderMode=cv2.BORDER_REPLICATE))
        if bons.sum() < 40:
            return None
        F, dentro = cv2.findHomography(agora[bons], self.p[bons], cv2.RANSAC, 0.8)
        if F is None or dentro.sum() < max(40, 0.4 * len(self.p)):
            return None
        M = np.linalg.inv(E) @ F @ G @ E
        return M / M[2, 2]

    def medir(self, q, outra_luz=False):
        """Matriz que leva o quadro até a referência: FIRME se não tremeu, None se mexeu demais ou se não deu para ter certeza.
        `outra_luz`: ignora a luz e a cor, que o celular muda sozinho. Custa o dobro."""
        if len(self.p) < 40:
            return None
        cinza = self.cinza(q)
        agora, bons = self.procurar(self.sem_luz(cinza), self.ref_sem_luz) if outra_luz else self.procurar(cinza)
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


def escolher_referencia(caminho, total):
    """O quadro com que os outros são comparados: (índice, imagem). É o do meio, porque no começo o celular ainda balança; se ele cair num
    close ou na torcida, é outro momento, da câmera que aparece mais."""
    cap, vistos = cv2.VideoCapture(caminho), []
    for i in [total // 2, *(total * k // 20 for k in (4, 6, 7, 9, 11, 13, 14, 16))]:
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, q = cap.read()
        if ok:
            vistos.append((i, q, pequeno(q)))
    if not vistos:
        return None
    melhor = vistos[mais_tipico(np.array([m for *_, m in vistos]))]
    return (vistos[0] if parecido(vistos[0][2], melhor[2].astype(np.int16)) >= 0.5 else melhor)[:2]


def examinar(caminho, de=50):
    """Miniatura de cada quadro, quais não são repetição do anterior (gravação de tela), a matriz que leva cada um até a referência
    (None: é outra câmera ou não deu para medir)."""
    minis, novos, matrizes, ant = [], [], [], None
    total = int(cv2.VideoCapture(caminho).get(cv2.CAP_PROP_FRAME_COUNT))
    ref = escolher_referencia(caminho, total)
    cena = Cena(ref[1]) if ref else None

    def olhar(par):
        i, q = par
        h, w = q.shape[:2]
        return cv2.cvtColor(q[h // 7:h * 7 // 10, w // 4:w * 3 // 4], cv2.COLOR_BGR2GRAY), pequeno(q), cena.alinhar(q) if cena else None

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
        avanco(de, 75, i, total)
    return np.array(minis), novos, matrizes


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


class Trechos:
    """O mesmo que sequencias(), sem esperar o vídeo acabar. A cada quadro devolve os que já se sabe que ficam: [(item, veio de uma falha curta)]."""

    def __init__(self, minimo, folga=3):
        self.minimo, self.folga, self.espera, self.buraco, self.dentro, self.comecou = minimo, folga, [], [], False, False

    def por(self, item, vale):
        self.comecou = False
        if not vale:                                   # falha curta não corta: espera para ver se a câmera volta
            if self.espera or self.dentro:
                self.buraco.append((item, True))
                if len(self.buraco) > self.folga:
                    self.espera, self.buraco, self.dentro = [], [], False
            return []
        self.espera += [*self.buraco, (item, False)]
        self.buraco = []
        if not self.dentro and len(self.espera) >= self.minimo:
            self.dentro = self.comecou = True          # um trecho novo, comprido o bastante
        if not self.dentro:
            return []
        prontos, self.espera = self.espera, []
        return prontos


def mais_tipico(minis):
    """Qual miniatura é a mais parecida com a câmera que aparece na maior parte do vídeo."""
    fundo = np.median(minis[::max(1, len(minis) // 60)], axis=0).astype(np.int16)
    return max(range(len(minis)), key=lambda i: (np.abs(minis[i] - fundo).max(axis=2) < 30).mean())


def parecido(mini, ref):
    return (np.abs(mini.astype(np.int16) - ref).max(axis=2) < 30).mean()


def mesma_cena(mini, ref):
    return parecido(mini, ref) >= 0.75


class Cena:
    """Uma imagem de referência, com que as outras são comparadas e alinhadas."""
    OUTRA = 0.25          # menos parecido do que isto, sem alinhar, é outra câmera: close, torcida. Na TV medida, os da mesma ficam acima de 0,4
    POUCOS = 700          # comparar pontos custa o quadrado da quantidade: com estes já dá para chegar perto, e o resto é com o Tripe

    def __init__(self, ref):
        self.h, self.w = ref.shape[:2]
        self.mini, self.tripe, self.ultima = pequeno(ref).astype(np.int16), Tripe(ref), None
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
        melhores = np.argsort([-p.response for p in self.k])[:self.POUCOS]
        self.k_poucos, self.d_poucos = [self.k[i] for i in melhores], None if self.d is None else self.d[melhores]

    def pontos(self, q):
        g = cv2.cvtColor(cv2.resize(q, self.mascara.shape[::-1], interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
        if not hasattr(self.local, "orb"):
            self.local.orb, self.local.casar = cv2.ORB_create(2500), cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        return self.local.orb.detectAndCompute(g, self.mascara)

    def alinhar(self, q):
        """Matriz que leva o quadro até a referência, ou None se for outra cena."""
        mini = pequeno(q)
        if parecido(mini, self.mini) < self.OUTRA:         # pode ser só a cor, que o celular muda sozinho
            return self.tripe.medir(q, True)
        pouco = self.tripe.medir(q)
        if pouco is not None:                          # os cantos estão todos no lugar: é a mesma câmera, mesmo que o celular tenha mudado a cor ou a luz
            return pouco
        # numa mesma tomada a câmera anda pouco de um quadro ao outro: a matriz de um vizinho já chega perto, e o que falta é medido na referência
        perto = self.ultima
        H = None if perto is None else self.tripe.afinar(q, perto)
        if H is not None and self.serve(mini, H):
            return self.pronta(H)
        pouco = self.tripe.medir(q, True)
        if pouco is not None:
            return pouco
        k, d = self.pontos(q)
        if d is None or self.d is None:
            return None
        melhores = np.argsort([-p.response for p in k])[:self.POUCOS]
        H = self.casar([k[i] for i in melhores], d[melhores], self.k_poucos, self.d_poucos, 25)
        H = H if H is None else self.tripe.afinar(q, H)
        if H is None or not self.serve(mini, H):           # com poucos não deu: compara todos
            H = self.casar(k, d, self.k, self.d, 40)
            if H is None or not self.serve(mini, H):
                return None
        return self.pronta(H)

    def pronta(self, H):
        self.ultima, cantos = H, np.float32([[[0, 0], [self.w, 0], [self.w, self.h], [0, self.h]]])
        return H if np.abs(cv2.perspectiveTransform(cantos, H) - cantos).max() > 0.7 else FIRME

    def casar(self, k, d, kr, dr, minimo):
        """A matriz que leva estes pontos aos da referência, se pelo menos `minimo` deles concordarem."""
        par = self.local.casar.match(d, dr)
        if len(par) < minimo:
            return None
        a, b = np.float32([k[x.queryIdx].pt for x in par]), np.float32([kr[x.trainIdx].pt for x in par])
        H, dentro = cv2.findHomography(a, b, cv2.RANSAC, 2)
        return None if H is None or dentro.sum() < minimo else np.linalg.inv(self.S) @ H @ self.S

    def serve(self, mini, H):
        """Levado por esta matriz, o quadro fica igual à referência?"""
        return mesma_cena(cv2.warpPerspective(mini, self.Smini @ H @ np.linalg.inv(self.Smini), (64, 36), borderMode=cv2.BORDER_REPLICATE), self.mini)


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


class Gravador:
    """O clipe alinhado, em H.264. Recebe os quadros já em YUV; a conta é dividida entre os núcleos, e o arquivo abre rápido em qualquer ponto."""

    def __init__(self, saida, fps, w, h):
        from rastrear import ffmpeg
        exe = ffmpeg()
        # a etiqueta diz qual conta de cor o levar_yuv() usou (a do OpenCV, BT.601), e assim todo programa desfaz a mesma. Vai na entrada e na
        # saída: só na saída, o ffmpeg refaz a cor e a imagem escurece
        cor = ["-colorspace", "smpte170m", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]
        self.p = exe and subprocess.Popen([exe, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{w}x{h}", "-r", f"{fps:.6f}", *cor, "-i", "-",
                                           "-c:v", "libx264", "-preset", "superfast", "-crf", "16", "-bf", "0", "-g", str(max(10, round(fps))), "-pix_fmt", "yuv420p", *cor, saida], stdin=subprocess.PIPE)
        self.cv = None if exe else cv2.VideoWriter(saida, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))

    def write(self, yuv):
        if self.p:
            self.p.stdin.write(yuv)
        else:
            self.cv.write(cv2.cvtColor(yuv, cv2.COLOR_YUV2BGR_I420))

    def abandonar(self):
        if self.p:
            self.p.kill()
            self.p.wait()

    def release(self):
        if self.cv:
            return self.cv.release()
        self.p.stdin.close()
        if self.p.wait():
            sys.exit("O ffmpeg não conseguiu gravar o clipe.")


def levar_yuv(q, H):
    """Como levar(), mas entrega o quadro como o vídeo o guarda: o brilho inteiro e as duas cores com metade do tamanho. É metade da conta."""
    return levar_planos(cv2.cvtColor(q, cv2.COLOR_BGR2YUV_I420), H)


def levar_planos(yuv, H):
    h, w = yuv.shape[0] * 2 // 3, yuv.shape[1]
    if H is FIRME:
        return yuv
    D, novo = np.diag([0.5, 0.5, 1.0]), np.empty_like(yuv)
    por = lambda plano, M, como: cv2.warpPerspective(plano, M, plano.shape[::-1], flags=como, borderMode=cv2.BORDER_REPLICATE)
    novo[:h] = por(yuv[:h], H, cv2.INTER_CUBIC)
    cores = yuv[h:].reshape(2, h // 2, w // 2)
    novo[h:] = np.stack([por(c, D @ H @ np.linalg.inv(D), cv2.INTER_LINEAR) for c in cores]).reshape(h // 2, w)
    return novo


class SemPressa(Exception):
    """Fazer tudo de uma vez não serviu para este vídeo: vale o caminho de sempre, em passadas."""


def repetida(meio, ant):
    """O miolo da imagem é o mesmo do quadro anterior? É assim que se vê quadro repetido, comum em gravação de tela e em vídeo reenviado.
    A mesma régua do examinar(): 25 em 255 são 21 no brilho do vídeo, que vai de 16 a 235."""
    return ant is not None and cv2.countNonZero(cv2.compare(cv2.absdiff(meio, ant), 21, cv2.CMP_GT)) <= meio.size * 0.003


SUAVE = "bicubic+accurate_rnd"


def ler_av1(video, filtro, cor):
    """Os quadros que o ffmpeg de linha de comando entregaria para um vídeo em AV1, bit a bit, em metade do tempo: ele vem com um decodificador
    lento, e a biblioteca av traz o dav1d. A conta de cor, que ficava num núcleo só, é dividida. Devolve um gerador de quadros, ou None quando
    não é o caso: outro formato, vídeo girado, de 10 bits ou que ainda precisa ser diminuído, ou computador sem a biblioteca. Aí vale o ffmpeg."""
    try:
        import av
        with av.open(video) as c:
            v = c.streams.video[0]
            primeiro = next(c.decode(v))
            if v.codec_context.codec.name != "libdav1d" or primeiro.format.name != "yuv420p" or primeiro.rotation or primeiro.pts\
                    or max(primeiro.width, primeiro.height) > 1920 or (primeiro.width | primeiro.height) % 2:
                return None
    except (ImportError, OSError, ValueError, IndexError, StopIteration):      # arquivo ruim: o ffmpeg diz melhor o que houve
        return None

    def corrente(v, *filtros):
        g = av.filter.Graph()
        partes = [g.add_buffer(template=v), *(g.add(nome, valor) for nome, valor in filtros), g.add("buffersink")]
        for a, b in zip(partes, partes[1:]):
            a.link_to(b)
        g.configure()
        return g

    def quadros_certos(c, v):
        """No ritmo de `filtro`, na ordem."""
        ritmo = re.search(r"fps=(.+)$", filtro)[1]
        g = corrente(v, ("fps", ritmo.replace("source_fps", str(v.guessed_rate))))
        for q in c.decode(v):
            g.push(q)
            yield from saiu(g)
        g.push(None)
        yield from saiu(g)

    def saiu(g):
        while True:
            try:
                yield g.pull()
            except (BlockingIOError, EOFError):
                return

    def gerar():
        cada = threading.local()

        def converter(q):
            if not hasattr(cada, "g"):
                cada.g = corrente(v, ("scale", cor), ("format", "yuv420p"))
            cada.g.push(q)
            return em_um_so(cada.g.pull())

        with av.open(video) as c, ThreadPoolExecutor(4) as varios:
            v = c.streams.video[0]
            v.codec_context.thread_type = "AUTO"
            espera = deque()
            for q in quadros_certos(c, v):
                espera.append(varios.submit(converter, q))
                if len(espera) > 8:
                    yield espera.popleft().result()
            while espera:
                yield espera.popleft().result()
    return gerar()


def em_um_so(q):
    """Os três planos da biblioteca av num quadro só, como o ffmpeg escreve."""
    w, h = q.width, q.height
    saida = np.empty((h * 3 // 2, w), np.uint8)
    cores = saida[h:].reshape(2, h // 2, w // 2)
    for destino, plano in zip((saida[:h], *cores), q.planes):
        destino[:] = np.frombuffer(plano, np.uint8).reshape(-1, plano.line_size)[:destino.shape[0], :destino.shape[1]]
    return saida


def de_uma_vez(video, saida, filtro, bola=False, se_mexer=False):
    """Converte, alinha e grava numa passada só, direto do arquivo original, para o vídeo que teria de ser gravado de novo de qualquer jeito.
    Os quadros repetidos são pulados antes da conta pesada. `bola`: já deixa pronto o vídeo pequeno que o navegador usa.
    `se_mexer`: o arquivo já serve como está, então só vale a pena se a câmera treme ou há quadros repetidos.
    As escolhas são as mesmas do main(); no fim elas são refeitas com o vídeo inteiro e, se alguma não bater, SemPressa."""
    from rastrear import ffmpeg
    import navegador
    exe, cap = ffmpeg(), cv2.VideoCapture(video)
    if not exe:
        raise SemPressa("sem ffmpeg")
    ler = lambda *mais: subprocess.Popen([exe, "-v", "error", *mais, "-i", video, "-map", "0:v:0", "-an", "-sws_flags", SUAVE, "-vf", filtro, "-pix_fmt", "yuv420p", "-f", "rawvideo", "-"],
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
    tamanho_e_ritmo, cor = filtro, "out_color_matrix=bt601:out_range=tv"
    filtro += ",scale=" + cor                          # a conta de cor do OpenCV, que é a etiqueta que o Gravador põe
    # tamanho e quadros por segundo de depois do filtro, que gira, diminui e iguala o ritmo
    info = subprocess.run([exe, "-hide_banner", "-i", video, "-map", "0:v:0", "-vf", filtro, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-y", os.devnull],
                          capture_output=True, encoding="utf-8", errors="replace").stderr.rpartition("Output #0")[2]
    achado = re.search(r"Video: rawvideo.*?, (\d+)x(\d+).*?, ([\d.]+) fps", info)
    dura = cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 30)
    if not achado or dura <= 0:
        raise SemPressa("não deu para saber o tamanho")
    w, h, fps = int(achado[1]), int(achado[2]), float(achado[3])
    tam, total = w * h * 3 // 2, max(1, round(dura * fps))

    def crus(p, quantos=None):
        try:
            n = 0
            while quantos is None or n < quantos:
                q = np.empty(tam, np.uint8)
                vista, tem = memoryview(q), 0
                while tem < tam and (lido := p.stdout.readinto(vista[tem:])):
                    tem += lido
                if tem < tam:
                    break
                yield q.reshape(h * 3 // 2, w)
                n += 1
        finally:
            p.kill()
            p.stdout.close()
            p.wait()

    colorido = lambda yuv: cv2.cvtColor(yuv, cv2.COLOR_YUV2BGR_I420)
    miolo = lambda yuv: yuv[h // 7:h * 7 // 10, w // 4:w * 3 // 4]
    # amostra: a referência (a mesma escolha de escolher_referencia) e se há quadros repetidos
    amostras, novos, vistos = [], 0, 0
    with ThreadPoolExecutor(3) as varios:                  # cada uma abre o vídeo num lugar: esperar uma pela outra é perder tempo
        olhadas = list(varios.map(lambda k: list(crus(ler("-ss", f"{dura * k / 20:.3f}"), 12)), (10, 4, 6, 7, 9, 11, 13, 14, 16)))
    for olhada in olhadas:
        ant = None
        for n, q in enumerate(olhada):
            if n == 0:
                amostras.append(colorido(q))
            elif not repetida(miolo(q), ant):
                novos += 1
            vistos += n > 0
            ant = miolo(q).copy()
    del olhadas
    if len(amostras) < 3:
        raise SemPressa("vídeo curto")
    minis = np.array([pequeno(q) for q in amostras])
    melhor = mais_tipico(minis)
    cena = Cena(amostras[0 if parecido(minis[0], minis[melhor].astype(np.int16)) >= 0.5 else melhor])
    repetidos = novos <= 0.85 * vistos
    if se_mexer and not repetidos and all(cena.alinhar(q) is FIRME for q in amostras):
        raise SemPressa("já está firme")
    minimo = max(10, int(fps * (novos / vistos if repetidos else 1)))

    def olhar(par):
        i, yuv, novo = par
        if repetidos and not novo:
            return i, novo, None, None, None, None
        q = colorido(yuv)
        H = cena.alinhar(q)
        pronto = None if H is None else levar_planos(yuv, H)
        return i, novo, pequeno(q), H, yuv if H is None else pronto, pronto is not None and bola and pequena(pronto)

    def pequena(yuv):
        return cv2.resize(colorido(yuv), (navegador.L, navegador.A))

    def todos():
        ant = None
        for i, yuv in enumerate(ler_av1(video, tamanho_e_ritmo, "flags=" + SUAVE + ":" + cor) or crus(ler())):
            novo = not repetida(miolo(yuv), ant)
            if novo:
                ant = miolo(yuv).copy()
            if i % 30 == 0:
                ao_vivo.mostrar(colorido(yuv))
            yield i, yuv, novo

    bruto = saida + ".h264"
    out, video_da_bola = Gravador(bruto, fps, w, h), navegador.VideoDaBola(total) if bola else None
    usados, minis, matrizes, novos, cortes, escolhidos, n_lidos = [], [], [], [], [], [], 0
    trechos, H_ant = Trechos(minimo), FIRME

    try:
        for i, novo, mini, H, yuv, mini_da_bola in em_paralelo(olhar, todos()):
            n_lidos = i + 1
            avanco(0, 100, i, total)
            if novo:
                novos.append(i)
            if mini is None:
                continue
            usados.append(i)
            minis.append(mini)
            matrizes.append(H)
            H_ant = H_ant if H is None else H
            prontos = trechos.por((i, yuv, mini_da_bola, H_ant), H is not None)
            if trechos.comecou:
                cortes.append(len(escolhidos))
            for (j, imagem, da_bola, M), falhou in prontos:
                if falhou:                             # vai com o alinhamento do último que deu certo
                    imagem = levar_planos(imagem, M)
                    da_bola = bola and pequena(imagem)
                escolhidos.append(j)
                out.write(imagem)
                if video_da_bola:
                    video_da_bola.write(da_bola)
    except BaseException:
        out.abandonar()
        if video_da_bola:
            video_da_bola.abandonar()
        raise
    out.release()

    def problema():
        """As mesmas contas do main(), com o vídeo inteiro. None se tudo bate."""
        if n_lidos < 0.95 * total or not escolhidos:
            return f"li {n_lidos} de {total} quadros"
        if (len(novos) <= 0.85 * n_lidos) != repetidos:
            return f"{len(novos)} de {n_lidos} quadros não são repetidos"
        if matrizes[mais_tipico(np.array(minis))] is None:
            return "a referência era de uma câmera que aparece menos"
        real = max(10, int(fps * len(usados) / n_lidos))
        # o trecho mínimo é de 1 segundo, com o ritmo estimado pela amostra: uns quadros a mais ou a menos não fazem diferença
        return None if abs(minimo - real) <= 0.25 * real else f"o trecho mínimo passou de {minimo} para {real} quadros"
    if motivo := problema():
        if video_da_bola:
            video_da_bola.abandonar()
        os.remove(bruto)
        raise SemPressa(motivo)
    fps_real = fps * len(usados) / n_lidos
    # só agora se sabe o ritmo certo: põe na embalagem, sem gravar a imagem de novo
    feito = subprocess.run([exe, "-v", "error", "-y", "-r", f"{fps_real:.6f}", "-i", bruto, "-c", "copy", saida]).returncode
    os.remove(bruto)
    if feito:
        raise SemPressa("não deu para embalar o clipe")
    if video_da_bola:
        video_da_bola.release(w, h, fps_real)
    with open(os.path.splitext(saida)[0] + ".json", "w") as f:
        json.dump({"continuo": not repetidos and len(cortes) == 1, "inicio": escolhidos[0] / fps, "duracao": len(escolhidos) / fps_real, "cortes": cortes,
                   "tempos": [round(i / fps, 3) for i in escolhidos]}, f)
    print(f"{len(escolhidos)} de {len(usados)} quadros alinhados de uma vez em {saida} ({fps_real:.0f} fps reais)")


def main(entrada, saida, de=50):
    """`de`: quanto de "Preparando o vídeo" já passou."""
    cv2.setNumThreads(1)                               # quem divide o trabalho entre os núcleos é o em_paralelo
    cap = cv2.VideoCapture(entrada)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    minis, novos, matrizes = examinar(entrada, de)
    if not len(minis):
        sys.exit(f"Não consegui ler {entrada}")
    repetidos = len(novos) <= 0.85 * len(minis)     # só então os quadros repetidos saem
    usados = novos if repetidos else list(range(len(minis)))
    fps_real = fps * len(usados) / len(minis)

    ref_i = usados[mais_tipico(minis[usados])]
    faltam = matrizes[ref_i] is None                   # a referência era de uma câmera que aparece menos: compara tudo de novo com a principal
    if faltam:
        cena, matrizes = Cena(next(quadros(entrada, {ref_i}))[1]), [None] * len(minis)
        for n, (i, m) in enumerate(em_paralelo(lambda x: (x[0], cena.alinhar(x[1])), quadros(entrada, set(usados)))):
            matrizes[i] = m
            avanco(75, 90, n, len(usados))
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
                ao_vivo.mostrar(q)
                yield q, H

        out = Gravador(saida, fps_real, int(cap.get(3)), int(cap.get(4)))
        for n, q in enumerate(em_paralelo(lambda x: levar_yuv(*x), com_matriz())):
            avanco(90 if faltam else 75, 100, n, len(escolhidos))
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
    if sys.argv[1] == "--de-uma-vez":                  # vídeo, saída, filtro do ffmpeg e, se for o caso, --bola e --se-mexer
        cv2.setNumThreads(1)
        try:
            de_uma_vez(*sys.argv[2:5], "--bola" in sys.argv, "--se-mexer" in sys.argv)
        except SemPressa as e:
            print(f"Em passadas: {e}.")
            sys.exit(5)
        sys.exit()
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "clip.mp4", int(sys.argv[3]) if len(sys.argv) > 3 else 50)
