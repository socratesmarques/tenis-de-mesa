"""O vídeo artificial com som que os testes de ponta a ponta usam."""
import os, subprocess, wave
import cv2
import imageio_ffmpeg
import numpy as np

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
VERDADE = {}      # onde a bola está em cada quadro do vídeo artificial


def som(caminho, segundos):
    with wave.open(caminho, "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", ""))
        w.writeframes(np.int16(8000 * np.sin(np.arange(round(segundos * 48000)) / 17)).tobytes())


def video_da_partida(pasta, pontos=3, fps=30):
    """Uma partida simulada virada vídeo com som. Devolve (caminho, cantos, manchas por quadro, pontos de verdade)."""
    from partida_falsa import camera, partida
    mudo, audio, final = (os.path.join(pasta, n) for n in ("p_mudo.mp4", "p_som.wav", "partida.mp4"))
    cantos = np.int32(np.round(camera("diagonal")[1]))
    _, manchas, verdade, total = partida(11, "diagonal", pontos, fps)
    fundo = np.full((720, 1280, 3), 60, np.uint8)
    cv2.fillPoly(fundo, [cantos], (110, 60, 20))
    cv2.polylines(fundo, [cantos], True, (255, 255, 255), 5)
    out = cv2.VideoWriter(mudo, cv2.VideoWriter_fourcc(*"mp4v"), fps, (1280, 720))
    for n in range(total):
        q = fundo.copy()
        for x, y, *_ in manchas.get(n, []):
            cv2.circle(q, (round(float(x)), round(float(y))), 6, (255, 255, 255), -1)
        cv2.putText(q, str(n), (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (200, 200, 200), 3)      # nenhum quadro igual ao outro
        out.write(q)
    out.release()
    som(audio, total / fps)
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", mudo, "-i", audio, "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", final], check=True)
    return final, cantos.tolist(), {n: [[round(float(v), 3) for v in m] for m in lista] for n, lista in manchas.items()}, verdade


def video(pasta):
    mudo, audio, final = (os.path.join(pasta, n) for n in ("mudo.mp4", "som.wav", "jogo teste ção.mp4"))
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
    som(audio, 3)
    subprocess.run([FFMPEG, "-v", "error", "-y", "-i", mudo, "-i", audio, "-c:v", "libx264", "-c:a", "aac", final], check=True)
    return final
