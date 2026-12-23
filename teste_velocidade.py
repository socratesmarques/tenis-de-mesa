"""Confere a velocidade da bola em partidas inventadas em 3D (partida_falsa.py), em que a verdadeira é conhecida.
Uso: python teste_velocidade.py"""
import unittest
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import partida_falsa
from pontos import achar_pontos
from velocidade import dos_golpes


def com_velocidades(semente, vista, pontos, fps):
    """A partida e a velocidade de verdade, em km/h, logo depois de cada golpe; no saque, logo depois do primeiro quique."""
    rapidez, original = [], partida_falsa.um_ponto

    def um_ponto(sorte, saca):
        saida = original(sorte, saca)
        caminho, golpes, quiques = np.float64(saida[0]), saida[1], saida[2]
        em = lambda t: float(np.linalg.norm(caminho[round(t / partida_falsa.DT) + 2] - caminho[round(t / partida_falsa.DT) + 1]) / partida_falsa.DT * 3.6)
        rapidez.append([em(quiques[0][0])] + [em(t) for t, _ in golpes[1:]])
        return saida

    partida_falsa.um_ponto = um_ponto
    try:
        camera, manchas, verdade, _ = partida_falsa.partida(semente, vista, pontos, fps)
    finally:
        partida_falsa.um_ponto = original
    return camera, manchas, verdade, rapidez


def medir(camera, pos, ponto, fps, segundo=None):
    return dos_golpes(camera, pos, segundo or (lambda f: np.float64(f) / fps), fps, ponto["batidas"], [(q["quadro"], q["x"], q["y"]) for q in ponto["quiques"] if q["x"] is not None])


def simular(caso):
    """[(verdadeira, medida ou None)] de cada golpe achado."""
    vista, fps, semente = caso
    camera, manchas, verdade, rapidez = com_velocidades(semente, vista, 5, fps)
    pos, pontos = achar_pontos(manchas, camera, fps)
    saida = []
    for p in pontos:
        for (f, lado), m in zip(p["batidas"], medir(camera, pos, p, fps)):
            certa = [r for v, rs in zip(verdade, rapidez) for (g, l), r in zip(v["golpes"], rs) if l == lado and abs(g - f) < 0.12 * fps]
            if certa and f != p["batidas"][-1][0]:
                saida.append((certa[0], m and m["kmh"], m and m["margem"]))
    return saida


class Velocidade(unittest.TestCase):
    def test_perto_da_verdadeira_ou_sem_numero(self):
        with ProcessPoolExecutor(4) as varios:
            tudo = [x for r in varios.map(simular, [("diagonal", 30, 21), ("fundo", 30, 22), ("alta", 60, 23), ("lado", 24, 24)]) for x in r]
        ditas = [(certa, m) for certa, m, _ in tudo if m]
        erro = np.array([abs(m - certa) / certa for certa, m in ditas])
        print(f"\nvelocidade: {len(ditas)} de {len(tudo)} golpes com número, erro do meio {np.median(erro):.1%}, 9 em cada 10 abaixo de {np.percentile(erro, 90):.1%}")
        self.assertGreater(len(ditas), 0.6 * len(tudo))
        self.assertLess(np.median(erro), 0.07)
        self.assertLess(np.percentile(erro, 90), 0.2)
        self.assertTrue(all(margem <= 0.2 * m for _, m, margem in tudo if m))

    def test_vale_o_instante_em_que_cada_quadro_foi_filmado(self):
        """Numa gravação de tela os quadros vêm em passos desiguais: contar só os quadros daria outro número."""
        camera, manchas, *_ = com_velocidades(21, "lado", 2, 60)
        pos, pontos = achar_pontos(manchas, camera, 60)
        ponto = max(pontos, key=lambda p: len(p["batidas"]))
        certas = medir(camera, pos, ponto, 60)
        ficam = sorted(f for f in pos if f % 5 not in (1, 2))                # some com dois em cada cinco
        novo = {f: i for i, f in enumerate(range(0, max(pos) + 1)) if f % 5 not in (1, 2)}
        novo = {f: i for i, f in enumerate(sorted(novo))}
        tempos = np.array(sorted(novo)) / 60
        perto = lambda f: float(np.interp(f, sorted(novo), range(len(novo))))
        trocado = {"batidas": [(perto(f), l) for f, l in ponto["batidas"]], "quiques": [{**q, "quadro": perto(q["quadro"])} for q in ponto["quiques"]]}
        ditas = medir(camera, {novo[f]: pos[f] for f in ficam}, trocado, 36, lambda i: np.interp(i, np.arange(len(tempos)), tempos))
        juntas = [(a["kmh"], b["kmh"]) for a, b in zip(certas, ditas) if a and b]
        self.assertTrue(juntas)
        for a, b in juntas:
            self.assertLess(abs(a - b) / a, 0.15, juntas)

    def test_sem_ver_a_bola_nao_ha_numero(self):
        camera, manchas, *_ = com_velocidades(21, "diagonal", 2, 30)
        pos, pontos = achar_pontos(manchas, camera, 30)
        for p in pontos:
            self.assertEqual(medir(camera, {}, p, 30), [None] * len(p["batidas"]))
            self.assertEqual(medir(camera, pos, {**p, "quiques": []}, 30), [None] * len(p["batidas"]))


if __name__ == "__main__":
    unittest.main()
