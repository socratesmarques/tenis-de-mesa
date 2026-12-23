"""O treino da semana: do ponto fraco ao exercício, a semana, e quanto mudou nas partidas seguintes."""
from datetime import timedelta

from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from jogo import mapa, treino
from jogo.models import Ponto, Treino

from .test_mapa import ComMapa, quicou

HOJE = timezone.localdate


class Exercicios(SimpleTestCase):
    def test_todo_lugar_tem_exercicio_para_destro_e_canhoto(self):
        for mao in "DC":
            for foco in treino.FOCOS:
                p = treino.plano(foco, mao)
                self.assertTrue(p["exercicio"] and p["meta"] and len(p["parceiro"]) >= 2 and len(p["sozinho"]) >= 2, foco)
        self.assertIn("backhand", treino.plano("longa-esquerda", "D")["exercicio"])
        self.assertIn("forehand", treino.plano("longa-esquerda", "C")["exercicio"])


class ComTreino(ComMapa):
    def setUp(self):
        super().setUp()
        self.entrar(self.ana)

    def jogar(self, dias, ali, outros, ganhos=0):
        """Uma partida de `dias` atrás: pontos perdidos no fundo da esquerda, perdidos em outros lugares e ganhos."""
        filme = self.video(self.partida(self.ana, data=HOJE() - timedelta(days=dias)), "pronto")
        self.criar(ali, filme=filme)
        for k in range(outros):
            self.criar(1, u=(0.5, 0.9, 0.5)[k % 3], v=(0.1, 0.5, 0.9)[k % 3], filme=filme)
        self.criar(ganhos, ganhou=True, filme=filme)

    def pedir(self, **dados):
        return self.client.post(reverse("treino"), dados)


class Propor(ComTreino):
    def test_sai_do_lugar_em_que_mais_perco(self):
        self.jogar(5, 9, 9)
        p = treino.propor(self.ana, "D")
        self.assertEqual((p["plano"]["foco"], p["n"], p["total"], p["certo"]), ("longa-esquerda", 9, 18, True))
        self.assertIn("foi para fora", p["plano"]["dica"])                 # como_visto="fora" em todos
        self.assertEqual(p["plano"]["recebendo"], 9)
        self.assertContains(self.client.get(reverse("treino")), "Treine esta semana: bola longa no seu backhand")

    def test_com_poucos_pontos_nao_sugere(self):
        self.jogar(5, 8, 0)
        p = treino.propor(self.ana, "D")
        self.assertEqual((p["plano"], p["faltam"]), (None, 4))
        self.assertContains(self.client.get(reverse("treino")), "Com mais 4 pontos perdidos em vídeo")

    def test_diferenca_que_pode_ser_acaso_e_dita(self):
        self.jogar(5, 4, 9)
        self.assertFalse(treino.propor(self.ana, "D")["certo"])
        self.assertContains(self.client.get(reverse("treino")), "ainda pode ser acaso")

    def test_partida_antiga_nao_conta(self):
        self.jogar(200, 20, 0)
        self.assertIsNone(treino.propor(self.ana, "D")["plano"])

    def test_erro_de_saque_tambem_e_ponto_fraco(self):
        filme = self.video(self.partida(self.ana), "pronto")
        self.criar(13, quiques=[quicou(0, 0.4, 0.9)], saquei=True, filme=filme)
        self.assertEqual(treino.propor(self.ana, "D")["plano"]["foco"], "saque")
        self.assertContains(self.client.get(reverse("treino")), "Saque que entra sempre")


class Semana(ComTreino):
    def test_comecar_marcar_o_dia_e_parar(self):
        self.pedir(fazer="comecar", foco="longa-esquerda")
        self.pedir(fazer="fiz")
        self.pedir(fazer="fiz")                                            # duas vezes no mesmo dia é um dia só
        t = Treino.objects.get()
        self.assertEqual((t.dono, t.foco, t.feitos, t.comecou, t.terminou), (self.ana, "longa-esquerda", [HOJE().isoformat()], HOJE(), None))
        self.assertContains(self.client.get(reverse("partidas")), "1 de 3 dias treinados")
        self.pedir(fazer="nao_fiz")
        self.assertEqual(Treino.objects.get().feitos, [])
        self.pedir(fazer="parar")
        self.assertIsNone(treino.atual(self.ana))

    def test_um_treino_por_vez(self):
        self.pedir(fazer="comecar", foco="longa-esquerda")
        self.pedir(fazer="comecar", foco="saque")
        self.assertEqual((Treino.objects.count(), treino.atual(self.ana).foco), (2, "saque"))

    def test_so_aceita_lugar_que_existe(self):
        for foco in ("", "xis", "longa-lua", "<script>"):
            self.pedir(fazer="comecar", foco=foco)
        self.assertFalse(Treino.objects.exists())
        self.assertEqual(self.client.get(reverse("treino"), {"foco": "<script>"}).status_code, 200)
        self.assertEqual(self.pedir(fazer="fiz").status_code, 302)          # marcar sem ter treino não quebra

    def test_a_semana_acaba(self):
        t = treino.comecar(self.ana, "longa-esquerda")
        self.assertEqual(treino.andamento(t)["restam"], 7)
        Treino.objects.update(comecou=HOJE() - timedelta(days=7))
        self.assertTrue(treino.andamento(treino.atual(self.ana))["acabou"])
        self.assertContains(self.client.get(reverse("treino")), "A semana acabou")

    def test_olhar_outro_lugar_nao_troca_o_treino(self):
        treino.comecar(self.ana, "longa-esquerda")
        self.assertContains(self.client.get(reverse("treino"), {"foco": "curta-meio"}), "Trocar por este treino")
        self.assertEqual(treino.atual(self.ana).foco, "longa-esquerda")


class Mudou(ComTreino):
    def treinei(self, foco="longa-esquerda", dias=20, feitos=("x",)):
        return Treino.objects.create(dono=self.ana, foco=foco, comecou=HOJE() - timedelta(days=dias), feitos=list(feitos))

    def ver(self):
        return treino.resultados(self.ana, "D")

    def test_melhorou_quando_a_diferenca_e_grande(self):
        self.treinei()
        self.jogar(30, 25, 15, 40)
        self.jogar(3, 2, 28, 50)
        r, = self.ver()
        self.assertEqual((r["situacao"], r["antes"], r["depois"], r["era"], r["ficou"]), ("melhorou", (25, 80), (2, 80), 31, 2))
        self.assertContains(self.client.get(reverse("treino")), "Melhorou.")

    def test_piorou(self):
        self.treinei()
        self.jogar(30, 2, 28, 50)
        self.jogar(3, 25, 15, 40)
        self.assertEqual(self.ver()[0]["situacao"], "piorou")

    def test_perder_mais_em_outro_lugar_nao_parece_melhora(self):
        """Dos pontos perdidos, a parte dali cai de 50% para 20%; dos jogados, continua a mesma."""
        self.treinei()
        self.jogar(30, 20, 20, 60)
        self.jogar(3, 20, 80, 0)
        r, = self.ver()
        self.assertEqual((r["situacao"], r["era"], r["ficou"]), ("acaso", 20, 20))

    def test_diferenca_pequena_e_acaso(self):
        self.treinei()
        self.jogar(30, 8, 12, 20)
        self.jogar(3, 5, 15, 20)
        self.assertEqual(self.ver()[0]["situacao"], "acaso")

    def test_espera_ter_pontos_dos_dois_lados(self):
        self.treinei()
        self.jogar(3, 5, 5, 20)
        self.assertEqual((self.ver()[0]["situacao"], self.ver()[0]["titulo"]), ("espera", "Sem como comparar"))
        self.jogar(30, 10, 10, 20)
        self.assertEqual(self.ver()[0]["titulo"], "Ainda não dá para dizer que mudou")
        Ponto.objects.filter(video__partida__data__gt=HOJE() - timedelta(days=10), ganhei=None, perdeu=1).delete()
        r, = self.ver()
        self.assertEqual((r["titulo"], r["ficou"]), ("Esperando as próximas partidas", None))
        self.assertIn("mais 14 pontos jogados", r["texto"])

    def test_escolher_sem_treinar_nao_mede_nada(self):
        self.treinei(feitos=())
        self.assertEqual(self.ver(), [])

    def test_conta_desde_a_primeira_vez(self):
        self.treinei(dias=20)
        self.treinei(dias=5)
        self.assertEqual([r["desde"] for r in self.ver()], [HOJE() - timedelta(days=20)])

    def test_no_saque_a_conta_e_sobre_os_saques(self):
        self.treinei("saque")
        for dias, erros in ((30, 15), (3, 1)):
            filme = self.video(self.partida(self.ana, data=HOJE() - timedelta(days=dias)), "pronto")
            self.criar(erros, quiques=[quicou(0, 0.4, 0.9)], saquei=True, filme=filme)
            self.criar(40 - erros, ganhou=True, saquei=True, filme=filme)
            self.criar(30, filme=filme)                                    # recebendo: não entra
        r, = self.ver()
        self.assertEqual((r["antes"], r["depois"], r["situacao"]), ((15, 40), (1, 40), "melhorou"))
        self.assertEqual(mapa.trocou_por_acaso(15, 40, 15, 40), 1)
