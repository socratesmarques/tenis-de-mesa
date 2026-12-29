"""A troca de lado pela roupa: acha quando houve e não inventa quando não houve. Uso: python teste_trocas.py"""
import sem_wmi  # noqa: F401  (primeiro de todos)
import json, os, tempfile, unittest
import cv2
import numpy as np
import trocas
from apoio_teste import FFMPEG  # noqa: F401  (o mesmo ambiente dos outros)

RUIDO = [12, 2, 4]                                         # como num jogo de verdade: o claro e escuro varia muito, a cor pouco


class Trocas(unittest.TestCase):
    def jogo(self, sorte, quantos, cortes, cor=(3, 1, 14)):
        lado = np.cumsum(np.isin(np.arange(quantos), cortes)) % 2
        return sorte.normal(0, RUIDO, (quantos, 3)) + np.where(lado[:, None], 1, -1) * cor, [bool(l != lado[0]) for l in lado]

    def test_acha_as_trocas_no_ponto_certo(self):
        sorte = np.random.default_rng(1)
        for _ in range(100):
            d, certo = self.jogo(sorte, 100, sorte.choice(np.arange(15, 86, 18), 3, replace=False))
            d[sorte.random(100) < 0.03] = np.nan           # pontos em que um dos dois não apareceu
            achado = trocas.achar_trocas(d)
            self.assertIsNotNone(achado)
            self.assertLessEqual(sum(a != b for a, b in zip(achado, certo)), 2)

    def test_nao_inventa(self):
        sorte = np.random.default_rng(2)
        for n in range(200):
            quantos = int(sorte.integers(8, 130))
            d = sorte.normal(0, RUIDO, (quantos, 3)) + (n % 2) * np.cumsum(sorte.normal(0, [1, .3, .5], (quantos, 3)), 0)          # em metade a luz vai mudando
            d[sorte.random(quantos) < 0.05] *= 4
            self.assertIsNone(trocas.achar_trocas(d))

    def test_roupa_parecida_ou_poucos_pontos_nao_responde(self):
        sorte = np.random.default_rng(3)
        self.assertIsNone(trocas.achar_trocas(self.jogo(sorte, 80, [40], (1, 0, 1))[0]))
        self.assertIsNone(trocas.achar_trocas(self.jogo(sorte, 6, [3])[0]))
        self.assertIsNone(trocas.achar_trocas(np.full((20, 3), np.nan)))
        self.assertIsNone(trocas.achar_trocas(np.zeros((0, 3))))

    def test_no_video_de_verdade_do_comeco_ao_fim(self):
        """Um filme com um jogador azul e um preto que trocam de ponta no meio."""
        with tempfile.TemporaryDirectory() as pasta:
            antes = os.getcwd()
            os.chdir(pasta)
            try:
                caixas, pontos, jogadores = {"ESQUERDA": [20, 40, 80, 200], "DIREITA": [240, 40, 300, 200]}, [], {}
                filme = cv2.VideoWriter("clip.mp4", cv2.VideoWriter_fourcc(*"mp4v"), 30, (320, 240))
                for f in range(480):
                    q = np.full((240, 320, 3), 150, np.uint8)
                    for (x1, y1, x2, y2), azul in zip(caixas.values(), (f < 240, f >= 240)):
                        cv2.rectangle(q, (x1, y1), (x2, y2), (150, 60, 20) if azul else (30, 30, 30), -1)
                    filme.write(cv2.add(q, np.random.default_rng(f).integers(0, 12, q.shape, np.uint8)))
                    jogadores[f] = {l: {"caixa": c} for l, c in caixas.items()}
                filme.release()
                pontos = [{"ini": 30 * k, "fim": 30 * k + 20} for k in range(16)]
                trocas.marcar(pontos)                      # falta a mesa: não faz nada
                self.assertNotIn("trocado", pontos[0])
                for nome, dado in (("jogadores.json", jogadores), ("mesa.json", {"vista": "lado"})):
                    with open(nome, "w") as fh:
                        json.dump(dado, fh)
                trocas.marcar(pontos)
                self.assertEqual([p["trocado"] for p in pontos], [False] * 8 + [True] * 8)
            finally:
                os.chdir(antes)


if __name__ == "__main__":
    unittest.main()
