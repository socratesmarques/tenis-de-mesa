"""O raio-x do saque: onde cada saque meu quicou, quanto ele rende e até onde os números deixam falar."""
from django.contrib.staticfiles import finders
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from jogo import saque
from jogo.models import Adversario, Ponto

from .test_mapa import ComMapa, quicou

CURTO, LONGO = (0.2, 0.2), (0.8, 0.9)


class Saque(ComMapa):
    def sacar(self, n, onde=CURTO, ganhou=True, golpes=4, **outros):
        """n saques meus que caíram em `onde`, na mesa do adversário."""
        resto = [quicou(0, 0.5, 0.5, 3)] if not ganhou else []
        return self.criar(n, ganhou, saquei=True, quiques=[quicou(0, 0.4, 0.6), quicou(1, *onde, 2), *resto], golpes=[[k, k % 2] for k in range(golpes)], **outros)

    def raio(self, **filtros):
        return saque.raio_x(self.ana, **filtros)

    def test_o_saque_conta_onde_quicou_do_outro_lado_e_nao_onde_o_ponto_acabou(self):
        self.sacar(3, ganhou=False)
        r = self.raio()
        self.assertEqual([(l["zona"], l["n"], l["ganhos"]) for l in r["linhas"]], [("curta-esquerda", 3, 0)])
        self.assertEqual(r["pontos"][0]["lugar"], {"u": 0.2, "v": 0.2})

    def test_so_entram_os_meus_saques(self):
        self.sacar(4)
        self.criar(5)                                         # o adversário sacou
        self.criar(2, saca=None)                              # não deu para ver quem sacou
        r = self.raio()
        self.assertEqual((sum(l["n"] for l in r["linhas"]), len(r["pontos"]), r["nao_vi"], r["todos"]), (4, 4, 2, 11))
        self.assertEqual([(c["nome"], c["ganhos"], c["n"]) for c in r["comparar"]], [("Sacando", 4, 4), ("Recebendo", 0, 5)])

    def test_erro_de_saque_e_quique_nao_visto_ficam_fora_da_mesa(self):
        self.criar(2, quiques=[quicou(0, 0.4, 0.9)], saquei=True)
        self.criar(3, ganhou=True, quiques=[quicou(0, 0.4, 0.6), {**quicou(1, None, None, 2), "visto": False}], saquei=True)
        r = self.raio()
        self.assertEqual((r["erros"], r["sem_lugar"], r["pontos"], r["linhas"]), (2, 3, [], []))

    def test_com_poucos_saques_nao_conclui(self):
        self.sacar(6)
        self.sacar(5, LONGO, ganhou=False)
        r = self.raio()
        self.assertEqual(r["titulo"], "O raio-x está começando: 11 saques")
        self.assertIn("mais 1 saque,", r["texto"])
        self.assertFalse(any(l["destaque"] for l in r["linhas"]))

    def test_diferenca_que_cabe_no_acaso_nao_vira_conselho(self):
        for onde, ganhos, perdidos in ((CURTO, 6, 4), (LONGO, 5, 5)):
            self.sacar(ganhos, onde)
            self.sacar(perdidos, onde, ganhou=False)
        r = self.raio()
        self.assertEqual(r["titulo"], "Nenhum saque se destaca ainda")
        self.assertIn("11 de 20", r["texto"])

    def um_ruim(self):
        for onde, ganhos, perdidos in ((LONGO, 3, 15), (CURTO, 14, 6), ((0.5, 0.5), 14, 6)):
            self.sacar(ganhos, onde)
            self.sacar(perdidos, onde, ganhou=False)

    def test_diz_o_melhor_e_o_que_custa_pontos(self):
        Adversario.objects.update(mao="D")
        self.sacar(18)
        self.sacar(2, ganhou=False)
        self.sacar(12, (0.5, 0.5))
        self.sacar(12, (0.5, 0.5), ganhou=False)
        r = self.raio()
        self.assertEqual(r["titulo"], "Seu melhor saque é o curto no backhand")
        self.assertIn("18 de 20 pontos com ele e 12 de 24 com os outros. 44 resultados ainda são palpite.", r["texto"])
        Ponto.objects.all().delete()
        self.um_ruim()
        r = self.raio()
        self.assertEqual(r["titulo"], "O saque longo no forehand está custando pontos")
        self.assertEqual([l["destaque"] for l in r["linhas"]], ["", "", "ruim"])

    def test_sem_saber_a_mao_a_direita_e_do_adversario(self):
        self.um_ruim()
        self.assertEqual(self.raio()["titulo"], "O saque longo na direita do adversário está custando pontos")

    def test_poucos_saques_nao_passam_na_frente_nem_entram_na_lista(self):
        self.sacar(2, LONGO)                                  # 2 de 2
        self.sacar(3, (0.5, 0.9))                             # 3 de 3
        self.sacar(27)                                        # 27 de 30
        self.sacar(3, ganhou=False)
        self.sacar(5, (0.5, 0.5), ganhou=False)
        r = self.raio()
        self.assertEqual([l["nome"] for l in r["linhas"]], ["curto na esquerda", "longo no meio", "médio no meio"])
        self.assertEqual([l["nome"] for l in r["poucos"]], ["longo na direita"])

    def test_ponto_que_acabou_na_devolucao(self):
        self.sacar(2, golpes=1)
        self.sacar(1, golpes=2)
        self.sacar(3, golpes=5)
        self.sacar(2, golpes=2, ganhou=False)
        self.assertEqual([l["curtos"] for l in self.raio()["linhas"]], [3])

    def test_sem_saber_quem_ganhou_a_marca_aparece_mas_nao_entra_na_conta(self):
        self.sacar(4, certeza=0.1)
        r = self.raio()
        self.assertEqual((len(r["pontos"]), r["pontos"][0]["ganhou"], r["linhas"]), (4, None, []))
        self.assertEqual(r["titulo"], "Falta saber no que os seus saques deram")

    def test_a_tela(self):
        self.entrar(self.ana)
        r = self.client.get(reverse("saque"))
        self.assertContains(r, "Onde os seus saques caem?")
        self.sacar(13)
        self.sacar(1, LONGO)
        r = self.client.get(reverse("saque"))
        self.assertContains(r, 'data-zona="curta-esquerda"')
        self.assertContains(r, "longo na direita (1 de 1)")
        r = self.client.get(reverse("saque"), {"partida": self.jogo.pk, "set": "3"})
        self.assertContains(r, "Nenhum ponto com esses filtros")
        for nome in ("rever.js", "saque.js"):
            self.assertIsNotNone(finders.find(f"jogo/{nome}"))
            self.assertContains(r, nome.split(".")[0])

    def test_mais_saques_nao_fazem_mais_perguntas_ao_banco(self):
        self.entrar(self.ana)
        self.sacar(2)
        contar = lambda: [len(self.perguntas_de(nome)) for nome in ("saque", "momentos", "treino", "baixar_dados")]
        poucos = contar()
        for _ in range(3):
            self.sacar(20, filme=self.video(self.partida(self.ana), "pronto"))
        self.assertEqual(contar(), poucos)

    def perguntas_de(self, nome):
        self.client.get(reverse(nome))
        with CaptureQueriesContext(connection) as q:
            self.assertEqual(self.client.get(reverse(nome)).status_code, 200)
        return q.captured_queries
