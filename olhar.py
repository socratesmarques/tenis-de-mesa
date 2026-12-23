"""Primeira olhada no vídeo, em segundos: onde está a mesa e quem aparece perto dela, para a pessoa conferir
antes da análise longa. Gera olhar.json, olhar_mesa.jpg (sem jogadores) e olhar_jogo.jpg.

    python olhar.py jogo.mp4        (sai com o código 1 se não conseguir ler o vídeo)"""
import sem_wmi  # noqa: F401  (primeiro de todos)
import json, os, sys
import cv2
import numpy as np
from achar_mesa import fundo_limpo, montar, procurar
from jogadores import escolher, escolher_fundo


def reduzir(q):
    """O mesmo tamanho do clip.mp4 do rastrear.py: no máximo 1920 no lado maior, medidas pares."""
    a, l = q.shape[:2]
    k = min(1.0, 1920 / max(a, l))
    return cv2.resize(q, (round(l * k / 2) * 2, round(a * k / 2) * 2), interpolation=cv2.INTER_AREA) if k < 1 else q


def pessoas(quadro, modelo):
    r = modelo(quadro, classes=[0], verbose=False)[0]
    return [[round(v) for v in c] for c in r.boxes.xyxy.cpu().numpy().tolist()]


def main(video):
    cap = cv2.VideoCapture(video)
    total, fps = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), cap.get(cv2.CAP_PROP_FPS) or 30
    if total < 10:
        sys.exit("Não consegui ler esse arquivo de vídeo.")
    img = reduzir(fundo_limpo(video))
    a, l = img.shape[:2]
    nota, cantos = procurar(img)
    mesa = montar(cantos, (l, a)) if cantos is not None and nota >= 0.55 else None

    from ultralytics import YOLO
    modelo = YOLO(os.path.join(os.path.dirname(os.path.abspath(__file__)), "yolo11n-seg.pt"))
    melhor = None
    for i in np.linspace(total * 0.1, total * 0.9, 8).astype(int):          # até achar um quadro com os dois jogadores
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, q = cap.read()
        if not ok:
            continue
        q = reduzir(q)
        caixas = pessoas(q, modelo)
        separar = escolher_fundo if mesa and mesa.get("vista") == "fundo" else escolher
        dois = [caixas[k] for k in separar(caixas, mesa["pontos"]).values()] if mesa else []
        if melhor is None or len(dois) > len(melhor[1]):
            melhor = q, dois
        if len(dois) == 2:
            break
    if melhor is None:
        sys.exit("Não consegui ler esse arquivo de vídeo.")
    cv2.imwrite("olhar_mesa.jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])
    cv2.imwrite("olhar_jogo.jpg", melhor[0], [cv2.IMWRITE_JPEG_QUALITY, 88])
    p = mesa["pontos"] if mesa else None
    with open("olhar.json", "w") as f:
        json.dump({"largura": l, "altura": a, "fps": round(fps, 3), "duracao": round(total / fps, 1),
                   # em volta da mesa; os 2 primeiros são uma ponta (o lado de 1,525 m)
                   "cantos": [p[0], p[3], p[2], p[1]] if p else None,
                   "confianca": round(float(nota), 3) if p else 0, "jogadores": melhor[1]}, f)


if __name__ == "__main__":
    main(sys.argv[1])
