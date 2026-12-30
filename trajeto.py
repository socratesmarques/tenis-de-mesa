"""Escolhe, entre as manchas que o modelo achou em cada quadro, o caminho da bola da nossa mesa.
O modelo aponta tudo o que parece bola: a da mesa vizinha, um tênis branco, um logotipo. Aqui entram três regras:
a bola anda de forma suave, cabe no espaço em volta da nossa mesa e não fica parada."""
import cv2
import numpy as np

COMP, LARG = 2.74, 1.525
MESA = np.float64([[0, 0, 0], [COMP, 0, 0], [COMP, LARG, 0], [0, LARG, 0]])
# até onde a bola em jogo costuma ir, em metros: ao longo da mesa, na largura e na altura acima dela
ESPACO = ((-3.0, COMP + 3.0), (-1.6, LARG + 1.6), (-0.76, 2.2))


class Camera:
    """Onde a câmera está, calculado pelos 4 cantos da mesa. Metros: x ao longo da mesa, y na largura, z para cima."""
    def __init__(self, pontos, largura, altura):
        img, melhor = np.float64(pontos[:4]), None
        self.largura, self.altura = largura, altura
        for k in np.geomspace(0.6, 4.5, 45):               # do celular em modo amplo à câmera de TV
            K = np.float64([[k * largura, 0, largura / 2], [0, k * largura, altura / 2], [0, 0, 1]])
            _, giros, lugares, _ = cv2.solvePnPGeneric(MESA, img, K, None, flags=cv2.SOLVEPNP_IPPE)
            for r, t in zip(giros, lugares):
                r, t = cv2.solvePnPRefineLM(MESA, img, K, None, r, t)
                erro = np.sqrt(((cv2.projectPoints(MESA, r, t, K, None)[0][:, 0] - img) ** 2).sum(1).mean())
                if t[2, 0] > 0 and (melhor is None or erro < melhor[0]):
                    melhor = erro, K, r, t
        self.erro, self.K, r, self.t = melhor
        self.R = cv2.Rodrigues(r)[0]
        self.lugar = (-self.R.T @ self.t).ravel()
        if self.lugar[2] < 0:                              # a câmera fica acima da mesa: é isso que diz o que é "para cima"
            self.R, self.lugar = self.R @ np.diag([1, 1, -1]), self.lugar * [1, 1, -1]

    def ver(self, pontos):
        """Pontos em metros -> pixels."""
        p = (np.float64(pontos).reshape(-1, 3) @ self.R.T + self.t.T) @ self.K.T
        return p[:, :2] / p[:, 2:]

    def metro(self, ponto=(COMP / 2, LARG / 2, 0)):
        """Quantos pixels tem um metro naquele lugar, olhado de frente."""
        fundo = (np.float64(ponto) @ self.R.T + self.t.T)[0, 2]
        return float(self.K[0, 0] / fundo)

    def zona(self):
        """Contorno, na imagem, do espaço em que a bola pode estar."""
        cantos = [(x, y, z) for x in ESPACO[0] for y in ESPACO[1] for z in ESPACO[2]]
        frente = [c for c in cantos if (np.float64(c) @ self.R.T + self.t.T)[0, 2] > 0.3]
        return cv2.convexHull(np.float32(self.ver(frente)))


def escolher(candidatas, camera, fps, cortes=(), some=0.4):
    """Um lugar por quadro, ou nenhum. `candidatas`: {quadro: [[x, y, pico, tamanho]]}. Devolve {quadro: [x, y]}.
    Programação dinâmica sobre pares de manchas seguidas: cada mancha vale pontos, e cada desvio do rumo custa.
    some: por quantos segundos a bola pode sumir (atrás do jogador) sem começar outro caminho."""
    zona = camera.zona()
    metro = camera.metro()                                 # pixels de um metro no meio da mesa
    pulo = 30 * metro / fps                                # 30 m/s: mais rápido que qualquer bola de amador
    folga = 1.2 * metro / fps + 0.04 * metro               # desvio de rumo normal entre dois quadros
    longe = max(1, round(some * fps))
    inicio = 0.08 * fps                                    # começar outro caminho só compensa se ele durar
    por_quadro = {}
    for f, lista in candidatas.items():
        boas = [c for c in lista if cv2.pointPolygonTest(zona, (float(c[0]), float(c[1])), False) >= 0]
        if boas:
            por_quadro[int(f)] = boas
    fixas = paradas(por_quadro, fps, 0.05 * metro)
    cortes = sorted(cortes)

    # estado: (quadro, mancha, quadro anterior, mancha anterior) -> [nota, velocidade, estado de onde veio]
    estados, recentes, melhor_fim, limpo = {}, [], (0.0, None), -np.inf
    for f in sorted(por_quadro):
        if f - limpo > 20 * fps:                           # numa partida inteira, guardar tudo encheria a memória
            esquecer(estados, [(g, i, k) for g in recentes for i in range(len(por_quadro[g])) for k in estados[g, i]] + [melhor_fim[1]], limpo)
            limpo = f
        recentes = [g for g in recentes if f - g <= longe and not any(g < c <= f for c in cortes)]
        for i, (x, y, pico, _) in enumerate(por_quadro[f]):
            vale = max(0.02, pico - 0.15) * (0.1 if (f, i) in fixas else 1.0)
            aqui = {(None, None): (melhor_fim[0] + vale - inicio, None, melhor_fim[1])}      # começa outro caminho
            for g in recentes:
                dt = f - g
                for j, (a, b, _, _) in enumerate(por_quadro[g]):
                    d = abs(complex(x - a, y - b))        # o mesmo que np.hypot, muito mais rápido para um número só
                    if d > pulo * dt:
                        continue
                    v, melhor = ((x - a) / dt, (y - b) / dt), None
                    for chave, (nota, va, _) in estados[g, j].items():
                        if va is None:
                            custo = 0.25 * min(1.0, d / dt / (6 * folga))
                        else:
                            desvio = abs(complex(v[0] - va[0], v[1] - va[1]))      # golpe e quique mudam o rumo: o custo tem teto
                            custo = 0.8 * min(1.0, max(0.0, desvio - folga) / (5 * folga))
                        n = nota + vale - custo - 0.04 * (dt - 1)
                        if melhor is None or n > melhor[0]:
                            melhor = n, v, (g, j, chave)
                    if melhor:
                        aqui[g, j] = melhor
            estados[f, i] = aqui
        for i in range(len(por_quadro[f])):
            for chave, e in estados[f, i].items():
                if e[0] > melhor_fim[0]:
                    melhor_fim = e[0], (f, i, chave)
        recentes.append(f)

    pos, onde = {}, melhor_fim[1]
    while onde:
        f, i, chave = onde
        pos[f] = [float(por_quadro[f][i][0]), float(por_quadro[f][i][1])]
        onde = estados[f, i][chave][2]
    return dict(sorted(pos.items()))


def esquecer(estados, vivos, desde):
    """Apaga, de `desde` em diante, os caminhos que já não levam a nenhum dos `vivos`. O resultado não muda."""
    usados = {}
    for onde in vivos:
        while onde and onde[0] >= desde and onde[2] not in usados.setdefault(onde[:2], set()):
            usados[onde[:2]].add(onde[2])
            onde = estados[onde[:2]][onde[2]][2]
    for chave in [k for k in estados if k[0] >= desde]:
        if chave in usados:
            estados[chave] = {k: v for k, v in estados[chave].items() if k in usados[chave]}
        else:
            del estados[chave]


def paradas(por_quadro, fps, raio):
    """Manchas que ficam no mesmo lugar por muito tempo (logotipo, tênis de quem assiste): {(quadro, índice)}."""
    fixas, janela, minimo = set(), round(fps * 1.5), max(4, round(fps * 0.5))
    casas = {}
    for f, lista in por_quadro.items():
        for i, (x, y, *_) in enumerate(lista):
            casas.setdefault((round(x / raio), round(y / raio)), []).append((f, i, x, y))
    for (cx, cy), itens in casas.items():
        perto = [p for a in (-1, 0, 1) for b in (-1, 0, 1) for p in casas.get((cx + a, cy + b), ())]
        for f, i, x, y in itens:
            if len({g for g, _, a, b in perto if abs(g - f) <= janela and np.hypot(a - x, b - y) <= raio}) >= minimo:
                fixas.add((f, i))
    return fixas
