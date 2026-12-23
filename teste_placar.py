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
