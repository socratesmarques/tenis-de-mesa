"""Calibração: clique 6 pontos da mesa. Salva mesa.json."""
import json, sys
import cv2
import numpy as np

COMPRIMENTO, LARGURA = 2.74, 1.525
NOMES = ["canto PERTO da camera, ESQUERDA", "canto PERTO, DIREITA", "canto LONGE, DIREITA",
         "canto LONGE, ESQUERDA", "rede na borda de PERTO", "rede na borda de LONGE"]
REAIS = np.float32([[0, 0], [COMPRIMENTO, 0], [COMPRIMENTO, LARGURA], [0, LARGURA],
                    [COMPRIMENTO / 2, 0], [COMPRIMENTO / 2, LARGURA]])


def calibrar(pontos):
    pontos = np.float32(pontos)
    H, _ = cv2.findHomography(pontos, REAIS)
    if H is None:
        raise ValueError("Pontos inválidos, clique de novo.")
    volta = cv2.perspectiveTransform(REAIS[None], np.linalg.inv(H))[0]
    erro = float(np.mean(np.linalg.norm(volta - pontos, axis=1)))
    return {"pontos": pontos.tolist(), "H": H.tolist(), "erro_px": erro}


NOMES_FUNDO = ["canto PERTO, ESQUERDA", "canto PERTO, DIREITA", "canto LONGE, DIREITA",
               "canto LONGE, ESQUERDA", "rede na borda ESQUERDA", "rede na borda DIREITA"]


def ordenar_fundo(p):
    """Câmera atrás de um jogador: o comprimento da mesa vai para o fundo da imagem."""
    pe, pd, ld, le, re_, rd = p
    return [pe, le, ld, pd, re_, rd]


def clicar(quadro, nomes=NOMES):
    pontos, mouse = [], [0, 0]

    def ao_mouse(ev, x, y, *_):
        mouse[:] = [x, y]
        if ev == cv2.EVENT_LBUTTONDOWN and len(pontos) < 6:
            pontos.append([x, y])

    # janela menor que o vídeo para caber na tela; os cliques continuam em pixels do vídeo
    cv2.namedWindow("mesa", cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
    alt, larg = quadro.shape[:2]
    escala = min(1.0, 1280 / larg, 720 / alt)
    cv2.resizeWindow("mesa", int(larg * escala), int(alt * escala))
    cv2.setMouseCallback("mesa", ao_mouse)
    while True:
        tela = quadro.copy()
        for p in pontos:
            cv2.circle(tela, tuple(p), 4, (0, 255, 0), -1)
        texto = f"Clique: {nomes[len(pontos)]}" if len(pontos) < 6 else "ENTER confirma"
        cv2.putText(tela, texto + " | z desfaz | q sai", (20, 40), 0, 0.9, (0, 255, 255), 2)
        # lupa para clicar com precisão
        x, y = mouse
        borda = cv2.copyMakeBorder(quadro, 20, 20, 20, 20, cv2.BORDER_CONSTANT)
        lupa = cv2.resize(borda[y:y + 40, x:x + 40], (240, 240), interpolation=cv2.INTER_NEAREST)
        cv2.drawMarker(lupa, (120, 120), (0, 255, 255), cv2.MARKER_CROSS, 30, 1)
        tela[60:300, -260:-20] = lupa
        cv2.imshow("mesa", tela)
        k = cv2.waitKey(20) & 0xFF
        if k == ord("q"):
            sys.exit("Cancelado.")
        if k == ord("z") and pontos:
            pontos.pop()
        if k == 13 and len(pontos) == 6:
            cv2.destroyAllWindows()
            return pontos


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--fundo"]
    fundo = "--fundo" in sys.argv
    video = args[0] if args else "clip.mp4"
    cap = cv2.VideoCapture(video)
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) // 3)  # o começo pode ser transição
    ok, quadro = cap.read()
    if not ok:
        sys.exit(f"Não consegui ler {video}")
    if fundo:
        dados = calibrar(ordenar_fundo(clicar(quadro, NOMES_FUNDO)))
        dados["vista"] = "fundo"
    else:
        dados = calibrar(clicar(quadro))
    json.dump(dados, open("mesa.json", "w"))
    print(f"Salvo em mesa.json. Erro médio: {dados['erro_px']:.1f} px")
    if dados["erro_px"] > 5:
        print("Erro alto: rode de novo e clique com mais cuidado.")
