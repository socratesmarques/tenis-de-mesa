"""A velocidade da bola na saída da raquete, em km/h, medida pelo voo dela até o quique. A câmera em metros (trajeto.py) diz de onde
ela saiu, onde caiu e em quanto tempo. Junto com cada número vai a margem de erro: sem uma boa medida, não há número."""
import numpy as np

from pontos import ARRASTO, G, RAIO
from trajeto import COMP, LARG

PASSOS = 16
MARGEM, FIRME = 0.18, 0.10                # até quanto do valor pode ser erro para ele aparecer, e para aparecer sem arredondar
ESTRANHO = 4.0                            # quadros que discordam tanto do voo: a bola seguida não era essa
MAIS_RAPIDA = 130                         # km/h: acima disto é erro de conta, não raquetada
ATRAS = 0.4                               # a que distância da mesa se costuma bater, em metros
MEXE = np.float64([1e-3, 1e-3, 1e-2, 1e-2, 1e-2, 1e-2, 1e-4])
PASSO_MAIOR = np.float64([0.3, 0.3, 8, 4, 4, 6, 0.05])


def voar(x, tempos):
    """O voo que toca a mesa no quique, com a gravidade, o ar e o efeito, até o primeiro dos `tempos`, para trás ou para a frente.
    `x`: uma tentativa por linha (x, y, vx, vy, vz, efeito, instante do quique). Devolve (lugares, velocidade no primeiro tempo)."""
    p, v = np.column_stack([x[:, :2], np.full(len(x), RAIO)]), x[:, 2:5]
    dt = ((tempos[0] - x[:, 6]) / PASSOS)[:, None]
    cai = np.zeros_like(p)
    cai[:, 2] = x[:, 5] - G
    freia = lambda v: cai - ARRASTO * np.linalg.norm(v, axis=1, keepdims=True) * v
    ps, vs = [p], [v]
    for _ in range(PASSOS):
        meio = v + freia(v) * dt / 2
        p, v = p + meio * dt, v + freia(meio) * dt
        ps.append(p)
        vs.append(v)
    ps, vs = np.stack(ps, 1), np.stack(vs, 1)
    k = np.clip((tempos[None] - x[:, 6:7]) / dt, -1, PASSOS)            # em que passo cai cada tempo
    i = np.clip(np.floor(k).astype(int), 0, PASSOS - 1)
    t, linha, d = (k - i)[..., None], np.arange(len(x))[:, None], dt[..., None]
    a, b = ps[linha, i], ps[linha, i + 1]
    return a * (1 + 2 * t) * (1 - t) ** 2 + b * t * t * (3 - 2 * t) + d * t * (1 - t) * ((1 - t) * vs[linha, i] - t * vs[linha, i + 1]), v


def ajustar(camera, uv, tempos, sigma, esperado, solto, lugar=None, folga=None):
    """O voo que melhor passa pela bola vista. `esperado` e `solto`: o que se espera de cada incógnita e quanto ela pode fugir disso;
    `lugar` e `folga` (3 x 3): o mesmo para onde a bola está no primeiro tempo. Devolve (lugar e velocidade no primeiro tempo, a incerteza
    dos dois (6 x 6), quanto os quadros discordam do voo: perto de 1 é o normal)."""
    peso, x = np.ones(len(uv)), np.float64(esperado)
    pesar = np.linalg.inv(np.linalg.cholesky(folga)).T if folga is not None else None

    def desvios(x):
        p, v = voar(x, tempos)
        r = (camera.ver(p[:, 1:].reshape(-1, 3)).reshape(len(x), -1, 2) - uv) / sigma
        partes = [(r * peso[:, None]).reshape(len(x), -1), (x - esperado) / solto]
        return np.concatenate(partes + ([(p[:, 0] - lugar) @ pesar] if lugar is not None else []), 1), r[0], np.column_stack([p[:, 0], v])

    for volta in range(7):
        d, r, fim = desvios(np.vstack([x, x + np.diag(MEXE)]))
        J = ((d[1:] - d[0]) / MEXE[:, None]).T
        if volta < 6:
            x = x + np.clip(np.linalg.solve(J.T @ J, -J.T @ d[0]), -PASSO_MAIOR, PASSO_MAIOR)
            peso = np.sqrt(np.minimum(1, 2 / np.maximum(np.hypot(*r.T), 1e-6)))
    sobra, muda = float(np.minimum((r ** 2).sum(1), 16).mean() / 2) if len(uv) else 1.0, ((fim[1:] - fim[0]) / MEXE[:, None]).T
    return fim[0], muda @ np.linalg.inv(J.T @ J) @ muda.T * max(1.0, sobra), sobra


def medir(camera, pos, segundo, de, quique, sigma, antes=None, saque=False):
    """(km/h, margem, sobra, quadros) da bola que saiu no quadro `de` e caiu em `quique` {quadro, x, y, lado}, ou None. `antes`: o quique de onde ela
    vinha, do lado de quem bateu; no `saque`, é dele que ela sai. `segundo`: quando cada quadro foi filmado (numa gravação de
    tela eles não vêm num passo só)."""
    para, meio_quadro = 1 if quique["lado"] else -1, lambda q: 0.5 * float(segundo(q["quadro"] + 0.5) - segundo(q["quadro"] - 0.5))
    entre = lambda a, b: [f for f in range(int(a), int(np.ceil(b))) if f in pos and a + 0.3 < f < b - 0.2]
    lugar, folga = np.float64([COMP / 2 - para * (COMP / 2 + ATRAS), LARG / 2, 0.2]), np.diag([0.5, 0.8, 0.25]) ** 2
    if antes and saque:
        de, lugar, folga = antes["quadro"], np.float64([antes["x"], antes["y"], RAIO]), np.diag([0.1, 0.1, 0.03]) ** 2
    elif antes:                                            # onde ela estava na raquetada: o voo que saiu do quique anterior leva até lá
        quadros = entre(antes["quadro"], de)
        dura = float(segundo(de) - segundo(antes["quadro"]))
        if dura > 0.03:
            tempos = np.concatenate([[dura], segundo(np.float64(quadros)) - segundo(antes["quadro"])])
            aqui, incerto, _ = ajustar(camera, np.float64([pos[f] for f in quadros]).reshape(-1, 2), tempos, sigma, [antes["x"], antes["y"], -para * 4.5, 0, 2.2, 0, 0],
                                       np.float64([0.08, 0.08, 3.5, 2.5, 1.2, 4.0, meio_quadro(antes)]))
            lugar, folga = aqui[:3], incerto[:3, :3] + np.diag([0.1, 0.1, 0.1]) ** 2
    quadros, dura = entre(de, quique["quadro"]), float(segundo(quique["quadro"]) - segundo(de))
    if len(quadros) < 4 or not 0.08 < dura < 1.2:
        return None
    tempos = np.concatenate([[0.0], segundo(np.float64(quadros)) - segundo(de)])
    esperado = np.float64([quique["x"], quique["y"], (quique["x"] - lugar[0]) / dura * 0.85, 0, -2.5, 0, dura])
    fim, incerto, sobra = ajustar(camera, np.float64([pos[f] for f in quadros]), tempos, sigma, esperado, np.float64([0.08, 0.08, 12, 3, 1.5, 5, meio_quadro(quique)]),
                                  lugar, folga)
    rapidez = float(np.linalg.norm(fim[3:]))
    rumo = fim[3:] / rapidez
    return rapidez * 3.6, float(np.sqrt(rumo @ incerto[3:, 3:] @ rumo)) * 3.6, sobra, len(quadros)


def dos_golpes(camera, pos, segundo, fps, batidas, quiques):
    """Uma medida para cada golpe do ponto, ou None. `batidas`: [(quadro, ponta)]; `quiques`: [(quadro, x, y)], em metros.
    Devolve [{"kmh", "margem"}]: com margem grande o número vem arredondado de 5 em 5, para não parecer mais certo do que é."""
    quiques = [{"quadro": q, "x": x, "y": y, "lado": int(x >= COMP / 2)} for q, x, y in sorted(quiques)]
    saida = []
    for i, (f, ponta) in enumerate(batidas):
        ate = batidas[i + 1][0] if i + 1 < len(batidas) else np.inf
        caiu = next((q for q in quiques if f < q["quadro"] <= ate and q["lado"] != ponta), None)
        no_meu = [q for q in quiques if q["lado"] == ponta and (f < q["quadro"] < caiu["quadro"] if i == 0 else f - 1.2 * fps < q["quadro"] < f)] if caiu else []
        m = medir(camera, pos, segundo, f, caiu, 0.8 * camera.largura / 512, no_meu[-1] if no_meu else None, i == 0 and bool(no_meu)) if caiu else None
        if not m or m[1] > MARGEM * m[0] or m[2] > ESTRANHO or m[0] > MAIS_RAPIDA:
            saida.append(None)
        else:
            saida.append({"kmh": round(m[0]) if m[1] <= FIRME * m[0] else 5 * round(m[0] / 5), "margem": round(m[1], 1)})
    return saida
