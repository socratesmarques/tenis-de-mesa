"""A régua que mede os pontos precisa medir certo: casos inventados em que a resposta se sabe de cabeça.
Uso: python teste_avaliar.py"""
import sem_wmi  # noqa: F401  (primeiro de todos)
import os, random, tempfile, unittest
import avaliar


def trecho(de, ate, saca=0, perdeu=1, certeza=0.9):
    return {"de": de, "ate": ate, "saca": saca, "perdeu": perdeu, "certeza": certeza}


RALIS = [trecho(0, 5), trecho(10, 15), trecho(20, 25)]


class Regua(unittest.TestCase):
    def conta(self, achados, ralis=RALIS):
        c = avaliar.medir(achados, ralis)
        return c["certos"], len(c["fragmentados"]), len(c["fundidos"]), len(c["a mais"]), len(c["faltaram"])

    def test_perfeito(self):
        self.assertEqual(self.conta(RALIS), (3, 0, 0, 0, 0))
        self.assertEqual(avaliar.notas(avaliar.medir(RALIS, RALIS)), (1, 1, 1))

    def test_rali_achado_duas_vezes_conta_uma(self):
        c = avaliar.medir([trecho(0, 2), trecho(3, 5), *RALIS[1:]], RALIS)
        self.assertEqual((c["certos"], c["fragmentados"], len(c["a mais"])), (3, [0], 1))
        self.assertEqual(avaliar.notas(c), (3 / 4, 1, 6 / 7))

    def test_o_mesmo_trecho_repetido(self):
        self.assertEqual(self.conta([RALIS[0], *RALIS]), (3, 1, 0, 1, 0))

    def test_omissao(self):
        c = avaliar.medir(RALIS[:2], RALIS)
        self.assertEqual((c["certos"], c["faltaram"]), (2, [(20, 25)]))
        self.assertEqual(avaliar.notas(c)[:2], (1, 2 / 3))

    def test_fusao_acha_um_rali_e_perde_o_outro(self):
        self.assertEqual(self.conta([trecho(0, 15), RALIS[2]]), (2, 0, 1, 0, 1))

    def test_encostar_nao_basta(self):
        self.assertEqual(self.conta([trecho(4, 9)]), (0, 0, 0, 1, 3))
        self.assertEqual(self.conta([trecho(2.5, 7.5)]), (1, 0, 0, 0, 2))          # exatamente metade

    def test_nada(self):
        self.assertEqual(avaliar.notas(avaliar.medir([], [])), (None, None, None))
        self.assertEqual(avaliar.notas(avaliar.medir([], RALIS)), (None, 0, 0))

    def test_liga_o_maior_numero_de_pares(self):
        """Escolher sempre o de maior sobreposição deixaria um rali sem par."""
        self.assertEqual(self.conta([trecho(0, 4), trecho(3, 14)], [trecho(2, 6), trecho(7, 9)]), (2, 1, 1, 0, 0))
        sorte = random.Random(7)
        for _ in range(300):
            corte = lambda n: [trecho(a, b) for a, b in zip(*[iter(sorted(sorte.uniform(0, 40) for _ in range(2 * n)))] * 2)]
            achados, ralis = corte(sorte.randint(0, 6)), corte(sorte.randint(0, 6))

            def todos(i, usados):
                if i == len(achados):
                    return 0
                return max([todos(i + 1, usados)] + [1 + todos(i + 1, usados | {j}) for j, r in enumerate(ralis) if j not in usados and avaliar.sobreposicao(achados[i], r) >= avaliar.SOBREPOR])
            pares = avaliar.ligar(achados, ralis)
            self.assertEqual(len(pares), todos(0, frozenset()))
            self.assertTrue(all(len({p[k] for p in pares}) == len(pares) for k in (0, 1)))

    def test_cobertura_e_certeza(self):
        achados = [trecho(0, 5, saca=None), trecho(10, 15, saca=1, certeza=0.5), trecho(20, 25, perdeu=0, certeza=0.2)]
        c = avaliar.medir(achados, [RALIS[0], RALIS[1], {**RALIS[2], "saca": None}])
        self.assertEqual((c["saque"], c["perdeu"]), ([0, 1, 2], [2, 3, 3]))
        self.assertEqual(c["por certeza"], {"alta": [1, 1], "média": [1, 1], "sem palpite na tela": [0, 1]})

    def test_somar_partidas(self):
        c = avaliar.somar([avaliar.medir(RALIS, RALIS), avaliar.medir([], RALIS)])
        self.assertEqual((c["certos"], c["ralis"], c["saque"], avaliar.notas(c)[1]), (3, 6, [3, 3, 3], 0.5))

    def test_gabarito(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "g.csv")
            for texto, certo in (("de;ate;saca;perdeu\n1,5;4;0;\n6;9.5;;1\n", True), ("de;ate;saca;perdeu\n5;4;0;1\n", False), ("de;ate;saca;perdeu\n1;4;2;1\n", False), ("de;ate;saca;perdeu\n1;4;0;1\n3;6;0;1\n", False)):
                with open(caminho, "w", encoding="utf-8") as f:
                    f.write(texto)
                if certo:
                    self.assertEqual(avaliar.ler_gabarito(caminho), [{"de": 1.5, "ate": 4, "saca": 0, "perdeu": None}, {"de": 6, "ate": 9.5, "saca": None, "perdeu": 1}])
                else:
                    self.assertRaises(ValueError, avaliar.ler_gabarito, caminho)


if __name__ == "__main__":
    unittest.main()
