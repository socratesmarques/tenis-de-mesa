"""Confere o som do vídeo pronto: os efeitos, a hora em que entram e o corte do som do jogo.
Uso: python teste_som.py"""
import os
import tempfile
import unittest
import wave

import numpy as np

import som

NOMES = ("quique", "raquete", "quique_lento", "raquete_lento", "rede", "abre", "mergulho", "ponto", "gota", "acorde")


def abrir(caminho):
    with wave.open(caminho) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2) / 32768


class Som(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        self.saida, self.original = (os.path.join(pasta.name, n) for n in ("pronto.wav", "original.wav"))

    def misturar(self, dura, *a, **k):
        som.misturar(self.saida, dura, *a, **k)
        return abrir(self.saida)

    def volume(self, x, de, ate):
        return float(np.sqrt((x[round(de * som.TAXA):round(ate * som.TAXA)] ** 2).mean()))

    def test_nenhum_efeito_da_estalo_nem_estoura(self):
        for nome in NOMES:
            x, antes = som.efeito(nome, 0.5)
            self.assertEqual(x.shape[1], 2, nome)
            self.assertTrue(np.isfinite(x).all(), nome)
            self.assertGreater(np.abs(x).max(), 0.05, nome)
            self.assertLess(np.abs(x).max(), 1.6, nome)
            self.assertLess(np.abs(x[-1]).max(), 1e-3, nome)
            self.assertLess(antes, 0.2, nome)
        self.assertRaises(ValueError, som.efeito, "corneta")

    def test_o_efeito_entra_na_hora_e_o_resto_e_silencio(self):
        x = self.misturar(4.0, efeitos=[[1.5, "raquete", 1.0], [3.98, "acorde", 1.0]])
        self.assertEqual(len(x), 4 * som.TAXA)                          # o que passa do fim é cortado
        self.assertEqual(self.volume(x, 0, 1.49), 0)
        self.assertGreater(self.volume(x, 1.5, 1.53), 0.02)
        self.assertEqual(self.volume(x, 2.2, 3.9), 0)

    def test_o_som_do_jogo_fica_no_lugar_do_ponto(self):
        """O original apita só entre 5 e 6 s; o ponto usa de 4,5 a 6,5 s e começa em 2 s do vídeo pronto."""
        t = np.arange(8 * som.TAXA) / som.TAXA
        apito = np.int16(9000 * np.sin(2 * np.pi * 500 * t) * ((t >= 5) & (t < 6)))
        with wave.open(self.original, "wb") as w:
            w.setparams((2, 2, som.TAXA, 0, "NONE", ""))
            w.writeframes(np.repeat(apito[:, None], 2, axis=1).tobytes())
        with wave.open(self.original) as jogo:
            x = self.misturar(6.0, jogo, [(2.0, round(4.5 * som.TAXA), 2 * som.TAXA)])
        self.assertEqual(self.volume(x, 0, 2.49), 0)
        self.assertAlmostEqual(self.volume(x, 2.55, 3.4), 9000 / 32768 / 2 ** 0.5, delta=0.01)
        self.assertEqual(self.volume(x, 3.51, 6), 0)

    def test_em_pedacos_sai_o_mesmo_som(self):
        efeitos = [[0.3 * i, NOMES[i % len(NOMES)], 0.3] for i in range(20)]
        inteiro, antes = self.misturar(7.3, efeitos=efeitos), som.PEDACO
        self.addCleanup(setattr, som, "PEDACO", antes)
        som.PEDACO = 1
        np.testing.assert_array_equal(self.misturar(7.3, efeitos=efeitos), inteiro)


if __name__ == "__main__":
    unittest.main()
