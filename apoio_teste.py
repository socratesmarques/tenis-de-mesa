"""O vídeo artificial com som que os testes de ponta a ponta usam."""
import math, os, struct, subprocess, wave
import cv2
import imageio_ffmpeg
import numpy as np

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
VERDADE = {}      # onde a bola está em cada quadro do vídeo artificial


def video(pasta):
    mudo, som, final = (os.path.join(pasta, n) for n in ("mudo.mp4", "som.wav", "jogo teste ção.mp4"))
    mesa = np.int32([[300, 520], [980, 520], [940, 440], [340, 440]])
    out = cv2.VideoWriter(mudo, cv2.VideoWriter_fourcc(*"mp4v"), 30, (1280, 720))
    x, y, vx, vy = 330.0, 300.0, 18.0, -4.0
    for n in range(90):
        vy += 1.8
        x, y = x + vx, y + vy
        if y > 480 and vy > 0:
            y, vy = 480, -max(vy * 0.97, 18)
        if (x > 950 and vx > 0) or (x < 330 and vx < 0):
            vx, vy = -vx, -14.0
        VERDADE[n] = [round(x, 1), round(y, 1)]
        q = np.full((720, 1280, 3), 60, np.uint8)
        cv2.fillPoly(q, [mesa], (110, 60, 20))
        cv2.polylines(q, [mesa], True, (255, 255, 255), 5)
        cv2.line(q, (640, 440), (640, 520), (255, 255, 255), 4)
        cv2.circle(q, (int(x), int(y)), 8, (255, 255, 255), -1)
        out.write(q)
    out.release()
    with wave.open(som, "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", ""))
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 17))) for i in range(3 * 48000)))
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", mudo, "-i", som, "-c:v", "libx264", "-c:a", "aac", final], check=True)
    return final
