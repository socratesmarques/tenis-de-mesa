"""Descobre quando os dois jogadores trocaram de lado, pela cor da roupa em cada ponta da mesa. Só responde quando a diferença é clara: com
roupas parecidas, ou sem ver os dois, não diz nada e a conta continua sendo a do placar."""
import json, os
from concurrent.futures import ThreadPoolExecutor
import numpy as np

OLHADAS, MINIMO = 5, 8         # imagens por ponto, e com quantos pontos vistos dá para falar
PERTO = 45                     # quadros
SEPARADOS, TROCAR = 3.0, 12.0  # quantos desvios entre um jeito e o outro, e quanto custa supor uma troca


def cor_da_camisa(imagem, caixa):
    """A cor do meio do peito, em Lab, ou None se ele quase não aparece."""
    import cv2
    x1, y1, x2, y2 = caixa
    l, a = x2 - x1, y2 - y1
    peito = imagem[max(0, int(y1 + 0.2 * a)):max(0, int(y1 + 0.5 * a)), max(0, int(x1 + 0.3 * l)):max(0, int(x1 + 0.7 * l))]
    return np.median(cv2.cvtColor(peito, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(float), axis=0) if peito.size > 300 else None


def diferencas(video, pontos, jogadores, lados):
    """Para cada ponto, a cor de uma ponta menos a da outra. A luz muda durante o jogo, mas muda para os dois: na diferença ela quase some."""
    import cv2

    def de_um_trecho(quais):
        cap, saida = cv2.VideoCapture(video), []
        for p in quais:
            vistas, onde = [], None
            for f in np.linspace(p["ini"], p["fim"], OLHADAS).round().astype(int):
                os_dois = jogadores.get(str(f), {})
                if not all(l in os_dois for l in lados):
                    continue
                if onde is None or not 0 <= f - onde <= PERTO:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, int(f))
                else:                                      # ir passando os quadros é mais rápido do que um salto, que volta até a última imagem inteira
                    for _ in range(int(f) - onde):
                        cap.grab()
                ok, imagem = cap.read()
                onde = int(f) + 1
                cores = [cor_da_camisa(imagem, os_dois[l]["caixa"]) for l in lados] if ok else [None]
                if all(c is not None for c in cores):
                    vistas.append(cores[0] - cores[1])
            saida.append(np.median(vistas, axis=0) if vistas else np.full(3, np.nan))
        cap.release()
        return saida

    partes = [[pontos[n] for n in q] for q in np.array_split(np.arange(len(pontos)), 4)]
    with ThreadPoolExecutor(4) as varios:
        return np.array([d for parte in varios.map(de_um_trecho, partes) for d in parte]).reshape(-1, 3)


def achar_trocas(d):
    """[False, False, True, ...]: em cada ponto, os dois já estão trocados em relação ao começo do vídeo? None se não dá para dizer."""
    vistos = np.flatnonzero(~np.isnan(d).any(axis=1)) if len(d) else np.zeros(0, int)
    if len(vistos) < MINIMO:
        return None
    x = d[vistos]
    # de um ponto para o seguinte quase nunca há troca: o que muda entre vizinhos é o ruído, e é nele que a diferença é medida
    pulos = np.diff(x, axis=0)
    pulos = pulos[np.linalg.norm(pulos, axis=1) <= np.quantile(np.linalg.norm(pulos, axis=1), 0.9)]
    ruido = np.cov(pulos.T) / 2 + np.eye(3)
    y = np.linalg.solve(np.linalg.cholesky(ruido), (x - np.median(x, axis=0)).T).T
    y = y @ np.linalg.svd(y - y.mean(axis=0), full_matrices=False)[2][0]
    meio = [np.quantile(y, 0.1), np.quantile(y, 0.9)]
    for _ in range(20):                                    # os dois jeitos de estar na mesa, e o caminho com menos trocas entre eles
        custo = np.minimum((y[:, None] - np.array(meio)) ** 2 / 2, 8.0)              # um ponto estranho não compra uma troca sozinho
        nota, volta = custo[0], []
        for c in custo[1:]:
            de = [int(nota[1 - k] + TROCAR < nota[k]) for k in (0, 1)]
            volta.append([1 - k if de[k] else k for k in (0, 1)])
            nota = np.array([min(nota[k], nota[1 - k] + TROCAR) for k in (0, 1)]) + c
        k = int(np.argmin(nota))
        jeito = [k]
        for v in reversed(volta):
            k = v[k]
            jeito.append(k)
        jeito = np.array(jeito[::-1])
        if jeito.min() == jeito.max():
            return None                                    # ninguém trocou, ou as roupas não deixam ver
        novo = [float(np.median(y[jeito == k])) for k in (0, 1)]
        if np.allclose(novo, meio):
            break
        meio = novo
    sobra = 1.4826 * np.median(np.abs(y - np.array(meio)[jeito]))
    if abs(meio[1] - meio[0]) < SEPARADOS * max(1.0, sobra):
        return None
    # em cada troca, os vizinhos dos dois lados precisam mesmo ser diferentes: luz que muda devagar não é troca
    for t in np.flatnonzero(np.diff(jeito)):
        antes, depois = np.median(y[max(0, t - 4):t + 1]), np.median(y[t + 1:t + 6])
        if abs(antes - depois) < 0.6 * abs(meio[1] - meio[0]):
            return None
    tudo = jeito[np.clip(np.searchsorted(vistos, np.arange(len(d)), side="right") - 1, 0, None)]        # quem não foi visto fica como o ponto anterior
    return [bool(j != jeito[0]) for j in tudo]


def marcar(pontos, video="clip.mp4"):
    """Põe em cada ponto se os dois já trocaram de lado. Sem certeza, não põe nada."""
    if len(pontos) < MINIMO or not all(map(os.path.isfile, ("jogadores.json", "mesa.json", video))):
        return
    with open("jogadores.json") as f:
        jogadores = json.load(f)
    with open("mesa.json") as f:
        lados = ("PERTO", "LONGE") if json.load(f).get("vista") == "fundo" else ("ESQUERDA", "DIREITA")
    for p, trocado in zip(pontos, achar_trocas(diferencas(video, pontos, jogadores, lados)) or []):
        p["trocado"] = trocado
