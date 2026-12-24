"""Confere a primeira olhada: a mesa é achada mesmo quando o vídeo começa sem ela, e quando não há mesa o programa pergunta.
Uso: python teste_olhar.py"""
import json, os, tempfile
import olhar
import cv2
import numpy as np

MESA = [[728, 477], [341, 449], [499, 368], [779, 380]]              # a mesma de um vídeo real
rng = np.random.default_rng(3)


def lugar(cor):
    """Um ginásio de mentira: manchas de vários tamanhos, para o alinhamento ter em que se apoiar."""
    q = np.full((720, 1280, 3), cor, np.uint8)
    for _ in range(420):
        x, y, a, b = *rng.integers(0, (1280, 330)), *rng.integers(8, 60, 2)
        cv2.rectangle(q, (int(x), int(y)), (int(x + a), int(y + b)), [int(v) for v in rng.integers(30, 200, 3)], -1)
    return q


def gravar(nome, cenas):
    out = cv2.VideoWriter(nome, cv2.VideoWriter_fourcc(*"mp4v"), 30, (1280, 720))
    for fundo, quadros, jogador in cenas:
        for n in range(quadros):
            q = fundo.copy()
            if jogador:                                              # esconde um canto da mesa boa parte do tempo
                x = 330 + round(170 * np.sin(n / 9))
                cv2.rectangle(q, (x - 45, 300), (x + 45, 640), (40, 40, 40), -1)
            out.write(q)
    out.release()


# uma câmera de TV com muito zoom, atrás de um jogador, desenha a mesa igual a um celular perto dela, de lado: quem decide é onde eles estão
lados = [[738.6, 591.7], [759.8, 408.8], [1186.3, 412], [1199.2, 593.9]]                       # os 2 primeiros são o lado esquerdo
perto, longe, juiz = [714, 601, 1268, 1022], [607, 126, 966, 554], [300, 380, 380, 560]
assert olhar.ponta_dos_jogadores(lados, [[perto, longe, juiz]] * 4) == 1
esquerda, direita = [380, 250, 640, 760], [1290, 240, 1560, 770]
assert olhar.ponta_dos_jogadores(lados, [[esquerda, direita]] * 4) == 0
assert olhar.ponta_dos_jogadores(lados, [[perto, longe]] * 2) is None and olhar.ponta_dos_jogadores(lados, [[perto]] * 9) is None
print("OK    a rede fica entre os dois jogadores")

ginasio, corredor = lugar((150, 120, 40)), lugar((60, 90, 110))
cv2.fillPoly(ginasio, [np.int32(MESA)], (110, 60, 20))
cv2.polylines(ginasio, [np.int32(MESA)], True, (255, 255, 255), 4)
aqui = os.getcwd()
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
    os.chdir(pasta)
    try:
        gravar("tarde.mp4", [(corredor, 80, False), (ginasio, 160, True)])
        olhar.main("tarde.mp4")
        o = json.load(open("olhar.json"))
        assert o["cantos"], "não achou a mesa"
        erro = max(min(np.hypot(*(np.array(c) - m)) for m in MESA) for c in o["cantos"])
        assert erro < 8, (erro, o["cantos"])
        print(f"OK    mesa achada num vídeo que começa sem ela (erro de {erro:.1f} px)")
        assert min(o["momentos"]) >= 80 / 30 - 0.1 and 6 <= o["de_fora"] <= 10, o
        assert o["jogo_em"] >= 80 / 30 - 0.1 and all(os.path.isfile(f"momento_{n}.jpg") for n in range(len(o["momentos"]))), o
        print("OK    só ficam os momentos em que a câmera está na mesa")

        gravar("sem.mp4", [(corredor, 60, True)])
        olhar.main("sem.mp4")
        o = json.load(open("olhar.json"))
        assert o["cantos"] is None and o["jogadores"] == [] and len(o["momentos"]) >= 10, o
        assert len([a for a in os.listdir() if a.startswith("momento_")]) == len(o["momentos"]), "sobraram momentos do vídeo anterior"
        print("OK    sem mesa, a pessoa é quem diz onde ela está")

        open("quebrado.mp4", "wb").write(b"isto nao e um video")
        try:
            olhar.main("quebrado.mp4")
            raise AssertionError("aceitou um arquivo que não é vídeo")
        except SystemExit as e:
            assert e.code, e
        print("OK    arquivo que não é vídeo é recusado")
    finally:
        os.chdir(aqui)
