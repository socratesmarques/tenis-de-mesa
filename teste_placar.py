"""Confere a troca de saque e os números dos jogadores. Uso: python teste_placar.py"""
from video import estatisticas, sacador

L = ("PERTO", "LONGE")
zero = {"PERTO": 0, "LONGE": 0}
saca = lambda inicial, v, primeiro="PERTO": sacador(inicial, primeiro, v, L)

assert [saca(zero, [1] * n) for n in range(5)] == ["PERTO", "PERTO", "LONGE", "LONGE", "PERTO"]
# vídeo que começa em 1-0: resta um saque de quem abriu
assert [saca({"PERTO": 1, "LONGE": 0}, [1] * n) for n in range(3)] == ["PERTO", "LONGE", "LONGE"]
# do 10-10 em diante troca a cada ponto
assert [saca({"PERTO": 10, "LONGE": 10}, v) for v in ([], [1], [1, 2], [1, 2, 1])] == ["PERTO", "LONGE", "PERTO", "LONGE"]
# 11-0: o set seguinte abre com o outro jogador
assert saca(zero, [1] * 11) == "LONGE"
assert saca(zero, [1, 0]) is None and saca(zero, [], None) is None      # não dá para saber

ralis = [{"batidas": [[1, "PERTO"], [9, "LONGE"]], "quiques": [5, 12]}, {"batidas": [[20, "PERTO"]], "quiques": []}]
lugar = {5: (0.9, "LONGE"), 12: (0.1, "PERTO")}.get
e = estatisticas(ralis, {1}, [1, 2], ["PERTO", "PERTO"], lugar, {5: 0, 12: 0}, L)
assert e["PERTO"] == {"pontos": 1, "golpes": 1, "curtas": 0, "medias": 0, "longas": 1, "saques": 1, "saques_ganhos": 1}
assert e["LONGE"]["curtas"] == 1 and e["LONGE"]["pontos"] == 0        # o ponto fora do vídeo não conta
print("OK    saque e estatísticas")

# o nome fica com o mesmo jogador, mesmo que um espectador apareça maior por um instante
from jogadores import candidatos, seguir
caixa = lambda x, l=60, a=150: [x, 100, x + l, 100 + a]
joga, assiste, juiz = [caixa(500 + 4 * n) for n in range(30)], caixa(900, 70, 170), caixa(560, 40, 70)
quadros = [[j] + ([assiste] if 10 <= n < 16 else []) for n, j in enumerate(joga)]
assert seguir(quadros, 600) == joga
quadros = [[j, juiz] for j in joga[:20]] + [[juiz]] * 10                 # saiu da imagem: melhor ninguém do que o juiz
assert seguir(quadros, 600) == joga[:20] + [None] * 10
assert seguir([[], []], 600) == [None, None] and seguir([], 600) == []
mesa = [[300, 400], [900, 400], [860, 300], [340, 300], [600, 400], [600, 300]]
assert candidatos([caixa(100), caixa(130, 90, 200), caixa(1000)], mesa) == {"ESQUERDA": [1, 0], "DIREITA": [2]}
# um jogo de verdade: duas pessoas passam na frente da câmera, bem maiores do que a jogadora da direita, e o nome continua com ela
mesa = [[990.1, 734.5], [1416.9, 614.1], [1121.4, 578.1], [671.7, 669.4], [1203, 674], [896, 624]]
esquerda, direita = [477, 501, 630, 994], [1498, 396, 1602, 796]
for passa in ([1563, 536, 1920, 1072], [1365, 519, 1818, 1074], [1265, 625, 1715, 1078]):
    assert candidatos([passa, esquerda, direita], mesa) == {"ESQUERDA": [1], "DIREITA": [2]}, passa
print("OK    o nome acompanha o jogador")

# posições vindas do navegador: só entra o que faz sentido
import json, os, tempfile
from app import receber_bola
with tempfile.TemporaryDirectory() as pasta:
    with open(os.path.join(pasta, "bola_info.json"), "w") as f:
        json.dump({"quadros": 10, "largura": 100, "altura": 50, "fps": 30}, f)
    t = {"pasta": pasta}
    for ruim in (b"", b"[]", b"[1]", b'{"10": [1, 1]}', b'{"-1": [1, 1]}', b'{"1": [NaN, 1]}', b'{"1": [101, 1]}', b'{"1": [1]}',
                 b'{"x": [1, 1]}', b'{"1": null}', b"[" * 100000, b"\xff"):
        assert not receber_bola(t, ruim), ruim[:30]
    assert not os.path.exists(os.path.join(pasta, "bola.json"))
    assert receber_bola(t, b'{"3": [5, 6.5]}') and receber_bola(t, b"{}")
print("OK    posições do navegador")
