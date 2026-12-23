"""Confere de que lado a câmera está, pelos 4 cantos da mesa. Uso: python teste_mesa.py"""
import numpy as np
from achar_mesa import montar

TAM = (1280, 720)


def rede(dados):
    """Os dois pontos da rede na imagem, da esquerda para a direita."""
    return sorted(np.round(dados["pontos"][4:]).tolist())


def perto(a, b, folga=6):
    return np.abs(np.array(a) - np.array(b)).max() <= folga


# vídeo real de campeonato: câmera na diagonal. A rede foi medida na própria imagem.
diagonal = [[341, 450], [730, 477], [778, 381.5], [542, 370]]
for ordem in ((0, 1, 2, 3), (2, 0, 3, 1), (3, 2, 1, 0)):              # a ordem dos toques não importa
    m = montar([diagonal[i] for i in ordem], TAM)
    assert perto(rede(m), [[471, 398], [762, 413]]), rede(m)
print("OK    câmera na diagonal")

lado = [[300, 520], [980, 520], [940, 440], [340, 440]]
m = montar(lado, TAM)
assert m.get("vista") is None and perto(rede(m), [[640, 440], [640, 520]]), m
assert montar(lado).get("vista") is None                             # sem o tamanho da imagem, vale a forma
print("OK    câmera de lado")

atras = [[420, 600], [860, 600], [760, 380], [520, 380]]
m = montar(atras, TAM)
assert m["vista"] == "fundo" and rede(m)[0][1] == rede(m)[1][1] and montar(atras)["vista"] == "fundo", m
print("OK    câmera atrás")

# a pessoa virou a rede: vale o que ela disse, em qualquer sentido
for q in (lado, atras, diagonal):
    a, b = montar(q, em_ordem=True), montar(q[1:] + q[:1], em_ordem=True)
    assert not perto(rede(a), rede(b), 20)
    assert perto(rede(a), rede(montar([q[1], q[0], q[3], q[2]], em_ordem=True)), 1)
print("OK    rede virada à mão")

# câmeras simuladas, com 4 px de erro no toque: precisa acertar quase sempre
rng, certos, total = np.random.default_rng(7), 0, 0
while total < 400:
    ang, dist, alt, f = rng.uniform(0, 2 * np.pi), rng.uniform(3, 9), rng.uniform(1.2, 3.2), rng.uniform(900, 2800)
    olho = np.array([1.37 + dist * np.cos(ang), 0.76 + dist * np.sin(ang), alt])
    z = np.array([1.37, 0.76, 0.76]) - olho
    z /= np.linalg.norm(z)
    x = np.cross(z, [0, 0, 1])
    x /= np.linalg.norm(x)
    na_tela = lambda p: np.array([f * (p - olho) @ x / ((p - olho) @ z) + 640, f * (p - olho) @ np.cross(z, x) / ((p - olho) @ z) + 360])
    q = np.array([na_tela(np.array([*c, 0.76])) for c in ((0, 0), (0, 1.525), (2.74, 1.525), (2.74, 0))])
    if q.min() < 5 or q[:, 0].max() > 1275 or q[:, 1].max() > 715:
        continue
    na_rede = np.array(sorted(na_tela(np.array([1.37, y, 0.76])).tolist() for y in (0, 1.525)))
    na_linha = np.array(sorted(na_tela(np.array([x_, 0.7625, 0.76])).tolist() for x_ in (0, 2.74)))      # a linha central
    achada = np.array(rede(montar(q + rng.normal(0, 4, q.shape), TAM)))
    total += 1
    certos += np.abs(achada - na_rede).sum() < np.abs(achada - na_linha).sum()
assert certos / total > 0.95, certos / total
print(f"OK    {certos} de {total} câmeras simuladas")
