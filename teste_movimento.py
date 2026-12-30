"""O movimento dos jogadores, com pessoas postas em lugares conhecidos. Uso: python teste_movimento.py"""
import unittest

import numpy as np

from movimento import alisar, angulo, medir
from partida_falsa import CAMERAS, camera
from trajeto import Camera

FPS = 30


class Movimento(unittest.TestCase):
    def filmar(self, vista, caminhos, trocado=()):
        """`caminhos`: por ponto, (dist, larg) por quadro dos dois jogadores. Devolve o que medir() diz, com as caixas que a câmera veria."""
        cantos, larg, alt = camera(vista)[1], 1280, 720
        olho, jogadores, pontos, n0 = Camera(cantos, larg, alt), {}, [], 0
        for k, dois in enumerate(caminhos):
            t = k in trocado
            for quem, caminho in enumerate(dois):
                lado = quem ^ t
                for n, (d, y) in enumerate(caminho):
                    if np.isnan(d):
                        continue
                    chao = (-d if lado == 0 else 2.74 + d, y if lado == 0 else 1.525 - y)
                    (x, y2), (_, y1) = olho.ver([(*chao, -0.76), (*chao, 0.9)])
                    jogadores.setdefault(str(n0 + n), {})[("ESQUERDA", "DIREITA")[lado]] = {"caixa": [x - 40, y1, x + 40, y2]}
            quantos = len(dois[0])
            pontos.append({"ini": n0, "fim": n0 + quantos - 1, "trocado": t, "batidas": [[n0 + b, l] for b, l in ((0, t), (30, 1 - t), (90, t), (120, 1 - t))]})
            n0 += quantos + 60
        return medir(pontos, jogadores, {"pontos": cantos}, FPS, larg, alt)

    def test_lugar_deslocamento_e_troca_de_lado(self):
        parado, anda = [(0.8, 0.7)] * 150, [(1.5, 0.7 + 0.5 * np.sin(n / 12)) for n in range(150)]
        for vista in CAMERAS:
            a, b = self.filmar(vista, [(parado, anda)] * 3, trocado=(1,))
            self.assertAlmostEqual(a["distancia"], 0.8, delta=0.12, msg=vista)
            self.assertAlmostEqual(b["distancia"], 1.5, delta=0.15, msg=vista)
            self.assertLess(a["lateral"], 0.1, vista)
            self.assertAlmostEqual(b["lateral"], 1.0, delta=0.15, msg=vista)
            self.assertEqual((a["presenca"], a["saiu"]), (1.0, 0), vista)

    def test_volta_ao_lugar_depois_de_bater(self):
        def vai(volta):
            return [(0.8, 0.7 + (0.9 * min(n, 15) / 15 if n < 45 else 0.9 * max(0, 60 - n) / 15 if volta else 0.9) if n < 90 else 0.7) for n in range(150)]
        volta, fica = self.filmar("lado", [(vai(True), vai(True))] * 4)[0], self.filmar("lado", [([(0.8, 0.7)] * 150,) * 2] * 4)[0]
        self.assertEqual((volta["saiu"], volta["voltou"]), (4, 4))
        self.assertAlmostEqual(volta["tempo_de_volta"], 1.8, delta=0.25)
        self.assertEqual((fica["saiu"], fica["voltou"], fica["tempo_de_volta"]), (0, 0, None))

    def test_quem_some_da_imagem_nao_vira_numero(self):
        some = [(np.nan, np.nan)] * 150
        a, b = self.filmar("lado", [([(0.8, 0.7)] * 150, some)] * 3)
        self.assertEqual((a["presenca"], b), (1.0, {"presenca": 0.0}))
        metade = [(0.8, 0.7)] * 75 + some[:75]
        self.assertAlmostEqual(self.filmar("lado", [(metade, metade)] * 3)[0]["presenca"], 0.5, delta=0.05)
        self.assertEqual(medir([], {}, {"pontos": camera("lado")[1]}, FPS, 1280, 720), [{"presenca": 0.0}] * 2)

    def test_contas_pequenas(self):
        self.assertAlmostEqual(angulo(np.array([0.0, 1]), np.zeros(2), np.array([1.0, 0])), 90)
        v = np.array([[1.0, 1]] * 4 + [[9.0, 9]] + [[1.0, 1]] * 4)
        self.assertTrue((alisar(v, 5) == 1).all())                                       # um salto de um quadro só é erro da caixa


if __name__ == "__main__":
    unittest.main()
