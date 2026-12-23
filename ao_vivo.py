"""Uma imagem do que está sendo feito agora, para a página mostrar enquanto a pessoa espera (agora.jpg, na pasta do vídeo)."""
import os
import time

import cv2

ARQUIVO, A_CADA = "agora.jpg", 1.6


def mostrar(quadro, rgb=False, caixas=()):
    """Guarda este quadro, se o último já tiver mais de A_CADA segundos. Vários processos podem chamar: vale o de quem chegar.
    `caixas`: [(x1, y1, x2, y2)] para contornar. Nunca atrapalha o trabalho: se não der para gravar, segue."""
    agora = time.time()
    if agora - mostrar.ultima < A_CADA / 4:
        return
    mostrar.ultima = agora
    try:
        if os.path.exists(ARQUIVO) and agora - os.path.getmtime(ARQUIVO) < A_CADA:
            return
        h, w = quadro.shape[:2]
        k = min(1.0, 960 / max(h, w))
        q = cv2.resize(quadro, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
        if rgb:
            q = cv2.cvtColor(q, cv2.COLOR_RGB2BGR)
        for x1, y1, x2, y2 in caixas:
            cv2.rectangle(q, (round(x1 * k), round(y1 * k)), (round(x2 * k), round(y2 * k)), (0, 176, 255), 2, cv2.LINE_AA)
        parte = f"agora_{os.getpid()}.jpg"
        cv2.imwrite(parte, q, [cv2.IMWRITE_JPEG_QUALITY, 82])
        os.replace(parte, ARQUIVO)
    except OSError:                                    # alguém está lendo a anterior
        pass


mostrar.ultima = 0.0
