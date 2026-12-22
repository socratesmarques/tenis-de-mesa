"""Rastreia a bola e marca os quiques. Gera bola.json e bola_teste.mp4 (câmera lenta)."""
import argparse, json, os
import cv2
import numpy as np

CORES = {"branca": [((0, 0, 170), (180, 90, 255))],
         "laranja": [((5, 100, 130), (30, 255, 255))]}


def candidatos(ant, atual, prox, cor, ignorar, largura, area=None, cenario=None):
    g = [cv2.cvtColor(q, cv2.COLOR_BGR2GRAY) for q in (ant, atual, prox)]
    mov = cv2.min(cv2.absdiff(g[1], g[0]), cv2.absdiff(g[1], g[2]))
    mov = cv2.threshold(mov, 25, 255, cv2.THRESH_BINARY)[1]
    hsv = cv2.cvtColor(atual, cv2.COLOR_BGR2HSV)
    mc = np.zeros_like(mov)
    for lo, hi in CORES[cor]:
        mc |= cv2.inRange(hsv, lo, hi)
    m = cv2.dilate(mov & mc, np.ones((3, 3), np.uint8))
    if area is not None:
        m &= area
    if cenario is not None:  # só o que é mais claro que o cenário parado (ignora linhas da mesa)
        m &= cv2.threshold(cv2.subtract(g[1], cenario), 20, 255, cv2.THRESH_BINARY)[1]
    for poli in ignorar:
        if len(poli) > 2:
            cv2.fillPoly(m, [np.int32(poli)], 0)
    escala = (largura / 1920) ** 2
    achados = []
    n, _, st, cen = cv2.connectedComponentsWithStats(m)
    for i in range(1, n):
        x, y, w, h, area = st[i]
        if 6 * escala <= area <= 600 * escala and max(w, h) <= 5 * min(w, h):
            achados.append((float(cen[i][0]), float(cen[i][1])))
    return achados


def alinhar(q, ref):
    """Compensa o tremor da câmera: deforma q para encaixar em ref."""
    a, b = (cv2.cvtColor(x, cv2.COLOR_BGR2GRAY) for x in (q, ref))
    p = cv2.goodFeaturesToTrack(a, 300, 0.01, 10)
    if p is None or len(p) < 8:
        return q
    d, st, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None)
    M, _ = cv2.estimateAffinePartial2D(p[st == 1], d[st == 1])
    return q if M is None else cv2.warpAffine(q, M, (q.shape[1], q.shape[0]), borderMode=cv2.BORDER_REPLICATE)


def cenario_parado(caminho, amostras=40):
    """Mediana de vários quadros: mesa, chão e placas sem jogadores nem bola."""
    cap = cv2.VideoCapture(caminho)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    g = []
    for i in np.linspace(0, max(n - 1, 0), amostras).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, q = cap.read()
        if ok:
            g.append(cv2.cvtColor(q, cv2.COLOR_BGR2GRAY))
    return cv2.dilate(np.median(g, axis=0).astype(np.uint8), np.ones((5, 5), np.uint8))


def area_de_jogo(pontos_mesa, w, h):
    """Retângulo em volta e acima da mesa: fora dele é torcida e fundo."""
    xs, ys = zip(*pontos_mesa[:4])
    lm = max(xs) - min(xs)
    m = np.zeros((h, w), np.uint8)
    cv2.rectangle(m, (int(min(xs) - 0.35 * lm), int(min(ys) - 0.45 * lm)),
                  (int(max(xs) + 0.35 * lm), int(max(ys))), 255, -1)
    return m


def ajuste(pts):
    """x linear e y parabólico no tempo. Retorna (cx, cy, erro máximo)."""
    t = np.array([p[0] for p in pts], float)
    xy = np.array([p[1:] for p in pts], float)
    t0 = t - t[0]
    cx = np.polyfit(t0, xy[:, 0], 1)
    cy = np.polyfit(t0, xy[:, 1], 2)
    err = np.hypot(np.polyval(cx, t0) - xy[:, 0], np.polyval(cy, t0) - xy[:, 1])
    return cx, cy, float(err.max())


def trechos(cands, largura, fps):
    """Junta candidatos em arcos que caem como uma bola."""
    passo = largura * 0.04 * 60 / fps   # deslocamento máximo por quadro
    tol = largura * 0.006
    achados = []
    for f in range(len(cands)):
        for p in cands[f]:
            for q in (cands[f + 1] if f + 1 < len(cands) else []):
                d = np.hypot(q[0] - p[0], q[1] - p[1])
                if not largura * 0.002 < d < passo:
                    continue
                pts, falhas = [(f, *p), (f + 1, *q)], 0
                for g in range(f + 2, len(cands)):
                    ult = pts[-6:]
                    t = [u[0] - ult[0][0] for u in ult]
                    grau = 2 if len(ult) >= 4 else 1
                    px = np.polyval(np.polyfit(t, [u[1] for u in ult], 1), g - ult[0][0])
                    py = np.polyval(np.polyfit(t, [u[2] for u in ult], grau), g - ult[0][0])
                    perto = min(cands[g], key=lambda c: np.hypot(c[0] - px, c[1] - py), default=None)
                    if perto and np.hypot(perto[0] - px, perto[1] - py) < tol * (1 + falhas):
                        if ajuste((pts + [(g, *perto)])[-8:])[2] <= tol:
                            pts.append((g, *perto))
                            falhas = 0
                            continue
                    falhas += 1
                    if falhas > 3:
                        break
                if len(pts) < 6:
                    continue
                percurso = np.hypot(pts[-1][1] - pts[0][1], pts[-1][2] - pts[0][2])
                curvatura = ajuste(pts[-8:])[1][0]
                veloc = np.median([np.hypot(b[1] - a[1], b[2] - a[2]) / (b[0] - a[0])
                                   for a, b in zip(pts, pts[1:])])
                if veloc < largura * 0.003 * 60 / fps:
                    continue  # quase parado: tremor de fundo, não bola
                if percurso > largura * 0.04 and curvatura > -0.05:
                    achados.append(pts)
    return achados


def melhor_caminho(segs):
    """Só existe uma bola: escolhe os trechos sem sobreposição com mais pontos."""
    segs = sorted(segs, key=lambda s: s[-1][0])
    fins = [s[-1][0] for s in segs]
    melhor = [(0, [])]
    for i, s in enumerate(segs):
        j = int(np.searchsorted(fins[:i], s[0][0], side="right"))
        com = (melhor[j][0] + len(s) - 2, melhor[j][1] + [s])
        melhor.append(max(melhor[i], com, key=lambda v: v[0]))
    return melhor[-1][1]


def rastro(caminho):
    """Preenche falhas curtas só DENTRO de um arco (não alisa quiques nem batidas)."""
    pos = {}
    for s in caminho:
        for a, b in zip(s, s[1:]):
            for f in range(a[0], b[0] + 1):
                k = (f - a[0]) / (b[0] - a[0])
                pos[f] = (a[1] + k * (b[1] - a[1]), a[2] + k * (b[2] - a[2]))
    return pos


def quiques(pos, H, janela=4):
    """Ponto mais baixo na tela, sobre a mesa."""
    achados = []
    for f in sorted(pos):
        antes = [pos[g][1] for g in range(f - janela, f) if g in pos]
        depois = [pos[g][1] for g in range(f + 1, f + janela + 1) if g in pos]
        y = pos[f][1]
        if len(antes) < 2 or len(depois) < 2:
            continue
        if y >= max(antes + depois) and y - min(antes) > 3 and y - min(depois) > 3:
            mx, my = cv2.perspectiveTransform(np.float32([[pos[f]]]), np.float32(H))[0][0]
            if -0.1 <= mx <= 2.84 and -0.15 <= my <= 1.675:
                if not achados or f - achados[-1]["quadro"] > janela:
                    achados.append({"quadro": f, "x_m": round(float(mx), 2), "y_m": round(float(my), 2)})
    return achados


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", nargs="?", default="clip.mp4")
    ap.add_argument("--cor", choices=CORES, default="branca")
    ap.add_argument("--parado", action="store_true", help="câmera fixa ou vídeo já estabilizado")
    a = ap.parse_args()
    mesa = json.load(open("mesa.json"))
    jog = json.load(open("jogadores.json")) if os.path.exists("jogadores.json") else {}

    cap = cv2.VideoCapture(a.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 60
    w, h = int(cap.get(3)), int(cap.get(4))
    cands, fila, n = [[]], [], 0
    zona = area_de_jogo(mesa["pontos"], w, h)
    cenario = cenario_parado(a.video) if a.parado else None
    while True:
        ok, q = cap.read()
        if not ok:
            break
        fila.append(q)
        if len(fila) == 3:
            pessoas = jog.get(str((n - 1) // 2 * 2), {})
            ignorar = [p["contorno"] for p in pessoas.values()]
            ant, atual, prox = fila
            if not a.parado:
                ant, prox = alinhar(ant, atual), alinhar(prox, atual)
            cands.append(candidatos(ant, atual, prox, a.cor, ignorar, w, zona, cenario))
            fila.pop(0)
        n += 1
    cands.append([])

    pos = rastro(melhor_caminho(trechos(cands, w, fps)))
    qq = quiques(pos, mesa["H"])
    json.dump({"fps": fps, "posicoes": pos, "quiques": qq}, open("bola.json", "w"))
    print(f"Bola em {len(pos)} de {n} quadros; {len(qq)} quiques.")

    cap = cv2.VideoCapture(a.video)
    out = cv2.VideoWriter("bola_teste.mp4", cv2.VideoWriter_fourcc(*"mp4v"), fps / 4, (w, h))
    marcas = {x["quadro"] for x in qq}
    for f in range(n):
        ok, q = cap.read()
        if not ok:
            break
        for g in range(f - 10, f + 1):
            if g in pos:
                cv2.circle(q, tuple(map(int, pos[g])), 3 if g < f else 8, (0, 255, 255), 2)
        for m in marcas:
            if 0 <= f - m < 20 and m in pos:
                cv2.circle(q, tuple(map(int, pos[m])), 18, (0, 0, 255), 2)
        cv2.putText(q, str(f), (20, 40), 0, 1, (255, 255, 255), 2)
        out.write(q)
    out.release()


if __name__ == "__main__":
    main()
