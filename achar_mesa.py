"""Acha a mesa sozinho: região de cor uniforme, com 4 cantos e linhas brancas na borda.
Gera mesa.json. Uso: python achar_mesa.py clip.mp4"""
import json, os, sys
import cv2
import numpy as np
from mesa import COMPRIMENTO, LARGURA, calibrar, ordenar_fundo

LARG = 1280          # a busca é feita nesta largura


def fundo_limpo(video, n=25):
    """Mediana de quadros espalhados: os jogadores somem e a mesa fica."""
    cap = cv2.VideoCapture(video)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    quadros = []
    for i in np.linspace(0, max(total - 1, 0), n).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, q = cap.read()
        if ok:
            quadros.append(q)
    if not quadros:
        sys.exit(f"Não consegui ler {video}")
    return np.median(np.stack(quadros), axis=0).astype(np.uint8)


def linhas_brancas(img):
    """Traços finos mais claros que a vizinhança e pouco coloridos."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    realce = cv2.morphologyEx(hsv[..., 2], cv2.MORPH_TOPHAT, np.ones((11, 11), np.uint8))
    return ((realce > 30) & (hsv[..., 1] < 120) & (hsv[..., 2] > 110)).astype(np.uint8)


def quatro_cantos(contorno):
    casco = cv2.convexHull(contorno)
    perim = cv2.arcLength(casco, True)
    for f in (0.01, 0.015, 0.02, 0.03, 0.04, 0.05, 0.065, 0.08):
        p = cv2.approxPolyDP(casco, f * perim, True)
        if len(p) == 4:
            return p[:, 0].astype(float)
    return None


def em_volta(q):
    """Cantos em sentido horário na tela, começando no de cima à esquerda."""
    c = q.mean(0)
    q = q[np.argsort(np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0]))]
    return np.roll(q, -int(np.argmin(q.sum(1))), axis=0)


def linha_na_borda(branco, a, b, centro, alcance=9):
    """Para pontos ao longo do lado a-b, procura a linha branca mais externa."""
    d = (b - a) / max(np.linalg.norm(b - a), 1)
    fora = np.array([d[1], -d[0]])
    if np.dot((a + b) / 2 - centro, fora) < 0:
        fora = -fora
    total, passos = 40, np.arange(alcance, -alcance - 1, -1)
    base = a + (b - a) * np.linspace(0.06, 0.94, total)[:, None]
    x, y = np.round(base[:, None] + fora * passos[:, None]).astype(int).transpose(2, 0, 1)
    h, w = branco.shape
    dentro = (x >= 0) & (x < w) & (y >= 0) & (y < h)
    tem = dentro & (branco[np.where(dentro, y, 0), np.where(dentro, x, 0)] > 0)
    achou = tem.any(1)
    return base[achou] + fora * passos[tem.argmax(1)[achou], None], achou.sum() / total


def cruzar(r1, r2):
    (vx, vy, x, y), (ux, uy, a, b) = r1, r2
    t = ((a - x) * uy - (b - y) * ux) / (vx * uy - vy * ux)
    return np.array([x + t * vx, y + t * vy])


def avaliar(q, mascara, branco):
    """Nota de 0 a 1 para um quadrilátero ser a mesa; devolve também os cantos ajustados."""
    h, w = branco.shape
    area = cv2.contourArea(np.float32(q)) / (w * h)
    if not 0.008 < area < 0.45:
        return 0, q
    cheio = np.zeros_like(mascara)
    cv2.fillPoly(cheio, [np.int32(q)], 1)
    preenchido = (mascara & cheio).sum() / max(cheio.sum(), 1)
    q = em_volta(q)
    centro = q.mean(0)
    cobertura, retas = [], []
    for i in range(4):
        a, b = q[i], q[(i + 1) % 4]
        pts, c = linha_na_borda(branco, a, b, centro)
        cobertura.append(c)
        if len(pts) >= 8:
            retas.append(cv2.fitLine(np.float32(pts), cv2.DIST_HUBER, 0, 0.01, 0.01).ravel())
        else:
            d = (b - a) / np.linalg.norm(b - a)
            retas.append(np.array([d[0], d[1], a[0], a[1]]))
    ajustado = np.array([cruzar(retas[i - 1], retas[i]) for i in range(4)])
    if np.abs(ajustado - q).max() > 25:
        ajustado = q
    # linha central: liga o meio de dois lados opostos
    meios = [(ajustado[i] + ajustado[(i + 1) % 4]) / 2 for i in range(4)]
    central = 0
    for i in (0, 1):
        pts, c = linha_na_borda(branco, meios[i], meios[i + 2], meios[i] + 1, alcance=6)
        central = max(central, c)
    bordas = np.sort(cobertura)
    posicao = 1 - min(1.0, np.linalg.norm((centro - [w / 2, h * 0.55]) / [w, h]) * 1.6)
    nota = (0.45 * (bordas[1:].mean()) + 0.2 * central + 0.2 * max(0, (preenchido - 0.6) / 0.4)
            + 0.15 * posicao) * min(1.0, 0.5 + area * 12)
    return nota, ajustado


def procurar(img):
    """Devolve (nota, cantos) em pixels de img."""
    h, w = img.shape[:2]
    esc = LARG / w
    peq = cv2.resize(img, (LARG, round(h * esc)), interpolation=cv2.INTER_AREA)
    h, w = peq.shape[:2]
    branco = linhas_brancas(peq)
    lab = cv2.cvtColor(cv2.bilateralFilter(peq, 7, 40, 7), cv2.COLOR_BGR2LAB).astype(np.float32)
    lab[..., 0] *= 0.5            # a luz varia mais que a cor
    melhor, vistos = (0, None), []
    for sy in np.linspace(0.3, 0.85, 12):
        for sx in np.linspace(0.2, 0.8, 17):
            x, y = int(sx * w), int(sy * h)
            if branco[y, x]:
                continue
            cor = np.median(lab[y - 3:y + 4, x - 3:x + 4].reshape(-1, 3), axis=0)
            if any(np.linalg.norm(cor - c) < 6 and m[y, x] for c, m in vistos):
                continue
            dif = lab - cor
            distancia = np.einsum("ijk,ijk->ij", dif, dif)      # ao quadrado: bem mais rápido que a raiz
            for tol in (10, 17, 26):
                parecido = (distancia < tol * tol).astype(np.uint8)
                for k in (9, 17):   # junta as metades separadas pela linha central e pela rede
                    m = cv2.morphologyEx(parecido, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
                    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
                    _, rotulos = cv2.connectedComponents(m, connectivity=4)
                    r = rotulos[y, x]
                    if r == 0:
                        continue
                    comp = (rotulos == r).astype(np.uint8)
                    if comp.sum() > 0.45 * w * h:
                        continue
                    vistos.append((cor, comp))
                    cont, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                    q = quatro_cantos(cont[0])
                    if q is None:
                        continue
                    nota, ajustado = avaliar(q, comp, branco)
                    if nota > melhor[0]:
                        melhor = (nota, ajustado)
    nota, q = melhor
    return nota, None if q is None else q / esc


FOCAIS = (0.7, 0.8, 0.9, 1.0, 1.15, 1.35, 1.6, 2.0, 2.6)     # de celular, em larguras da imagem


def encaixe(ponta, tam):
    """Quanto sobra de erro (em pixels, numa imagem de 1280) se a mesa de 2,74 x 1,525 m tiver
    `ponta[0]`-`ponta[1]` como uma das duas pontas. Os 4 cantos vêm em volta da mesa."""
    esc = LARG / max(tam)
    img = np.float64(ponta) * esc
    obj = np.float64([[0, 0, 0], [LARGURA, 0, 0], [LARGURA, COMPRIMENTO, 0], [0, COMPRIMENTO, 0]])
    menor = np.inf
    for k in FOCAIS:
        K = np.float64([[k * LARG, 0, tam[0] * esc / 2], [0, k * LARG, tam[1] * esc / 2], [0, 0, 1]])
        ok, r, t = cv2.solvePnP(obj, img, K, None, flags=cv2.SOLVEPNP_ITERATIVE)
        if ok and t[2, 0] > 0:
            volta = cv2.projectPoints(obj, r, t, K, None)[0][:, 0]
            menor = min(menor, float(np.sqrt(((volta - img) ** 2).sum(1).mean())))
    return menor


def achar_pontas(q, tam=None):
    """Põe os 4 cantos (já em volta da mesa) começando por uma ponta, o lado de 1,525 m.
    Decide pela perspectiva; sem o tamanho da imagem ou em caso de empate, pela forma na tela."""
    outro = np.roll(q, -1, axis=0)
    if tam:
        a, b = encaixe(q, tam), encaixe(outro, tam)
        if abs(a - b) > 1:
            return q if a < b else outro
    meio = lambda p: (p[0] + p[1]) / 2
    deitado = [np.abs(meio(p) - meio(p[2:]))[0] for p in (q, outro)]     # quanto as pontas se afastam na horizontal
    baixo, alto = (q, outro) if deitado[0] < deitado[1] else (outro, q)
    largura = (np.linalg.norm(baixo[1] - baixo[0]) + np.linalg.norm(baixo[3] - baixo[2])) / 2
    altura = abs(meio(baixo)[1] - meio(baixo[2:])[1])
    return baixo if largura / max(altura, 1) < 2.6 else alto


def montar(cantos, tam=None, em_ordem=False):
    """Dos 4 cantos da imagem, decide o tipo de câmera e monta o mesa.json.
    tam: (largura, altura) da imagem. em_ordem: a pessoa já disse que os 2 primeiros são uma ponta da mesa."""
    q = np.float64(cantos)
    if em_ordem:
        (ax, ay), (bx, by) = q[:2] - q.mean(0)
        if ax * by - ay * bx < 0:                      # sempre no sentido horário da tela
            q = q[[1, 0, 3, 2]]
    else:
        q = achar_pontas(em_volta(q), tam)
    um, dois = (q[0] + q[1]) / 2, (q[2] + q[3]) / 2     # o meio de cada ponta
    fundo = abs(um[1] - dois[1]) >= abs(um[0] - dois[0])     # a bola vai e volta mais para cima e para baixo na tela
    if (um[1] < dois[1]) if fundo else (um[0] > dois[0]):
        q = np.roll(q, -2, axis=0)                     # começa pela ponta de perto, ou pela da esquerda

    def meio(a, b, c, d):
        """Ponto da borda a-b no meio real da mesa (perspectiva, não a média)."""
        H = cv2.getPerspectiveTransform(np.float32([[0, 0], [1, 0], [1, 1], [0, 1]]), np.float32([a, b, c, d]))
        return cv2.perspectiveTransform(np.float32([[[0.5, 0], [0.5, 1]]]), H)[0]

    if fundo:
        pd, pe, le, ld = q                             # perto-direita, perto-esquerda, longe-esquerda, longe-direita
        esq, dir_ = meio(pe, le, ld, pd)
        dados = calibrar(ordenar_fundo([list(pe), list(pd), list(ld), list(le), esq.tolist(), dir_.tolist()]))
        dados["vista"] = "fundo"
    else:
        be, ce, cd, bd = q                             # baixo e cima de cada ponta: esquerda, depois direita
        perto, longe = meio(be, bd, cd, ce)
        dados = calibrar([list(be), list(bd), list(cd), list(ce), perto.tolist(), longe.tolist()])
    return dados


def levar_cantos(cantos, de, para):
    """Cantos marcados na imagem `de` -> os mesmos lugares na imagem `para` (o alinhamento pode ter deslocado a cena).
    Se as duas não casarem com folga, devolve os cantos só ajustados ao tamanho."""
    cantos = np.float64(cantos) * [para.shape[1] / de.shape[1], para.shape[0] / de.shape[0]]
    de = cv2.resize(de, (para.shape[1], para.shape[0]))
    orb = cv2.ORB_create(3000)
    (ka, da), (kb, db) = (orb.detectAndCompute(cv2.cvtColor(q, cv2.COLOR_BGR2GRAY), None) for q in (de, para))
    par = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(da, db) if da is not None and db is not None else []
    if len(par) < 60:
        return cantos.tolist()
    H, dentro = cv2.findHomography(np.float32([ka[p.queryIdx].pt for p in par]), np.float32([kb[p.trainIdx].pt for p in par]), cv2.RANSAC, 2)
    if H is None or dentro.sum() < 60:
        return cantos.tolist()
    novos = cv2.perspectiveTransform(np.float64([cantos]), H)[0]
    return (novos if np.abs(novos - cantos).max() > 1.5 else cantos).tolist()       # câmera parada: fica como foi marcado


def main(video):
    img = fundo_limpo(video)
    nota, cantos = procurar(img)
    cv2.imwrite("mesa_fundo.jpg", img)
    if cantos is None or nota < 0.55:
        sys.exit(3)     # quem chamou decide: pedir os 4 cantos à pessoa
    dados = montar(cantos, (img.shape[1], img.shape[0]))
    dados["confianca"] = round(float(nota), 3)
    with open("mesa.json.part", "w") as f:
        json.dump(dados, f)
    os.replace("mesa.json.part", "mesa.json")      # outro programa pode estar lendo
    print(f"Mesa encontrada (confiança {nota:.0%}).")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "clip.mp4")
