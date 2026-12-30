"""Do caminho da bola aos pontos do jogo: onde quicou, quem bateu, quem sacou e quem ficou sem devolver.
Usa a câmera em metros (trajeto.py): antes e depois de um quique a bola voa caindo pela gravidade, e o quique é o
único lugar em que os dois voos se encontram na altura da mesa. Isso vale para qualquer ângulo de câmera."""
import json
import os
from bisect import bisect_left
from concurrent.futures import ProcessPoolExecutor
import cv2
import numpy as np
import movimento
import regras
import trocas
from trajeto import COMP, LARG, Camera, escolher

VERSAO = 5                                # muda quando a separação dos pontos melhora: quem foi analisado antes é separado de novo ao refazer o vídeo
G, RAIO, ARRASTO = 9.81, 0.02, 0.12       # gravidade, raio da bola (m) e freio do ar (1/m)

# O que se espera de uma bola de tênis de mesa: (pesos das incógnitas, valor, folga). Segura o ajuste quando a câmera não
# deixa ver a distância; medida boa vence esta expectativa.
#   quique: x y | vx vy vz antes | vx vy vz depois
QUIQUE = [([1, 0, 0, 0, 0, 0, 0, 0], COMP / 2, 1.0), ([0, 1, 0, 0, 0, 0, 0, 0], LARG / 2, 0.6),
          ([0, 0, 1, 0, 0, 0, 0, 0], 0, 8.0), ([0, 0, 0, 1, 0, 0, 0, 0], 0, 2.5), ([0, 0, 0, 0, 1, 0, 0, 0], -2.5, 1.2),
          ([0, 0, 0, 0, 0.88, 0, 0, 1], 0, 0.5),        # a mesa devolve cerca de 88% da velocidade da queda
          ([0, 0, -0.85, 0, 0, 1, 0, 0], 0, 1.5), ([0, 0, 0, -0.9, 0, 0, 1, 0], 0, 0.8)]      # e a bola segue em frente
#   livre: x y z | vx vy vz | efeito
LIVRE = [([1, 0, 0, 0, 0, 0, 0], COMP / 2, 2.0), ([0, 1, 0, 0, 0, 0, 0], LARG / 2, 0.8), ([0, 0, 1, 0, 0, 0, 0], 0.3, 0.4),
         ([0, 0, 0, 1, 0, 0, 0], 0, 8.0), ([0, 0, 0, 0, 1, 0, 0], 0, 2.5), ([0, 0, 0, 0, 0, 1, 0], 0, 3.0),
         ([0, 0, 0, 0, 0, 0, 1], 0, 4.0)]
QUIQUE, LIVRE = ((np.float64([l for l, _, s in e]) / np.float64([[s] for *_, s in e]), np.float64([v / s for _, v, s in e]))
                 for e in (QUIQUE, LIVRE))


def voo(camera, quadros, pos, fps, centro, sigma, quique):
    """Ajusta o voo aos quadros. quique: dois voos que se encontram na mesa no quadro `centro`; senão, um voo só.
    Devolve (erro, incógnitas): erro é a soma dos desvios ao quadrado, cada um com teto."""
    M, m = camera.K @ camera.R, (camera.K @ camera.t).ravel()
    s = (np.float64(quadros) - centro) / fps
    uv, antes, n = np.float64([pos[f] for f in quadros]), s < 0, len(quadros)
    P, alvo = QUIQUE if quique else LIVRE
    B, fixo = np.zeros((n, 3, P.shape[1])), np.zeros((n, 3))
    if quique:
        B[:, 0, 0] = B[:, 1, 1] = 1
        for k in range(3):
            B[antes, k, 2 + k], B[~antes, k, 5 + k] = s[antes], s[~antes]
        fixo[:, 2] = RAIO
    else:
        for k in range(3):
            B[:, k, k], B[:, k, 3 + k] = 1, s
        B[:, 2, 6] = s * s / 2
    fixo[:, 2] -= G * s * s / 2
    L = np.concatenate([M[0] - uv[:, :1] * M[2], M[1] - uv[:, 1:] * M[2]])      # cada quadro dá duas equações
    d = np.concatenate([uv[:, 0] * m[2] - m[0], uv[:, 1] * m[2] - m[1]])
    A = np.einsum("ik,ikj->ij", L, np.concatenate([B, B]))
    prof = np.full(n, (np.float64([COMP / 2, LARG / 2, 0]) @ M.T + m)[2])
    peso, freio = np.ones(n), np.zeros((n, 3))
    for _ in range(4):
        w = np.concatenate([peso / (prof * sigma)] * 2)
        base = fixo + freio
        A2 = np.vstack([A * w[:, None], P])
        b2 = np.concatenate([(d - (L * np.concatenate([base, base])).sum(1)) * w, alvo])
        x = np.linalg.solve(A2.T @ A2, A2.T @ b2)
        p = (np.einsum("ikj,j->ik", B, x) + base) @ M.T + m
        prof = np.maximum(p[:, 2], 0.2)
        r = np.hypot(*(p[:, :2] / prof[:, None] - uv).T) / sigma
        peso = np.sqrt(np.minimum(1, 2 / np.maximum(r, 1e-6)))                  # quadro muito fora pesa menos
        v = np.where(antes[:, None], x[2:5], x[5:8]) if quique else np.broadcast_to(x[3:6], (n, 3))
        freio = -ARRASTO * np.minimum(np.linalg.norm(v, axis=1), 25)[:, None] * v * (s * s / 2)[:, None]
    return float(np.minimum(r * r, 12).sum() + ((P @ x - alvo) ** 2).sum()), x


def notas_de_quique(pos, camera, fps):
    """Os quiques prováveis. Cada quadro é uma conta à parte: num vídeo longo, vários processadores dividem o trabalho."""
    quadros, obras = sorted(pos), min(4, (os.cpu_count() or 2) // 2)
    if len(quadros) < 1500 or obras < 2:
        return notas_dos_quadros(quadros, pos, camera, fps)
    partes = [quadros[i:i + 300] for i in range(0, len(quadros), 300)]
    with ProcessPoolExecutor(obras) as varios:
        achados = []
        for n, parte in enumerate(varios.map(notas_dos_quadros, partes, [{f: pos[f] for f in range(p[0] - round(fps), p[-1] + round(fps)) if f in pos} for p in partes],
                                             [camera] * len(partes), [fps] * len(partes))):
            achados += parte
            print(f"progresso {n + 1}/{len(partes)}", flush=True)
    return achados


def notas_dos_quadros(quadros, pos, camera, fps, janelas=(0.17, 0.10)):
    """Para cada quadro em que a bola passa sobre a mesa na imagem: quanto o quique explica melhor que um voo só.
    A janela curta serve quando o golpe vem logo antes ou logo depois."""
    plano = np.linalg.inv(camera.K @ np.column_stack([camera.R[:, 0], camera.R[:, 1], camera.R[:, 2] * RAIO + camera.t.ravel()]))
    sigma = 0.8 * camera.largura / 512                     # precisão do modelo: menos de um pixel do mapa dele
    mesa = np.float32(camera.ver([[0, 0, RAIO], [COMP, 0, RAIO], [COMP, LARG, RAIO], [0, LARG, RAIO]]))
    achados = []
    for f in quadros:
        if cv2.pointPolygonTest(mesa, (float(pos[f][0]), float(pos[f][1])), True) < -5 * sigma:
            continue
        melhor = None
        for k in sorted({max(3, round(j * fps)) for j in janelas}):
            perto = [g for g in range(f - k, f + k + 1) if g in pos]
            if sum(g < f for g in perto) < 2 or sum(g > f for g in perto) < 2:
                continue
            livre, _ = voo(camera, perto, pos, fps, f, sigma, False)
            if livre < 4:                                  # o voo está liso: nada aconteceu aqui
                continue
            for c in np.arange(f - 0.5, f + 0.51, 0.25):
                erro, v = voo(camera, perto, pos, fps, c, sigma, True)
                ganho, erro = (livre - erro) / 2, erro / len(perto)
                nota = min(1.0, ganho / 20) * np.exp(-max(0.0, erro - 2) / 6)
                # muitos instantes chegam na nota máxima: entre iguais, vale o que encaixa melhor, e não o primeiro
                if v[4] < -0.3 and v[7] > 0.2 and (melhor is None or (nota, -erro) > (melhor["nota"], -melhor["erro"])):
                    melhor = {"quadro": float(c), "x": float(v[0]), "y": float(v[1]), "antes": v[2:5], "depois": v[5:8], "erro": erro, "ganho": ganho, "nota": nota}
        if melhor and melhor["nota"] > 0.1 and -0.6 < melhor["x"] < COMP + 0.6 and -0.3 < melhor["y"] < LARG + 0.3:
            melhor["lado"] = 0 if melhor["x"] < COMP / 2 else 1
            melhor["chega"] = (melhor["antes"][0] < 0) == (melhor["lado"] == 0)      # vai para o fundo do lado em que caiu
            if abs(melhor["x"] - COMP / 2) < 0.2:          # rente à rede: quase sempre é bola que bateu nela e caiu
                melhor["nota"] *= 0.3
            achados.append(melhor)
    return achados


def ligar(notas, pos, fps, cortes=()):
    """Junta os quiques em pontos pela regra do jogo e devolve a lista de pontos, cada um uma lista de quiques.
    Troca de bola: um quique de cada lado, sempre chegando. Saque: primeiro no lado de quem sacou, indo para a rede."""
    notas = sorted(notas, key=lambda q: q["quadro"])
    quadros = sorted(pos)
    visto = lambda a, b: (bisect_left(quadros, b) - bisect_left(quadros, a)) / (b - a)      # em que parte do tempo a bola apareceu
    fim, passado = [], (0.0, None)                         # melhor soma até aqui e de onde veio
    melhores = []                                          # (quadro, soma, índice) dos melhores finais, para começar outro ponto
    for i, q in enumerate(notas):
        antes = (0.0, None)
        for t, soma, j in melhores:
            if soma > antes[0] and (t <= q["quadro"] - 0.7 * fps or any(t < c <= q["quadro"] for c in cortes)):
                antes = soma, j
        # começar um ponto: com o saque é natural; já no meio da troca custa mais
        opcoes = [(antes[0] - (1.0 if q["chega"] else 0.7), ("comeco", antes[1]))]
        for j in range(i - 1, -1, -1):
            r = notas[j]
            dt = (q["quadro"] - r["quadro"]) / fps
            if dt > 2.4 or any(r["quadro"] < c <= q["quadro"] for c in cortes):
                break
            if not q["chega"]:
                continue
            if r["lado"] != q["lado"]:
                if r["chega"] and 0.25 <= dt <= 2.2:
                    opcoes.append((fim[j][0], ("troca", j)))
                elif not r["chega"] and 0.12 <= dt <= 0.9 and fim[j][1][0] == "comeco":
                    opcoes.append((fim[j][0], ("saque", j)))
            elif r["chega"] and 0.7 <= dt <= 2.4 and visto(r["quadro"], q["quadro"]) > 0.4:      # um quique que ninguém viu, no outro lado
                opcoes.append((fim[j][0] - 0.6, ("escondido", j)))
        soma, como = max(opcoes, key=lambda o: o[0])
        fim.append((soma + q["nota"] - 0.3, como))
        if fim[i][0] > passado[0]:
            passado = fim[i][0], i
            melhores.append((q["quadro"], fim[i][0], i))
    pontos, i = [], passado[1]
    while i is not None:
        ponto = []
        while True:
            como, j = fim[i][1]
            ponto.append({**notas[i], "como": como})
            i = j
            if como == "comeco":
                break
        pontos.append(ponto[::-1])
    return pontos[::-1]


def arco(camera, pos, quadros, fps, c, p0, v0, folga, sigma):
    """O voo que passa por `p0` (metros) no quadro `c`, ajustado aos `quadros`. `v0` e `folga`: a velocidade esperada ali.
    Devolve (erro, velocidade, efeito)."""
    v, efeito = np.float64(v0), 0.0
    if not quadros:
        return 0.0, v, efeito
    M, m = camera.K @ camera.R, (camera.K @ camera.t).ravel()
    s = (np.float64(quadros) - c) / fps
    uv, peso, n = np.float64([pos[f] for f in quadros]), np.ones(len(s)), len(s)
    P = np.diag([*(1 / np.float64(folga)), 1 / 4])                             # efeito da bola: até uns 4 m/s2
    B = np.zeros((n, 3, 4))
    for k in range(3):
        B[:, k, k] = s
    B[:, 2, 3] = s * s / 2
    L = np.concatenate([M[0] - uv[:, :1] * M[2], M[1] - uv[:, 1:] * M[2]])
    A = np.einsum("ik,ikj->ij", L, np.concatenate([B, B]))
    d = np.concatenate([uv[:, 0] * m[2] - m[0], uv[:, 1] * m[2] - m[1]])
    for _ in range(3):
        base = reto(p0, v, s)
        prof = np.maximum(((np.einsum("ikj,j->ik", B, np.append(v, efeito)) + base) @ M.T + m)[:, 2], 0.2)
        w = np.concatenate([peso / (prof * sigma)] * 2)
        A2 = np.vstack([A * w[:, None], P])
        b2 = np.concatenate([(d - (L * np.concatenate([base, base])).sum(1)) * w, P @ np.append(v0, 0)])
        x = np.linalg.solve(A2.T @ A2, A2.T @ b2)
        v, efeito = x[:3], float(x[3])
        r = np.hypot(*(camera.ver(np.einsum("ikj,j->ik", B, x) + base) - uv).T) / sigma
        peso = np.sqrt(np.minimum(1, 2 / np.maximum(r, 1e-6)))
    return float(np.minimum(r * r, 16).sum()), v, efeito


def reto(p0, v, s):
    """Onde a gravidade e o ar levam a bola que saiu de p0, sem contar o andar da própria velocidade."""
    base = np.zeros((len(s), 3)) + p0
    base[:, 2] -= G * s * s / 2
    return base - ARRASTO * min(np.linalg.norm(v), 25) * v * (s * s / 2)[:, None]


def onde_esta(p0, v, efeito, s):
    s = np.atleast_1d(np.float64(s))
    X = reto(p0, v, s) + np.outer(s, v)
    X[:, 2] += efeito * s * s / 2
    return X


def do_quique(q):
    return [q["x"], q["y"], RAIO]


LANCE, LANCE_CERTO = 0.4, 0.5              # segundos: um voo liso mais longo que isto, no começo do ponto, é a bola lançada para o saque
PRESO = (3.0, 1.5, 1.5)                   # quanto a velocidade medida no quique ainda pode mudar com o voo inteiro
SOLTO = (15.0, 5.0, 8.0)                  # depois de uma raquetada, quase tudo pode


def saindo(camera, pos, quadros, fps, q, sigma):
    return arco(camera, pos, quadros, fps, q["quadro"], do_quique(q), q["depois"], PRESO, sigma)


def chegando(camera, pos, quadros, fps, q, sigma):
    return arco(camera, pos, quadros, fps, q["quadro"], do_quique(q), q["antes"], PRESO, sigma)


def melhor_instante(custo, ini, fim, fps):
    """O instante de menor custo entre ini e fim: primeiro a passos largos, depois quadro a quadro."""
    passo = max(1.0, 0.04 * fps)
    h = min(np.arange(ini, fim + 1e-6, passo), key=custo)
    if passo > 1.5:
        h = min(np.arange(max(ini, h - passo), min(fim, h + passo) + 1e-6, 1.0), key=custo)
    return float(h)


def achar_golpe(camera, pos, fps, a, b, sigma):
    """O quadro do golpe entre dois quiques: onde deixa de valer o voo que saiu de `a` e passa a valer o que chega em `b`."""
    ini, fim = a["quadro"] + 0.04 * fps, b["quadro"] - 0.08 * fps
    if fim <= ini:
        return (a["quadro"] + b["quadro"]) / 2
    vistos = [f for f in range(int(np.ceil(a["quadro"])), int(b["quadro"]) + 1) if f in pos]
    h = melhor_instante(lambda h: saindo(camera, pos, [f for f in vistos if f <= h], fps, a, sigma)[0]
                        + chegando(camera, pos, [f for f in vistos if f > h], fps, b, sigma)[0], ini, fim, fps)
    # sem ver a bola na hora do golpe, fica no meio do sumiço
    antes, depois = max([f for f in vistos if f <= h], default=h), min([f for f in vistos if f > h], default=h)
    return (antes + depois) / 2 if depois > antes else h


def achar_saque(camera, pos, fps, q, sigma):
    """O quadro em que o sacador bateu: até onde, para trás, a bola segue o voo que chega no primeiro quique."""
    vistos = [f for f in range(int(q["quadro"] - 0.4 * fps), int(np.ceil(q["quadro"]))) if f in pos and f < q["quadro"]]
    p0, h = do_quique(q), q["quadro"] - 0.05 * fps
    for f in reversed(vistos):
        x = onde_esta(p0, q["antes"], 0, (f - q["quadro"]) / fps)
        if np.hypot(*(camera.ver(x)[0] - pos[f])) > 6 * sigma:
            break
        h = f
    return float(max(h, q["quadro"] - 0.3 * fps))


def achar_lancamento(camera, pos, fps, de, ate, sigma, segundo):
    """A bola jogada para o alto antes do saque: uma subida e descida lisa, quase no mesmo lugar, mais longa do que qualquer voo da troca de
    bola. Procura entre os quadros `de` e `ate`. `segundo`: quando cada quadro foi filmado. Devolve
    (último quadro dela no ar, primeiro quadro fora desse caminho, segundos que durou) ou None."""
    quadros = [f for f in range(int(np.ceil(de)), int(ate) + 1) if f in pos]
    if len(quadros) < 4:
        return None
    chao, alto = camera.ver([[COMP / 2, LARG / 2, 0], [COMP / 2, LARG / 2, 1]])
    metro = float(np.hypot(*(alto - chao)))
    baixo, quando = (chao - alto) / metro, segundo(np.float64(quadros))
    # cada lugar em dois números: quanto desceu e quanto andou para o lado. Numa gravação de tela o instante de cada quadro é incerto,
    # e a bola caindo rápido parece tremer
    lugares = np.float64([pos[f] for f in quadros]) @ np.float64([[baixo[0], -baixo[1]], [baixo[1], baixo[0]]])
    incerto = np.float64([np.hypot(sigma, 3 * metro * np.std(np.diff(segundo(np.arange(quadros[0], quadros[-1] + 1.0))))), sigma])
    queda = G * metro / 2

    def caminho(i, j):
        """Para baixo, a curva é a da gravidade, com folga para a distância da câmera e o freio do ar (s ao cubo); para o lado a bola anda
        reto. É a raquetada que muda o rumo."""
        s, dura = quando[i:j + 1] - quando[i], quando[j] - quando[i]
        B, x = lambda s: np.column_stack([np.ones_like(s), s, s * s, s ** 3]), []
        for eixo, (curva, folga, freio) in enumerate(((queda, 0.2, 0.15), (0, 0.03, 0.01))):
            firme = np.diag([0, 0, 1 / (folga * queda), dura / (freio * queda)])[2:]
            x.append(np.linalg.lstsq(np.vstack([B(s) / incerto[eixo], firme]), np.concatenate([lugares[i:j + 1, eixo] / incerto[eixo], [curva / (folga * queda), 0]]), rcond=None)[0])
        x = np.stack(x, 1)
        fora = lambda k: float(np.hypot(*(((B(quando[k:k + 1] - quando[i]) @ x)[0] - lugares[k]) / incerto)))
        desvio = np.hypot(*((B(s) @ x - lugares[i:j + 1]) / incerto).T)
        return x, fora, np.sqrt((desvio ** 2).mean()) < 1.5 and desvio.max() < 4

    # a primeira que serve: o lançamento vem antes de tudo, e um voo comprido no meio da troca de bola fica para trás
    for i in range(len(quadros)):
        j = next((j for j in range(i, len(quadros)) if quando[j] - quando[i] >= LANCE), None)
        if j is None:
            return None
        if j - i + 1 < 0.5 * LANCE * fps or np.diff(quando[i:j + 1]).max() > 0.15 or not caminho(i, j)[2]:
            continue
        while j + 1 < len(quadros) and quando[j + 1] - quando[j] <= 0.15 and caminho(i, j + 1)[2]:
            j += 1
        x, dura = caminho(i, j)[0], quando[j] - quando[i]
        anda, sobe = x[1] * dura + x[2] * dura ** 2 + x[3] * dura ** 3, -float(x[1, 0]) / queda / 2
        # solta e rebatida quase no mesmo lugar, sem atravessar a mesa, e com o alto do voo dentro dele
        if np.hypot(*anda) < 0.75 * metro and 0.1 * dura < sobe < 1.1 * dura:
            break
    else:
        return None
    # o fim exato: com o caminho medido sem o finzinho, até onde a bola ainda está nele
    k = max((k for k in range(i, j + 1) if quando[k] <= quando[j] - 0.1), default=j)
    fora = caminho(i, k)[1]
    while (nela := [n for n in range(k + 1, min(k + 4, len(quadros))) if quando[n] - quando[k] <= 0.25 and fora(n) < 2.5]):      # um quadro repetido no meio não acaba com ele
        k = nela[0]
    return quadros[k], quadros[k + 1] if k + 1 < len(quadros) else quadros[k] + 1, dura


def do_lancamento_em_diante(camera, pos, fps, corrente, sigma, segundo):
    """A bola na mão e a jogada para o alto também parecem quicar. Tira da `corrente` o que veio antes da raquetada do saque e devolve
    (corrente, quadro da raquetada ou None se o lançamento não foi visto)."""
    de, ate = corrente[0]["quadro"] - 1.6 * fps, corrente[min(3, len(corrente) - 1)]["quadro"]
    lance = achar_lancamento(camera, pos, fps, de, ate, sigma, segundo)
    # a mão que balança a bola antes de sacar também engana: se nada quicou logo depois, o lançamento de verdade ainda vem
    while lance and not any(0.03 * fps < q["quadro"] - lance[0] <= 0.45 * fps for q in corrente):
        lance = achar_lancamento(camera, pos, fps, lance[1], ate, sigma, segundo)
    if not lance:
        return corrente, None
    # um quique com a bola ainda no caminho do lançamento nunca existiu
    resto = [q for q in corrente if q["quadro"] > lance[0] + 0.03 * fps]
    if len(resto) < 2 or resto[0]["lado"] == resto[1]["lado"] or resto[0]["quadro"] - lance[0] > 0.45 * fps:
        return corrente, None
    if len(resto) < len(corrente):
        if lance[2] < LANCE_CERTO:                         # curto demais para desmentir um quique
            return corrente, None
        resto = [{**resto[0], "como": "comeco", "chega": False}, {**resto[1], "como": "saque"}, *resto[2:]]
    elif corrente[0]["chega"]:                             # o primeiro quique já é o do outro lado: o de quem sacou não foi visto
        return corrente, None
    return resto, float(min((lance[0] + min(lance[1], lance[0] + 0.25 * fps)) / 2, resto[0]["quadro"] - 0.04 * fps))


def quique_escondido(camera, pos, fps, a, b, sigma):
    """Entre `a` e `b`, dois quiques seguidos do mesmo lado, houve um que ninguém viu no outro. Procura o lugar mais provável
    olhando só para a bola que chegava ou só para a que saía."""
    lado, melhor = 1 - a["lado"], None
    for c in np.arange(a["quadro"] + 0.25 * fps, b["quadro"] - 0.25 * fps + 1e-6, max(0.5, 0.02 * fps)):
        antes = [f for f in range(int(c - 0.25 * fps), int(np.ceil(c))) if f in pos and f < c and f > a["quadro"] + 0.1 * fps]
        depois = [f for f in range(int(c) + 1, int(c + 0.17 * fps) + 1) if f in pos]
        for grupo in (antes, antes + depois, depois):
            if len(grupo) < 2:
                continue
            erro, v = voo(camera, grupo, pos, fps, c, sigma, True)
            x, y = float(v[0]), float(v[1])
            if not ((-0.05 < x < COMP / 2 if lado == 0 else COMP / 2 < x < COMP + 0.05) and -0.05 < y < LARG + 0.05 and (v[2] < 0) == (lado == 0)):
                continue
            saldo = 6 * len(grupo) - erro
            if melhor is None or saldo > melhor[0]:
                melhor = saldo, {"quadro": float(c), "x": x, "y": y, "antes": v[2:5], "depois": v[5:8], "lado": lado, "chega": True,
                                 "nota": 0.3, "como": "troca", "escondido": True}
    return melhor[1] if melhor else None


def parou_na_rede(camera, pos, vistos, fps, h, batida, v, sigma):
    """Depois do golpe em `h`, a bola vinha num voo e de repente saiu dele junto à rede?"""
    for n in range(2, min(len(vistos) - 1, round(0.6 * fps))):
        _, va, ef = arco(camera, pos, vistos[:n], fps, h, batida, v, SOLTO, sigma)
        X = onde_esta(batida, va, ef, (np.float64(vistos[n:n + 2]) - h) / fps)
        if (np.hypot(*(camera.ver(X) - np.float64([pos[f] for f in vistos[n:n + 2]])).T) > (7 * sigma, 9 * sigma)).all():
            return abs(X[0, 0] - COMP / 2) < 0.45 and X[0, 2] < 0.5
    return False


PERTO_DA_REDE, FREOU = 0.8, 0.35           # metros até a rede, e quanto da velocidade sobra. Num quique de verdade sobrou sempre mais de 0,4


def freada(camera, pos, fps, batida, q):
    """Quanto da velocidade ao longo da mesa sobrou no último quique, de 0 a 1 ou mais; negativo se a bola voltou. A mesa quase não segura a
    bola; a rede segura. None se não deu para ver a bola vindo do outro lado e saindo dali."""
    para_la, centro = 1 if q["lado"] == 1 else -1, camera.lugar

    def andou(quadros):
        raios = np.column_stack([np.float64([pos[f] for f in quadros]), np.ones(len(quadros))]) @ np.linalg.inv(camera.K).T @ camera.R
        return (centro[0] + raios[:, 0] / raios[:, 1] * (q["y"] - centro[1]) - COMP / 2) * para_la      # no plano em que a bola voava, ao longo da mesa

    antes = [f for f in range(int(np.ceil(max(batida, q["quadro"] - 0.2 * fps))), int(q["quadro"])) if f in pos]
    depois = [f for f in range(int(np.ceil(q["quadro"])), int(q["quadro"] + 0.1 * fps) + 1) if f in pos]
    if len(antes) < 3 or len(depois) < 3:
        return None
    x = andou(antes)
    vinha, saiu = np.polyfit(antes, x, 1)[0], np.polyfit(depois, andou(depois), 1)[0]
    return float(saiu / vinha) if x[0] < 0.1 and vinha > 0 else None


def fim_do_ponto(camera, pos, fps, q, limite, sigma):
    """O que aconteceu depois do último quique. Quem perdeu é quem estava desse lado: se a devolução
    dele tivesse caído na mesa, haveria mais um quique. Devolve (quadro do golpe ou None, como terminou, certeza)."""
    vistos = [f for f in range(int(np.ceil(q["quadro"])), int(min(limite, q["quadro"] + 1.3 * fps)) + 1) if f in pos]
    vistos = [f for i, f in enumerate(vistos) if i == 0 or f - vistos[i - 1] <= 0.35 * fps or all(b - a <= 0.35 * fps for a, b in zip(vistos[:i], vistos[1:i + 1]))]
    if len(vistos) < 3:
        return None, None, 0.3                      # a bola sumiu logo: não dá para saber como acabou
    p0, volta = do_quique(q), 1 if q["lado"] == 0 else -1
    perto = [f for f in vistos if f <= q["quadro"] + 0.6 * fps]
    sem_golpe = saindo(camera, pos, perto, fps, q, sigma)[0]

    def separar(h):
        antes = [f for f in vistos if f <= h]
        erro, v, ef = saindo(camera, pos, antes, fps, q, sigma)
        s = (h - q["quadro"]) / fps
        batida = onde_esta(p0, v, ef, s)[0]
        depois = [f for f in vistos if h < f <= h + 0.3 * fps]
        erro2, v2, ef2 = arco(camera, pos, depois, fps, h, batida, [volta * 5, 0, 1], SOLTO, sigma)
        return erro + erro2 + sum(16 for f in perto if f > h + 0.3 * fps), batida, v2, ef2, depois

    fim = min(vistos[-1] - 1, q["quadro"] + 0.9 * fps)
    ini = q["quadro"] + 0.04 * fps
    if fim <= ini:
        return None, None, 0.3
    h = melhor_instante(lambda h: separar(h)[0], ini, fim, fps)
    erro, batida, v, ef, depois = separar(h)
    if len(depois) < 2 or sem_golpe - erro < 15 or v[0] * volta < 0.5:
        return None, "nao_alcancou", 0.8 if sem_golpe < 3 * len(perto) else 0.5
    if parou_na_rede(camera, pos, [f for f in vistos if f > h], fps, h, batida, v, sigma):
        return h, "rede", 0.85
    s = np.arange(0, 2.5, 0.01)
    # a devolução: passa pela rede? cai onde? Refaz a conta com toda a bola vista até a hora em que ela chegaria embaixo
    for _ in range(3):
        X = onde_esta(batida, v, ef, s)
        desce = np.nonzero((X[:, 2] < RAIO) & (s > 0.05))[0]
        ate = h + (s[desce[0]] if len(desce) else 1.0) * fps
        _, v, ef = arco(camera, pos, [f for f in vistos if h < f <= max(ate, h + 0.12 * fps)], fps, h, batida, [volta * 5, 0, 1], SOLTO, sigma)
    X = onde_esta(batida, v, ef, s)
    na_rede = np.argmax((X[:, 0] - COMP / 2) * volta > 0) if ((X[:, 0] - COMP / 2) * volta > 0).any() else None
    if na_rede is not None and X[na_rede, 2] < 0.13:
        return h, "rede", 0.8 if X[na_rede, 2] < 0.05 else 0.6
    desce = np.nonzero((X[:, 2] < RAIO) & (s > 0.05))[0]
    if len(desce):
        x, y = X[desce[0], :2]
        no_outro_lado = (x - COMP / 2) * volta > 0.1 and -0.03 < x < COMP + 0.03 and -0.03 < y < LARG + 0.03
        if no_outro_lado:
            return h, "fora", 0.5                          # pela conta cairia na mesa, mas quase todo quique é visto: deve ter passado raspando
        borda = max(-x, x - COMP, -y, y - LARG)
        if (x - COMP / 2) * volta <= 0:
            return h, "rede" if X[:desce[0], 2].max() < 0.5 else "fora", 0.6         # nem chegou do outro lado
        return h, "fora", 0.8 if borda > 0.25 else 0.5
    return h, "fora", 0.5


def vista_do_jogador(camera, q):
    """O quique visto por quem joga daquele lado: u vai de 0 (esquerda dele) a 1 (direita); v, de 0 (rede) a 1 (fundo)."""
    if q["x"] is None:
        return {"u": None, "v": None}
    esquerda = np.clip(q["y"] / LARG, 0, 1)                # y = 0 é a esquerda de quem está no lado 0?
    if np.linalg.det(camera.R) > 0:                        # não: nesta vista a largura foi contada ao contrário
        esquerda = 1 - esquerda
    return {"u": round(float(esquerda if q["lado"] == 0 else 1 - esquerda), 3),
            "v": round(float(np.clip(abs(q["x"] - COMP / 2) / (COMP / 2), 0, 1)), 3)}


def achar_pontos(candidatas, camera, fps, cortes=(), tempos=()):
    """Tudo junto. Devolve (posições escolhidas, pontos). Lado 0 é a ponta da mesa em x = 0 (perto da câmera, ou à esquerda).
    Cada ponto: ini, fim, saca, batidas [[quadro, lado]], quiques [{quadro, x, y, u, v, lado, visto}], perdeu, como, certeza."""
    pos = escolher(candidatas, camera, fps, cortes)
    sigma = 0.8 * camera.largura / 512
    segundo = lambda f: np.interp(f, np.arange(len(tempos)), tempos) if len(tempos) > max(pos, default=0) else f / fps
    pontos, correntes = [], ligar(notas_de_quique(pos, camera, fps), pos, fps, cortes)
    correntes = [c for c in correntes if len(c) >= 3 or any(q["como"] == "saque" for q in c)]
    for n, corrente in enumerate(correntes):
        corrente, raquetada = do_lancamento_em_diante(camera, pos, fps, corrente, sigma, segundo)
        correntes[n], quiques, batidas = corrente, [], []
        for q in corrente:
            if q["como"] == "escondido":
                achado = quique_escondido(camera, pos, fps, quiques[-1], q, sigma)
                meio = achado or {"quadro": (quiques[-1]["quadro"] + q["quadro"]) / 2, "x": None, "y": None, "lado": 1 - q["lado"], "escondido": True}
                if achado:
                    batidas += [[achar_golpe(camera, pos, fps, quiques[-1], achado, sigma), quiques[-1]["lado"]],
                                [achar_golpe(camera, pos, fps, achado, q, sigma), achado["lado"]]]
                else:
                    batidas += [[(quiques[-1]["quadro"] * 3 + q["quadro"]) / 4, q["lado"]], [(quiques[-1]["quadro"] + q["quadro"] * 3) / 4, 1 - q["lado"]]]
                quiques.append(meio)
            elif q["como"] == "troca":
                batidas.append([achar_golpe(camera, pos, fps, quiques[-1], q, sigma), quiques[-1]["lado"]])
            elif q["como"] == "comeco" and not q["chega"]:
                batidas.append([max(achar_saque(camera, pos, fps, q, sigma), raquetada or 0.0), q["lado"]])
            quiques.append(q)
        # o último "quique" perto da rede pode ser só a bola que bateu nela e caiu
        bateu_na_rede = False
        if len(quiques) > 1 and corrente[-1]["como"] == "troca" and abs(quiques[-1]["x"] - COMP / 2) < PERTO_DA_REDE:
            meio = [f for f in range(int(batidas[-1][0]) + 2, int(quiques[-1]["quadro"])) if f in pos]
            if abs(quiques[-1]["x"] - COMP / 2) < 0.6 and len(meio) >= 3 and chegando(camera, pos, meio, fps, quiques[-1], sigma)[0] > 5 * len(meio):
                bateu_na_rede = True
            # ou a bola parou ali de repente: a mesa deixa seguir em frente, a rede não
            sobrou = freada(camera, pos, fps, batidas[-1][0], quiques[-1])
            bateu_na_rede = bateu_na_rede or sobrou is not None and sobrou < FREOU
            if bateu_na_rede:
                quiques.pop()
        saque_visto = not corrente[0]["chega"]
        if not saque_visto:                                # o começo não foi visto: quem bateu a primeira bola vista foi o outro lado
            batidas.insert(0, [max(0.0, quiques[0]["quadro"] - 0.3 * fps), 1 - quiques[0]["lado"]])
        ultimo = quiques[-1]
        limite = correntes[n + 1][0]["quadro"] - 0.5 * fps if n + 1 < len(correntes) else np.inf
        limite = min([limite] + [c - 1 for c in cortes if c > ultimo["quadro"]])
        golpe, como, certeza = (None, "rede", 0.7) if bateu_na_rede else fim_do_ponto(camera, pos, fps, ultimo, limite, sigma)
        if golpe is not None:
            batidas.append([golpe, ultimo["lado"]])
        nota = float(np.clip(ultimo["nota"], 0, 1))
        vistos = [f for f in pos if ultimo["quadro"] <= f <= min(limite, ultimo["quadro"] + 0.6 * fps)]
        pontos.append({"ini": max(0, round(batidas[0][0])), "fim": round(max([ultimo["quadro"], *vistos])),
                       "saca": corrente[0]["lado"] if saque_visto else None,
                       "batidas": [[round(b), l] for b, l in batidas],
                       "quiques": [{"quadro": round(q["quadro"]), "x": q["x"], "y": q["y"], "lado": q["lado"], "visto": not q.get("escondido"),
                                    **vista_do_jogador(camera, q)} for q in quiques],
                       "perdeu": ultimo["lado"], "como": como, "certeza": round(certeza * (0.5 + 0.5 * nota), 2)})
    return pos, pontos


DEVOLVIDA, DEVAGAR = 6.0, 0.57     # segundos: até o saque seguinte, e da batida ao segundo quique. Medidos num jogo com a placa do juiz à vista


def pontos_do_jogo(candidatas, camera, fps, cortes=(), tempos=(), marcar=None):
    """Os pontos de achar_pontos, sem o que não foi ponto."""
    pos, pontos = achar_e_julgar(candidatas, camera, fps, cortes, tempos, marcar)
    return pos, [p for p in pontos if not p["descarte"]]


def achar_e_julgar(candidatas, camera, fps, cortes=(), tempos=(), marcar=None):
    """Todos os trechos achados, cada um com "descarte": vazio se foi ponto; senão, por que não foi. `marcar`: põe em cada trecho se os dois já
    trocaram de lado (trocas.py), que a ordem dos saques precisa saber."""
    pos, pontos = achar_pontos(candidatas, camera, fps, cortes, tempos)
    if marcar:
        marcar(pontos)
    return pos, julgar(pontos, fps, lambda f: np.interp(f, np.arange(len(tempos)), tempos) if len(tempos) else f / fps, cortes)


def julgar(pontos, fps, segundo, cortes=()):
    """Entre um ponto e outro a bola também anda: alguém a quica antes de sacar, ou a manda de volta a quem vai sacar. E um vídeo editado pode
    passar o mesmo rali duas vezes. Quem desempata é a ordem dos saques na partida inteira (regras.py); se nela não dá para confiar, fica a regra
    antiga, da bola lenta. Um rali de verdade, com três toques ou mais, nunca sai por causa da ordem: a pessoa é que decide."""
    for p, seguinte in zip(pontos, pontos[1:] + [None]):
        p["descarte"] = "quicada" if so_quicando(p) else "repetido" if seguinte and iguais(p, seguinte, fps) >= REPETIDOS else ""
        p.pop("devolvida", None)
    restam = [p for p in pontos if not p["descarte"]]
    for p in devolvidas(restam, segundo, cortes):
        p["devolvida"] = True
    ordem = regras.ler(restam)
    parte, quantos = regras.confianca(restam, ordem)
    confio = parte >= regras.CONFIAVEL and quantos >= regras.MINIMO
    for p, o in zip(restam, ordem):
        tirar = not o["ponto"] and o["folga"] >= FOLGA if confio else p.get("devolvida")
        if tirar and regras.poucos_toques(p):              # no empate o trecho fica: perder um ponto é pior do que sobrar um, e a revisão mostra a dúvida
            p["descarte"] = "devolvida"
    return pontos


FOLGA = 1.0                                                # quanto a mais precisa custar a explicação contrária para um trecho sair
REPETIDOS = 4                                              # tantos quiques seguidos no mesmo lugar e no mesmo compasso não acontecem duas vezes


def so_quicando(p):
    """Todos os quiques vistos são do mesmo lado: é alguém batendo a bola na mesa antes de sacar."""
    vistos = [q["lado"] for q in p["quiques"] if q["visto"]]
    return len(vistos) >= 2 and len(set(vistos)) == 1


def iguais(a, b, fps):
    """Quantos quiques seguidos os dois trechos têm em comum: mesmo lado, a menos de 15 cm e com o mesmo tempo entre eles."""
    qa, qb = ([q for q in p["quiques"] if q["x"] is not None] for p in (a, b))
    melhor = 0
    for i in range(len(qa)):
        for j in range(len(qb)):
            k = 0
            while (i + k < len(qa) and j + k < len(qb) and qa[i + k]["lado"] == qb[j + k]["lado"] and np.hypot(qa[i + k]["x"] - qb[j + k]["x"], qa[i + k]["y"] - qb[j + k]["y"]) < 0.15
                   and abs(qa[i + k]["quadro"] - qa[i]["quadro"] - qb[j + k]["quadro"] + qb[j]["quadro"]) <= 0.07 * fps * max(1, k)):
                k += 1
            melhor = max(melhor, k)
    return melhor


def devolvidas(pontos, segundo, cortes=()):
    """Os trechos com jeito de bola mandada por cima da mesa para quem vai sacar: poucos toques, bola lenta, e logo depois saca quem estava do
    lado para onde ela foi. Se a câmera cortou no meio, não se sabe quanto tempo passou: não conta."""
    def devolvida(p, seguinte):
        return (p["saca"] is not None and seguinte["saca"] is not None and p["saca"] != seguinte["saca"] and len(p["batidas"]) <= 2 and 2 <= len(p["quiques"]) <= 3
                and segundo(p["quiques"][1]["quadro"]) - segundo(p["batidas"][0][0]) >= DEVAGAR
                and segundo(seguinte["ini"]) - segundo(p["fim"]) <= DEVOLVIDA and not any(p["ini"] < c <= seguinte["fim"] for c in cortes))
    return [p for p, seguinte in zip(pontos, pontos[1:]) if devolvida(p, seguinte)]


def desatualizados(caminho):
    """Os pontos deste arquivo foram separados por uma versão antiga da conta?"""
    with open(caminho) as f:
        return json.load(f).get("versao", 1) < VERSAO


def main():
    """Na pasta do vídeo: lê bola.json e mesa.json e grava pontos.json."""
    with open("bola.json") as f:
        bola = json.load(f)
    with open("mesa.json") as f:
        mesa = json.load(f)
    cortes, tempos = [], []
    if os.path.isfile("clip.json"):
        with open("clip.json") as f:
            clipe = json.load(f)
        cortes, tempos = clipe.get("cortes", []), clipe.get("tempos") or []
    cap = cv2.VideoCapture("clip.mp4")
    fps, largura, altura = cap.get(cv2.CAP_PROP_FPS) or 30, int(cap.get(3)), int(cap.get(4))
    camera = Camera(mesa["pontos"], largura, altura)
    pos, pontos = achar_e_julgar({int(k): v for k, v in bola["candidatas"].items()}, camera, fps, cortes, tempos, trocas.marcar)
    descartados = [p for p in pontos if p["descarte"]]
    pontos = [p for p in pontos if not p["descarte"]]
    with open("pontos.json.part", "w") as f:
        json.dump({"versao": VERSAO, "fps": fps, "posicoes": pos, "pontos": pontos, "descartados": descartados}, f)
    os.replace("pontos.json.part", "pontos.json")
    print(f"{len(pontos)} ponto(s) encontrado(s); {len(descartados)} trecho(s) sem jeito de ponto.")
    if os.path.isfile("jogadores.json"):
        try:
            movimento.gravar()
        except Exception as e:                             # é experimental: se falhar, os pontos continuam valendo
            print(f"Sem o movimento dos jogadores ({type(e).__name__}: {e})")


if __name__ == "__main__":
    main()
