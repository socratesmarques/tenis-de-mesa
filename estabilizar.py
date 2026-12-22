"""Alinha todos os quadros ao primeiro (câmera de TV que se mexe) e para no corte de cena."""
import sys
import cv2
import numpy as np


def sem_repetidos(entrada):
    """Gravação de tela repete quadros; devolve só os novos e o fps real."""
    cap = cv2.VideoCapture(entrada)
    fps, novos, total, ant = cap.get(cv2.CAP_PROP_FPS), [], 0, None
    while True:
        ok, q = cap.read()
        if not ok:
            break
        total += 1
        g = cv2.cvtColor(q, cv2.COLOR_BGR2GRAY)
        h, w = g.shape
        meio = g[h // 7:h * 7 // 10, w // 4:w * 3 // 4]
        if ant is None or np.count_nonzero(cv2.absdiff(meio, ant) > 25) > meio.size * 0.003:
            novos.append(q)
            ant = meio
    return novos, fps * len(novos) / max(total, 1)


def main(entrada, saida):
    quadros, fps = sem_repetidos(entrada)
    if not quadros:
        sys.exit(f"Não consegui ler {entrada}")
    ref = quadros[0]
    h, w = ref.shape[:2]
    orb = cv2.ORB_create(4000)
    # ignora o que é fixo na TELA (placar embaixo à esquerda, logos no canto)
    mascara = np.full((h, w), 255, np.uint8)
    mascara[int(0.74 * h):, :int(0.34 * w)] = 0
    mascara[:int(0.14 * h), int(0.78 * w):] = 0
    kr, dr = orb.detectAndCompute(cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY), mascara)
    casar = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    out = cv2.VideoWriter(saida, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    n = 0
    for q in quadros:
        k, d = orb.detectAndCompute(cv2.cvtColor(q, cv2.COLOR_BGR2GRAY), mascara)
        m = casar.match(d, dr) if d is not None else []
        if len(m) < 40:
            break
        a = np.float32([k[x.queryIdx].pt for x in m])
        b = np.float32([kr[x.trainIdx].pt for x in m])
        H, dentro = cv2.findHomography(a, b, cv2.RANSAC, 3)
        if H is None or dentro.sum() < 40:
            break  # corte de cena
        out.write(cv2.warpPerspective(q, H, (w, h), borderMode=cv2.BORDER_REPLICATE))
        n += 1
    out.release()
    print(f"{n} quadros alinhados em {saida} ({fps:.0f} fps reais)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "clip.mp4")
