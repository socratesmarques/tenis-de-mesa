"""A ordem dos saques contra a imagem: acha o trecho que não foi ponto e o ponto que faltou, e não tira rali de verdade.
Uso: python teste_regras.py"""
import copy
import random
import unittest

from pontos import iguais, julgar, so_quicando
from regras import confianca, ler, vez


SORTE = random.Random(7)


def ponto(saca, toques=4, trocado=None, **outros):
    """Um trecho com quiques em lugares e tempos sorteados: dois ralis de verdade nunca são iguais."""
    lados = [(saca + n) % 2 for n in range(toques + 1)]
    return {"saca": saca, "trocado": trocado, "batidas": [[0, l] for l in lados[:toques]], "quiques": [{"lado": l, "visto": True, "x": 1.37 * l + SORTE.uniform(0.1, 1.2), "y": SORTE.uniform(0.1, 1.4), "quadro": 14 * n + SORTE.randrange(8)} for n, l in enumerate(lados)], **outros}


def partida(pontos_por_set, visto=True):
    """Os saques de uma partida sem erro nenhum. A pessoa 0 começa na ponta 0 e abre sacando."""
    todos = []
    for k, quantos in enumerate(pontos_por_set):
        for n in range(quantos):
            pessoa = (k + vez(n)) % 2
            todos.append(ponto(pessoa ^ k % 2, trocado=bool(k % 2) if visto else None))
    return todos


class Ordem(unittest.TestCase):
    def test_partida_sem_erro_e_lida_inteira(self):
        for visto in (True, False):
            jogo = partida([18, 24, 15], visto)
            leitura = ler(jogo)
            self.assertTrue(all(l["ponto"] and not l["faltaram"] for l in leitura), visto)
            self.assertEqual(confianca(jogo, leitura), (1.0, 57))
        self.assertEqual([vez(n) for n in (0, 1, 2, 3, 4, 19, 20, 21, 22)], [0, 0, 1, 1, 0, 1, 0, 1, 0])
        self.assertEqual((ler([]), confianca([], [])), ([], (0.0, 0)))

    def test_bola_devolvida_sai_onde_estiver(self):
        for onde in range(1, 18):
            jogo = partida([20])
            jogo.insert(onde, ponto(1 - jogo[onde]["saca"], 1, trocado=False))
            fora = [i for i, l in enumerate(ler(jogo)) if not l["ponto"]]
            self.assertEqual(len(fora), 1, onde)
            self.assertLessEqual(abs(fora[0] - onde), 1, onde)           # ao lado de um saque igual, tanto faz qual dos dois

    def test_ponto_que_faltou(self):
        jogo = partida([20])
        del jogo[6:8]                                      # dois saques da mesma pessoa sumiram
        leitura = ler(jogo)
        self.assertEqual(sum(l["faltaram"] for l in leitura), 2)
        self.assertTrue(all(l["ponto"] for l in leitura))

    def test_o_que_a_pessoa_disse_vale_mais(self):
        jogo = partida([20])
        jogo.insert(5, ponto(1 - jogo[5]["saca"], 1, trocado=False, certo=True))
        self.assertTrue(ler(jogo)[5]["ponto"])

    def test_video_que_comeca_no_meio(self):
        self.assertTrue(all(l["ponto"] and not l["faltaram"] for l in ler(partida([20])[7:])))
        self.assertEqual(ler(partida([20])[7:], comeco=7)[0]["no_set"], 7)


class Julgar(unittest.TestCase):
    def julgar(self, jogo):
        for n, p in enumerate(jogo):
            p.update(ini=300 * n, fim=300 * n + 40)
        return [p["descarte"] for p in julgar(jogo, 30, lambda f: f / 30)]

    def test_tira_a_devolvida_e_nunca_um_rali(self):
        jogo = partida([20])
        jogo.insert(6, ponto(1 - jogo[6]["saca"], 1, trocado=False))
        self.assertEqual([i for i, d in enumerate(self.julgar(jogo)) if d], [6])
        jogo = partida([20])
        jogo.insert(6, ponto(1 - jogo[6]["saca"], 6, trocado=False))      # fora da ordem, mas houve troca de bola: quem decide é a pessoa
        self.assertFalse(any(self.julgar(jogo)))

    def test_sem_saque_confiavel_nao_tira_nada(self):
        sorte = random.Random(3)
        for _ in range(20):
            jogo = [ponto(sorte.randrange(2), sorte.choice((1, 5))) for _ in range(30)]
            parte, _ = confianca(jogo, ler(jogo))
            if parte < 0.85:
                self.assertFalse(any(self.julgar(jogo)))
        self.assertFalse(any(self.julgar([ponto(n % 2, 1) for n in range(6)])))      # poucos pontos para confiar na ordem

    def test_quicando_e_repetido(self):
        mao = ponto(1)
        mao["quiques"] = [{"lado": 1, "visto": True}, {"lado": 0, "visto": False}, {"lado": 1, "visto": True}]
        self.assertTrue(so_quicando(mao))
        self.assertFalse(so_quicando(ponto(1)))
        a = ponto(0, 5, trocado=False)
        b = copy.deepcopy(a)
        self.assertEqual(iguais(a, b, 30), 6)
        b["quiques"] = [{**q, "x": q["x"] + 0.3} for q in b["quiques"]]
        self.assertEqual(iguais(a, b, 30), 0)
        jogo = partida([12])
        jogo[4:4] = [a, copy.deepcopy(a)]
        self.assertEqual([d for d in self.julgar(jogo) if d], ["repetido"])


if __name__ == "__main__":
    unittest.main()
