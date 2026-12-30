"""Partida inventada em 3D, para testar a separação dos pontos sem depender de vídeo: a bola voa com gravidade, ar e
efeito, é vista por uma câmera de mentira com tremor, sumiços e manchas de outras mesas. Quem saca, quem perde e como é sabido."""
import cv2
import numpy as np
from trajeto import COMP, LARG, Camera

DT = 0.001
CAMERAS = {"diagonal": ((-3.6, -1.6, 1.0), 0.85), "fundo": ((-4.5, 0.4, 1.5), 0.9), "alta": ((-6.5, 0.76, 3.2), 1.3), "lado": ((1.2, -4.5, 1.1), 0.9), "tv": ((-30.0, 0.7, 11.0), 3.9)}


def camera(nome, largura=1280, altura=720):
    """A câmera de mentira e os 4 cantos da mesa que ela vê."""
    lugar, focal = CAMERAS[nome]
    lugar, alvo = np.float64(lugar), np.float64([COMP / 2, LARG / 2, 0.1])
    z = (alvo - lugar) / np.linalg.norm(alvo - lugar)
    x = np.cross(z, [0, 0, 1]); x /= np.linalg.norm(x)
    c = Camera.__new__(Camera)
    c.K = np.float64([[focal * largura, 0, largura / 2], [0, focal * largura, altura / 2], [0, 0, 1]])
    c.R = np.stack([x, np.cross(z, x), z])
    c.t, c.lugar, c.largura, c.altura = -c.R @ lugar[:, None], lugar, largura, altura
    return c, c.ver([[0, 0, 0], [COMP, 0, 0], [COMP, LARG, 0], [0, LARG, 0]])


def voar(p, v, efeito, ate):
    """Anda até `ate(p, v)` mandar parar. Devolve os lugares, um por milésimo, e a velocidade no fim."""
    p, v, caminho = np.float64(p), np.float64(v), []
    while len(caminho) < 3000 and not ate(p, v):
        a = -0.12 * np.linalg.norm(v) * v + [0, 0, -9.81 + efeito]
        v = v + a * DT
        p = p + v * DT
        caminho.append(p)
    return caminho, v


def mirar(p, alvo, tempo, efeito):
    """Velocidade para sair de p e tocar a mesa em `alvo` depois de `tempo` segundos."""
    v = (np.float64([*alvo, 0.02]) - p) / tempo + [0, 0, 4.9 * tempo]
    for _ in range(8):
        fim = np.float64(voar(p, v, efeito, Contador(tempo))[0][-1])
        v = v + ([*alvo, 0.02] - fim) / tempo
    return v


class Contador:
    def __init__(self, tempo):
        self.n = round(tempo / DT)
    def __call__(self, p, v):
        self.n -= 1
        return self.n < 0


def quicar(v, sorte):
    return v * [sorte.uniform(0.75, 1.0), 0.9, -sorte.uniform(0.84, 0.92)]


def um_ponto(sorte, saca, alto=None):
    """`alto`: (menor, maior) velocidade com que a bola é jogada para cima no saque, em m/s, já saindo de uma mão que se mexe; None: joga
    baixo e do nada. Devolve (caminho a cada milésimo, eventos em segundos, quem perde, como)."""
    lado, caminho, golpes, quiques = saca, [], [], []
    agora = lambda: len(caminho) * DT
    ponta = lambda l: -0.25 if l == 0 else COMP + 0.25
    frente = lambda l: 1 if l == 0 else -1
    # bola na mão, lançada para cima
    y = sorte.uniform(0.2, LARG - 0.2)
    p = np.float64([ponta(lado), y, 0.2])
    caminho += [p] * round(sorte.uniform(0.3, 0.8) / DT)
    solta = sorte.uniform(*(alto or (2, 3.2)))
    if alto:                                       # a mão desce um pouco e sobe acelerando até soltar a bola
        n = int(sorte.integers(150, 260))
        s = np.arange(-n, 0) * DT
        sobe, lado_da_mao = solta * s + solta * s * s / (2 * n * DT), sorte.uniform(-0.25, 0.25) * s / (n * DT)
        caminho = [p + [lado_da_mao[0], 0, sobe[0]]] * len(caminho) + [p + [x, 0, z] for x, z in zip(lado_da_mao, sobe)]
    c, _ = voar(p, [0, 0, solta], 0, lambda p, v: v[2] < 0 and p[2] < 0.2)
    caminho += c
    golpes.append((agora(), lado))
    # saque: quica no próprio lado, passa a rede e quica no outro
    um = COMP / 2 - frente(lado) * sorte.uniform(0.7, 1.15)
    dois = COMP / 2 + frente(lado) * sorte.uniform(0.4, 1.2)
    v = mirar(caminho[-1], (um, y + sorte.uniform(-0.1, 0.1)), sorte.uniform(0.12, 0.18), 0)
    c, v = voar(caminho[-1], v, 0, lambda p, v: v[2] < 0 and p[2] < 0.02)
    caminho += c
    quiques.append((agora(), lado, *caminho[-1][:2]))
    v = mirar(caminho[-1], (dois, sorte.uniform(0.15, LARG - 0.15)), sorte.uniform(0.36, 0.5), 0)
    como, efeito = None, 0
    while True:
        c, v = voar(caminho[-1], v, efeito, lambda p, v: v[2] < 0 and p[2] < 0.02)
        caminho += c
        lado = 1 - lado
        quiques.append((agora(), lado, *caminho[-1][:2]))
        v = quicar(v, sorte)
        if como == "vai_perder" or len(golpes) > 14:
            break
        # o outro lado devolve, erra ou não alcança
        sorteio = sorte.random()
        if sorteio < 0.10:
            como = "nao_alcancou"
            c, v = voar(caminho[-1], v, 0, lambda p, v: p[2] < -0.7)
            caminho += c
            return caminho, golpes, quiques, lado, como
        c, v = voar(caminho[-1], v, 0, Contador(sorte.uniform(0.15, 0.38)))
        caminho += c
        golpes.append((agora(), lado))
        p = caminho[-1]
        if sorteio < 0.22:
            como = "rede"
            v = mirar(p, (COMP / 2, sorte.uniform(0.3, LARG - 0.3)), sorte.uniform(0.15, 0.3), 0)
            c, v = voar(p, v, 0, lambda q, v: (q[0] - COMP / 2) * frente(lado) > -0.02)
            caminho += c
            c, v = voar(caminho[-1], v * [-0.08, 0.1, 0.1], 0, lambda p, v: v[2] < 0 and p[2] < 0.02)
            caminho += c
            caminho += [caminho[-1]] * 300
            return caminho, golpes, quiques, lado, como
        if sorteio < 0.36:
            como = "fora"
            longe = COMP / 2 + frente(lado) * sorte.uniform(1.6, 2.6)
            v = mirar(p, (longe, sorte.uniform(-0.4, LARG + 0.4)), sorte.uniform(0.4, 0.6), 0)
            c, v = voar(p, v, 0, lambda p, v: p[2] < -0.7)
            caminho += c
            return caminho, golpes, quiques, lado, como
        alvo = (COMP / 2 + frente(lado) * sorte.uniform(0.35, 1.3), sorte.uniform(0.1, LARG - 0.1))
        efeito = sorte.uniform(-3, 3)
        v = mirar(p, alvo, sorte.uniform(0.28, 0.55), efeito)
    c, v = voar(caminho[-1], v, 0, lambda p, v: p[2] < -0.7)
    return caminho + c, golpes, quiques, lado, "nao_alcancou"


def partida(semente, vista="diagonal", pontos=20, fps=30, tremor=1.2, some=0.06, vizinhos=True, alto=None, devolve=0.0):
    """`devolve`: em que parte das vezes a bola fica com quem não saca, que a manda por cima da mesa antes do ponto. Devolve (câmera achada pelos cantos, manchas por quadro, pontos de verdade, total de quadros)."""
    sorte = np.random.default_rng(semente)
    cam, cantos = camera(vista)
    caminho, verdade = [], []
    for n in range(pontos):
        # entre os pontos: bola parada na mão, quicada na mesa pelo sacador, ou devolvida ao outro
        saca = (n // 2) % 2
        x = -0.1 if saca == 0 else COMP + 0.1
        parado = np.float64([x, sorte.uniform(0.3, 1.2), 0.15])
        caminho += [None] * round(sorte.uniform(1.5, 3) / DT)
        if sorte.random() < 0.5:
            dentro = parado + [0.3 if saca == 0 else -0.3, 0, 0]
            for _ in range(sorte.integers(2, 5)):
                c, v = voar(dentro, [0, 0, -1.5], 0, lambda p, v: p[2] < 0.02)
                caminho += c + voar(c[-1], [0, 0, 2.0], 0, lambda p, v: v[2] < 0 and p[2] < 0.15)[0]
        if devolve and sorte.random() < devolve:
            de, para = 1 - saca, 1 if saca == 1 else -1       # quica no próprio lado e no outro, como um saque, só que devagar
            p = np.float64([-0.2 if de == 0 else COMP + 0.2, sorte.uniform(0.3, 1.2), sorte.uniform(0.2, 0.4)])
            c, v = voar(p, mirar(p, (COMP / 2 - para * sorte.uniform(0.6, 1.0), p[1]), sorte.uniform(0.2, 0.3), 0), 0, lambda p, v: v[2] < 0 and p[2] < 0.02)
            caminho += c
            c, v = voar(caminho[-1], mirar(caminho[-1], (COMP / 2 + para * sorte.uniform(0.3, 1.1), sorte.uniform(0.4, 1.1)), sorte.uniform(0.45, 0.7), 0), 0, lambda p, v: v[2] < 0 and p[2] < 0.02)
            caminho += c + voar(c[-1], quicar(v, sorte), 0, Contador(sorte.uniform(0.2, 0.4)))[0]
            caminho += [None] * round(sorte.uniform(2, 9) / DT)
        caminho += [parado] * round(sorte.uniform(0.4, 1.0) / DT)
        c, golpes, quiques, perde, como = um_ponto(sorte, saca, alto) if alto else um_ponto(sorte, saca)
        base = len(caminho) * DT
        verdade.append({"saca": saca, "perdeu": perde, "como": como, "golpes": [[(t + base) * fps, l] for t, l in golpes],
                        "quiques": [[(t + base) * fps, l, x, y] for t, l, x, y in quiques]})
        caminho += c
    total = int(len(caminho) * DT * fps)
    manchas, zero = {}, cam.ver([[COMP / 2, LARG / 2, 0]])[0]
    outra = np.float64([sorte.uniform(-300, 300), -180])
    for f in range(total):
        p, lista = caminho[min(len(caminho) - 1, int(f / fps / DT))], []
        if p is not None:
            # quem está de frente para a câmera esconde a bola na hora do golpe
            escondida = sorte.random() < some or (vista != "lado" and p[0] < -0.15 and sorte.random() < 0.6)
            u, v = cam.ver([p])[0] + sorte.normal(0, tremor, 2)
            if not escondida and 0 <= u < cam.largura and 0 <= v < cam.altura:
                lista.append([u, v, sorte.uniform(0.5, 0.72), 350])
        if vizinhos:
            t = f / fps
            u, v = zero + outra + [90 * np.sin(2.3 * t), 25 * abs(np.sin(4.6 * t)) + 5]
            if sorte.random() < 0.5 and 0 <= u < cam.largura and 0 <= v < cam.altura:
                lista.append([u, v, sorte.uniform(0.3, 0.65), 200])
            if sorte.random() < 0.05:
                lista.append([*(sorte.uniform(0, 1, 2) * [cam.largura, cam.altura]), sorte.uniform(0.15, 0.5), 80])
        if lista:
            manchas[f] = lista
    return Camera(cantos + sorte.normal(0, 0.7, (4, 2)), cam.largura, cam.altura), manchas, verdade, total


def conferir(verdade, achados, fps):
    """Compara os pontos achados com os de verdade. Devolve as contas somadas."""
    r = dict(pontos=len(verdade), achados=0, a_mais=0, saque=0, saque_dito=0, perdeu=0, como=0, como_dito=0, golpes_iguais=0, quiques=0, quiques_ok=0, quiques_a_mais=0, lugar_do_saque=0, lugar_do_saque_ok=0, desvio=[], por_certeza=[])
    usados = set()
    for v in verdade:
        ini, fim = v["golpes"][0][0], max(v["golpes"][-1][0], v["quiques"][-1][0])
        melhor = max(((min(fim, a["fim"]) - max(ini, a["ini"]), i) for i, a in enumerate(achados) if i not in usados), default=(0, None))
        r["quiques"] += len(v["quiques"])
        if melhor[0] < 0.5 * (fim - ini):
            continue
        usados.add(melhor[1])
        a = achados[melhor[1]]
        r["achados"] += 1
        r["saque_dito"] += a["saca"] is not None
        r["saque"] += a["saca"] == v["saca"]
        r["perdeu"] += a["perdeu"] == v["perdeu"]
        r["por_certeza"].append((a["certeza"], a["perdeu"] == v["perdeu"]))
        if a["saca"] == v["saca"] and len(v["quiques"]) > 1:                     # onde o saque caiu, do outro lado: é o que o raio-x do saque mostra
            r["lugar_do_saque"] += 1
            q, (_, _, x, y) = next((q for q in a["quiques"][1:2] if q["x"] is not None and q["lado"] != a["saca"]), None), v["quiques"][1]
            r["lugar_do_saque_ok"] += q is not None and float(np.hypot(q["x"] - x, q["y"] - y)) < 0.2
        r["como_dito"] += a["como"] is not None
        r["como"] += a["como"] == v["como"]
        r["golpes_iguais"] += abs(len(a["batidas"]) - len(v["golpes"])) == 0
        livres = [q for q in a["quiques"] if q["x"] is not None]
        for f, lado, x, y in v["quiques"]:
            perto = [q for q in livres if abs(q["quadro"] - f) <= 0.1 * fps and q["lado"] == lado]
            if perto:
                q = min(perto, key=lambda q: abs(q["quadro"] - f))
                livres.remove(q)
                r["quiques_ok"] += 1
                r["desvio"].append(float(np.hypot(q["x"] - x, q["y"] - y)))
        r["quiques_a_mais"] += len(livres)
    r["a_mais"] = len(achados) - len(usados)
    return r
