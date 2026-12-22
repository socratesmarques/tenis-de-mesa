"""Teste com vídeo artificial (bola conhecida). Roda numa pasta temporária."""
import json, os, subprocess, sys, tempfile
import cv2
import numpy as np
from mesa import calibrar

AQUI = os.path.dirname(os.path.abspath(__file__))
pasta = tempfile.mkdtemp()
rng = np.random.default_rng(1)
fps, W, H = 60, 1280, 720
pontos = [[300, 520], [980, 520], [940, 470], [340, 470], [640, 520], [640, 470]]
json.dump(calibrar(pontos), open(os.path.join(pasta, "mesa.json"), "w"))

verdade, x, y, vx, vy = [], 330.0, 300.0, 9.0, -2.0
for f in range(300):
    vy += 0.45
    x, y = x + vx, y + vy
    if y > 495 and vy > 0:
        y, vy = 495, -vy * 0.97
        vy = min(vy, -9.0)
    if (x > 950 and vx > 0) or (x < 330 and vx < 0):
        vx, vy = -vx, -7.0
    verdade.append((x, y))

out = cv2.VideoWriter(os.path.join(pasta, "clip.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
for x, y in verdade:
    q = np.full((H, W, 3), 60, np.uint8)
    cv2.fillPoly(q, [np.int32(pontos[:4])], (110, 60, 20))
    for _ in range(3):  # ruído: brilhos soltos
        cv2.circle(q, (int(rng.integers(W)), int(rng.integers(H))), 3, (255, 255, 255), -1)
    cv2.circle(q, (int(x), int(y)), 6, (255, 255, 255), -1)
    out.write(q)
out.release()

subprocess.run([sys.executable, os.path.join(AQUI, "bola.py"), "clip.mp4"], cwd=pasta, check=True)
r = json.load(open(os.path.join(pasta, "bola.json")))
pos = {int(k): v for k, v in r["posicoes"].items()}
certos = sum(np.hypot(pos[f][0] - verdade[f][0], pos[f][1] - verdade[f][1]) < 10 for f in pos)
ys = [p[1] for p in verdade]
reais = [f for f in range(1, 299) if ys[f] >= 494.9 and ys[f - 1] < ys[f]]
ok = sum(any(abs(q["quadro"] - f) <= 2 for q in r["quiques"]) for f in reais)
print(f"Cobertura {len(pos)}/300 | corretos {certos}/{len(pos)} | quiques {ok}/{len(reais)} (detectados {len(r['quiques'])})")
