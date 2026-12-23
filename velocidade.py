"""A velocidade da bola em cada instante do ponto, em km/h, medida pelos voos dela: da raquete ao quique e do quique à raquete. A câmera
em metros (trajeto.py) diz por onde ela passou e em quanto tempo. Junto com cada voo vai a margem de erro."""
from typing import NamedTuple

import numpy as np

from pontos import ARRASTO, G, RAIO
from trajeto import COMP, LARG

PASSOS = 16
MARGEM, FIRME = 0.18, 0.10                # até quanto do valor pode ser erro para um golpe ter número, e para o número sair sem arredondar
NA_MESA = 60 / 3.6                        # m/s: depois de quicar, uma bola mais rápida que isto só vale se já chegou rápida
PERDIDA = 0.45                            # com margem maior que esta o voo não diz nada: o velocímetro passa por cima, de um voo bom ao outro
ESTRANHO = 4.0                            # quadros que discordam tanto do voo: a bola seguida não era essa
DESCE = 0.8                               # segundos que o ponteiro leva até o zero depois que a bola se perde
MAIS_RAPIDA = 130                         # km/h: acima disto é erro de conta, não raquetada
ATRAS = 0.4                               # a que distância da mesa se costuma bater, em metros
MEXE = np.float64([1e-3, 1e-3, 1e-2, 1e-2, 1e-2, 1e-2, 1e-4])
PASSO_MAIOR = np.float64([0.3, 0.3, 8, 4, 4, 6, 0.05])


class Voo(NamedTuple):
    de: float                             # em que quadro começa e em que quadro acaba
    ate: float
    x: np.ndarray                         # onde e com que velocidade a bola estava no quique, o efeito e o instante dele
    origem: float                         # o segundo do vídeo em que o relógio deste voo marca zero
    fim: np.ndarray                       # lugar e velocidade na outra ponta do voo, e a incerteza dos dois
    incerto: np.ndarray
    incerto_x: np.ndarray
    sobra: float                          # quanto os quadros discordam do voo: perto de 1 é o normal
    quadros: int

    def margem(self):
        """Quanto da velocidade pode ser erro, de 0 a 1."""
        rapidez = np.linalg.norm(self.fim[3:])
        rumo = self.fim[3:] / rapidez
        return float(np.sqrt(rumo @ self.incerto[3:, 3:] @ rumo) / rapidez) if rapidez * 3.6 < MAIS_RAPIDA and self.sobra <= ESTRANHO else 9.0

    def rapidez(self, segundos):
        """A velocidade em cada um dos `segundos` do vídeo, em metros por segundo."""
        dt = ((np.atleast_1d(segundos) - self.origem - self.x[6]) / PASSOS)[:, None]
        v, cai = np.repeat(self.x[None, 2:5], len(dt), 0), np.float64([0, 0, self.x[5] - G])
        for _ in range(PASSOS):
            meio = v + (cai - ARRASTO * np.linalg.norm(v, axis=1, keepdims=True) * v) * dt / 2
            v = v + (cai - ARRASTO * np.linalg.norm(meio, axis=1, keepdims=True) * meio) * dt
        return np.linalg.norm(v, axis=1)


def voar(x, tempos):
    """O voo que toca a mesa no quique, com a gravidade, o ar e o efeito, até o primeiro dos `tempos`, para trás ou para a frente.
    `x`: uma tentativa por linha (x, y, vx, vy, vz, efeito, instante). Devolve (lugares, velocidade no primeiro tempo)."""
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
    `lugar` e `folga` (3 x 3): o mesmo para onde a bola está no primeiro tempo. Devolve (x, lugar e velocidade no primeiro
    tempo, a incerteza dos dois (6 x 6), a de x (7 x 7), quanto os quadros discordam do voo: perto de 1 é o normal)."""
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
    incerto = np.linalg.inv(J.T @ J) * max(1.0, sobra)
    return x, fim[0], muda @ incerto @ muda.T, incerto, sobra


class Medidor:
    """Os voos de um ponto. `segundo`: quando cada quadro foi filmado (numa gravação de tela eles não vêm num passo só)."""

    def __init__(self, camera, pos, segundo):
        self.camera, self.pos, self.segundo, self.sigma = camera, pos, lambda f: float(segundo(f)), 0.8 * camera.largura / 512

    def voo(self, de, ate, quique, esperado, solto, lugar=None, folga=None):
        """`quique`: "de" ou "ate", a ponta do voo em que a bola toca a mesa; a outra é o primeiro tempo."""
        quadros = [f for f in range(int(de), int(np.ceil(ate))) if f in self.pos and de + 0.3 < f < ate - 0.2]
        origem, longe = self.segundo(de), self.segundo(ate if quique == "de" else de)
        tempos = np.float64([longe] + [self.segundo(f) for f in quadros]) - origem
        meio_quadro = 0.5 * (self.segundo(ate) - origem) / max(1e-6, ate - de)
        x, fim, incerto, incerto_x, sobra = ajustar(self.camera, np.float64([self.pos[f] for f in quadros]).reshape(-1, 2), tempos, self.sigma, esperado,
                                                    np.float64([*solto, meio_quadro]), lugar, folga)
        return Voo(de, ate, x, origem, fim, incerto, incerto_x, sobra, len(quadros))

    def ate_o_quique(self, de, q, lugar, folga):
        """Da raquetada, ou do quique de antes no saque, ao quique `q`. None se quase não deu para ver a bola."""
        dura = self.segundo(q["quadro"]) - self.segundo(de)
        if not 0.08 < dura < 1.2:
            return None
        v = self.voo(de, q["quadro"], "ate", np.float64([q["x"], q["y"], (q["x"] - lugar[0]) / dura * 0.85, 0, -2.5, 0, dura]), [0.08, 0.08, 12, 3, 1.5, 5], lugar, folga)
        return v if v.quadros >= 4 else None

    def antes_do_quique(self, de, q, saiu):
        """O começo do saque, curto demais para medir sozinho: a bola chegou à mesa com a velocidade de `saiu`, o voo seguinte, e mais o que a mesa tirou."""
        dura = self.segundo(q["quadro"]) - self.segundo(de)
        if dura < 0.03 or saiu is None or saiu.margem() > PERDIDA:
            return None
        v = saiu.fim[3:] / [0.88, 0.9, -0.88]
        return self.voo(de, q["quadro"], "ate", np.float64([q["x"], q["y"], *v, 0, dura]), [0.08, 0.08, *(np.sqrt(np.diag(saiu.incerto)[3:]) + np.abs(v) * [0.12, 0.1, 0.06] + 0.3), 4])

    def depois_do_quique(self, q, ate, chegou, para):
        """Do quique até a raquete, ou até a bola sumir. A mesa devolve perto de 88% da velocidade: `chegou`, o voo de antes, ajuda."""
        esperado, solto = np.float64([-para * 4.5, 0, 2.2]), np.float64([3.5, 2.5, 1.2])
        if chegou is not None and chegou.margem() < PERDIDA:
            esperado, volta = chegou.x[2:5] * [0.88, 0.9, -0.88], np.sqrt(np.diag(chegou.incerto_x)[2:5])
            solto = np.sqrt(volta ** 2 + (np.abs(esperado) * [0.12, 0.1, 0.06] + 0.3) ** 2)
        v = self.voo(q["quadro"], ate, "de", np.float64([q["x"], q["y"], *esperado, 0, 0]), [0.08, 0.08, *solto, 4.0])
        return v if chegou is not None or np.linalg.norm(v.x[2:5]) < NA_MESA else None


def medir_ponto(camera, pos, segundo, fps, batidas, quiques):
    """A velocidade no ponto inteiro. `batidas`: [(quadro, ponta)]; `quiques`: [(quadro, x, y)], em metros. Devolve
    (uma medida por golpe: {"kmh", "margem"} ou None; os voos em ordem). A última bola, que não cai na mesa, fica sem medida: sem o quique
    para marcar o lugar, a conta erra mais da metade."""
    m, golpes, voos, chegada = Medidor(camera, pos, segundo), [], [], None
    quiques = [{"quadro": q, "x": x, "y": y, "lado": int(x >= COMP / 2)} for q, x, y in sorted(quiques)]
    vistos = sorted(pos)
    for i, (f, ponta) in enumerate(batidas):
        para, ate = 1 - 2 * ponta, batidas[i + 1][0] if i + 1 < len(batidas) else np.inf
        lugar, folga = chegada or (np.float64([COMP / 2 - para * (COMP / 2 + ATRAS), LARG / 2, 0.2]), np.diag([0.5, 0.8, 0.25]) ** 2)
        caiu = next((q for q in quiques if f < q["quadro"] <= ate and q["lado"] != ponta), None)
        no_meu = [q for q in quiques if i == 0 and q["lado"] == ponta and f < q["quadro"] < (caiu["quadro"] if caiu else ate)]
        comeco = f
        if no_meu:                                         # saque: primeiro na mesa de quem sacou
            f, lugar, folga = no_meu[-1]["quadro"], np.float64([no_meu[-1]["x"], no_meu[-1]["y"], RAIO]), np.diag([0.1, 0.1, 0.03]) ** 2
        chegada, foi = None, None
        if caiu:
            foi = m.ate_o_quique(f, caiu, lugar, folga)
            if no_meu:
                voos.append(m.antes_do_quique(comeco, no_meu[-1], foi))
            some = min(ate, max((g for g in vistos if caiu["quadro"] < g < caiu["quadro"] + 0.45 * fps), default=caiu["quadro"]))
            voos += [foi, m.depois_do_quique(caiu, some, foi, para)] if some - caiu["quadro"] > 0.03 * fps else [foi]
            if some == ate and voos[-1] is not None and voos[-1] is not foi:
                chegada = voos[-1].fim[:3], voos[-1].incerto[:3, :3] + np.diag([0.1, 0.1, 0.1]) ** 2
        margem, kmh = (foi.margem(), float(np.linalg.norm(foi.fim[3:])) * 3.6) if foi and foi.quadros >= 4 else (9.0, 0)
        golpes.append({"kmh": round(kmh) if margem <= FIRME else 5 * round(kmh / 5), "margem": round(margem * kmh, 1)} if margem <= MARGEM else None)
    return golpes, [v for v in voos if v]


def curva(voos, segundo, fps, ini, fim):
    """O que o velocímetro marca em cada quadro de `ini` a `fim`: (km/h, firme de 0 a 1). Zero antes do saque. Onde nenhum voo foi bem
    medido, vai de um bom ao outro em linha reta, com firmeza zero, e depois do último desce até zero. None se nada foi medido."""
    kmh, firme = np.full(fim - ini + 1, np.nan), np.zeros(fim - ini + 1)
    for v in voos:
        margem = v.margem()
        quais = np.arange(max(ini, int(np.ceil(v.de))), min(fim, int(np.floor(v.ate))) + 1)
        if margem <= PERDIDA and len(quais):
            kmh[quais - ini] = v.rapidez(segundo(quais.astype(float))) * 3.6
            firme[quais - ini] = np.clip((PERDIDA - margem) / (PERDIDA - MARGEM), 0, 1)
    bons = np.flatnonzero(np.isfinite(kmh))
    if not len(bons):
        return None
    quadros, desce = np.arange(len(kmh)), max(1, round(DESCE * fps))
    kmh = np.interp(quadros, bons, kmh[bons])
    kmh[:bons[0]] = 0
    depois = quadros > bons[-1]
    kmh[depois] *= np.clip(1 - (quadros[depois] - bons[-1]) / desce, 0, 1) ** 2
    # o ponteiro não pula: leva um instante para ir de um valor a outro, mas chega ao pico de cada raquetada
    largo = max(1, round(0.08 * fps))
    peso = np.exp(-0.5 * (np.arange(-largo, largo + 1) / max(0.5, 0.035 * fps)) ** 2)
    liso = lambda x: np.convolve(np.pad(x, largo, "edge"), peso / peso.sum(), "valid")
    return np.maximum(kmh, liso(kmh)), liso(firme)
