"""Acha batidas e quiques a partir da trajetória (bola.json + mesa.json).
Ideia: batida = a bola inverte o sentido ao longo da mesa (o topo do lançamento do
saque não conta, e o rali acaba quando a bola some); quique = entre duas batidas,
o "solavanco" para cima mais forte, sobre a metade de quem vai receber.
Uso: python eventos.py"""
import json
import cv2
import numpy as np

COMP, LARG = 2.74, 1.525


def inversoes(fr, v, minimo):
    """Extremos alternados (zigue-zague): só conta virada maior que `minimo` pixels."""
    achados, sentido, ext = [], 0, 0
    lo = hi = 0
    for i in range(1, len(v)):
        if sentido == 0:
            lo, hi = (i if v[i] < v[lo] else lo), (i if v[i] > v[hi] else hi)
            if v[hi] - v[lo] > minimo:
                sentido = 1 if hi > lo else -1
                primeiro, ext = (lo, hi) if sentido == 1 else (hi, lo)
                if primeiro > 0:
                    achados.append((primeiro, -sentido))   # +1 = máximo, -1 = mínimo
        elif (v[i] - v[ext]) * sentido > 0:
            ext = i
        elif (v[ext] - v[i]) * sentido > minimo:
            achados.append((ext, sentido))
            sentido, ext = -sentido, i
    return achados


def instante(fr, v, i):
    """Se a virada caiu num buraco da trajetória, cruza as retas de antes e depois."""
    for a, b in ((i, i + 1), (i - 1, i), (i + 1, i + 2), (i - 2, i - 1)):
        if 0 <= a and b < len(fr) and fr[b] - fr[a] > 2 and a >= 2 and b + 2 < len(fr):
            p = np.polyfit(fr[a - 2:a + 1], v[a - 2:a + 1], 1)
            q = np.polyfit(fr[b:b + 3], v[b:b + 3], 1)
            if p[0] * q[0] < 0:
                t = (q[1] - p[1]) / (p[0] - q[0])
                if fr[a] <= t <= fr[b]:
                    return int(round(t))
    return int(fr[i])


def solavanco(fr, y, i, n=4):
    """Quanto a velocidade vertical mudou para cima no quadro fr[i] (positivo = quicou)."""
    antes = [j for j in range(max(0, i - n), i + 1) if fr[i] - fr[j] <= n + 1]
    depois = [j for j in range(i, min(len(fr), i + n + 1)) if fr[j] - fr[i] <= n + 1]
    if len(antes) < 3 or len(depois) < 3:
        return 0.0
    va = np.polyfit(fr[antes], y[antes], 1)[0]
    vd = np.polyfit(fr[depois], y[depois], 1)[0]
    return float(va - vd)


def topo_do_voo(fr, y, f, escala, n=8):
    """A bola só subiu e desceu (arco limpo, como no lançamento do saque): ninguém bateu."""
    perto = np.abs(fr - f) <= n
    if perto.sum() < 12:
        return False
    t = fr[perto] - f
    c = np.polyfit(t, y[perto], 2)
    erro = np.sqrt(np.mean((np.polyval(c, t) - y[perto]) ** 2))
    apice = -c[1] / (2 * c[0]) if c[0] > 0 else None
    return apice is not None and abs(apice) <= n / 2 and erro < escala * 0.015


def filtrar(fr, y, batidas, escala, fundo):
    """Tira o lançamento do saque e encerra o rali quando a bola some."""
    boas, fim, lancamento = [], None, False
    for f, lado in batidas:
        antes, depois = fr[fr <= f], fr[fr >= f]
        sumida = not len(antes) or not len(depois) or f - antes[-1] > 12 or depois[0] - f > 12
        if np.abs(fr - f).min() > 3 or sumida:      # virada sem bola vista antes e depois: o ponto acabou
            fim = f
            break
        if fundo and lado == "LONGE" and topo_do_voo(fr, y, f, escala):
            lancamento = lancamento or not boas
            continue
        boas.append([f, lado])
    return boas, fim, lancamento


def detectar(pos, mesa):
    """pos: {quadro: (x, y)}. Retorna (batidas [[quadro, lado]], quiques [quadro])."""
    if len(pos) < 8:
        return [], []
    fr = np.array(sorted(pos))
    xy = np.array([pos[f] for f in fr], float)
    pts = np.array(mesa["pontos"][:4], float)
    fundo = mesa.get("vista") == "fundo"
    eixo = 1 if fundo else 0          # eixo da tela que acompanha o comprimento da mesa
    ext = np.ptp(pts[:, eixo])
    escala = np.ptp(pts[:, 0])
    minimo = ext * (0.45 if fundo else 0.12)
    v = xy[:, eixo]
    nomes = {1: "PERTO", -1: "LONGE"} if fundo else {1: "DIREITA", -1: "ESQUERDA"}
    viradas = inversoes(fr, v, minimo)
    batidas = [[instante(fr, v, i), nomes[s]] for i, s in viradas]
    batidas, acabou, lancamento = filtrar(fr, xy[:, 1], batidas, escala, fundo)

    H = np.float32(mesa["H"])
    metros = cv2.perspectiveTransform(np.float32(xy)[None], H)[0]
    cortes = [(None, None)] + [(b[0], b[1]) for b in batidas] + [(None, None)]
    quiques = []
    for k in range(len(cortes) - 1):
        ini, quem = cortes[k]
        fim, proximo = cortes[k + 1]
        ini = int(fr[0]) - 3 if ini is None else ini
        fim = (int(fr[-1]) + 3 if acabou is None else acabou) if fim is None else fim
        if quem is None and lancamento:
            continue      # antes do saque a bola não quica na mesa
        # metade que recebe: a de quem bate em seguida, ou a oposta de quem bateu
        if proximo:
            alvo_longe = proximo in ("LONGE", "DIREITA")
        elif quem:
            alvo_longe = quem in ("PERTO", "ESQUERDA")
        else:
            continue
        melhor = (escala * 0.012, None)    # solavanco mínimo, em pixels por quadro
        for i, f in enumerate(fr):
            if not ini + 2 <= f <= fim - 2:
                continue
            comp, larg = metros[i]
            if not (-0.15 <= comp <= COMP + 0.15 and -0.15 <= larg <= LARG + 0.15):
                continue
            if (comp > COMP / 2) != alvo_longe:
                continue
            s = solavanco(fr, xy[:, 1], i)
            if s > melhor[0]:
                melhor = (s, int(f))
        if melhor[1] is not None:
            quiques.append(melhor[1])
    return batidas, quiques


def ralis(pos, mesa, fps, cortes=()):
    """Separa o vídeo em pontos: bola sumida por mais de 1 s ou corte de câmera encerra um.
    Retorna [{"ini", "fim", "batidas", "quiques"}] (quadros). Sem vários, vale o vídeo todo."""
    blocos, bloco, ant = [], {}, None
    for f in sorted(pos):
        if ant is not None and (f - ant > fps or any(ant < c <= f for c in cortes)):
            blocos.append(bloco)
            bloco = {}
        bloco[f], ant = pos[f], f
    blocos.append(bloco)
    achados = []
    for b in blocos:
        batidas, quiques = detectar(b, mesa)
        if len(batidas) >= 2 and quiques:
            ultimo = max([x[0] for x in batidas] + quiques)
            achados.append({"ini": min(b), "fim": min(max(b), ultimo + int(fps * 0.8)),
                            "batidas": batidas, "quiques": quiques})
    if len(achados) > 1:
        return achados
    if achados:
        batidas, quiques = achados[0]["batidas"], achados[0]["quiques"]
    else:
        batidas, quiques = detectar(pos, mesa)
    return [{"ini": min(pos, default=0), "fim": max(pos, default=0), "batidas": batidas, "quiques": quiques}]


def carregar():
    bola = json.load(open("bola.json"))
    return {int(k): v for k, v in bola["posicoes"].items()}, json.load(open("mesa.json"))


if __name__ == "__main__":
    b, q = detectar(*carregar())
    json.dump({"batidas": b, "quiques": q}, open("eventos.json", "w"))
    print("batidas:", b)
    print("quiques:", q)
