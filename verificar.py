"""Confere se a filmagem serve ANTES de gastar tempo processando."""
import shutil, subprocess, sys
import cv2
import numpy as np


def verificar(caminho):
    cap = cv2.VideoCapture(caminho)
    if not cap.isOpened():
        sys.exit(f"Não consegui abrir {caminho}")
    fps = cap.get(cv2.CAP_PROP_FPS)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    amostras = []
    for i in np.linspace(0, max(n - 1, 0), 8).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, q = cap.read()
        if ok:
            amostras.append(cv2.cvtColor(q, cv2.COLOR_BGR2GRAY))
    if not amostras:
        sys.exit("O vídeo não tem quadros legíveis.")

    avisos = []
    if fps < 59:
        avisos.append(f"{fps:.0f} fps: grave a 60 ou 120.")
    if w < h:
        avisos.append("Vídeo em pé: grave na horizontal.")
    if w < 1280:
        avisos.append("Resolução baixa: use 1080p.")
    brilho = float(np.mean(amostras))
    if brilho < 70:
        avisos.append("Imagem escura: coloque mais luz.")
    base = np.float32(amostras[0])
    mov = max((np.hypot(*cv2.phaseCorrelate(base, np.float32(a))[0]) for a in amostras[1:]), default=0)
    if mov > w * 0.005:
        avisos.append(f"A câmera parece ter se movido (~{mov:.0f} px).")
    if shutil.which("ffprobe"):
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                            "stream=index", "-of", "csv=p=0", caminho], capture_output=True, text=True)
        if not r.stdout.strip():
            avisos.append("Sem áudio: não dará para achar os pontos pelo som.")
    else:
        avisos.append("ffmpeg não instalado: não conferi o áudio.")

    print(f"{w}x{h}, {fps:.0f} fps, {n / max(fps, 1):.0f} s, brilho médio {brilho:.0f}")
    print("\n".join("ATENÇÃO: " + a for a in avisos) or "Filmagem OK.")


if __name__ == "__main__":
    verificar(sys.argv[1] if len(sys.argv) > 1 else "game.mp4")
