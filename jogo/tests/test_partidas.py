"""Placar, confronto direto e troca de lado."""
from datetime import timedelta

from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from jogo.lados import meu_lado, trocas
from jogo.models import Adversario, Partida, Ponto, Vinculo

from .apoio import Caso


class Lados(SimpleTestCase):
    def test_troca_a_cada_set(self):
        inicio = (1, 0, 0)
        self.assertEqual([meu_lado(1, inicio, (n, 0, 0), 5) for n in range(1, 6)], [1, 2, 1, 2, 1])

    def test_no_set_decisivo_troca_quando_alguem_chega_a_5(self):
        inicio = (1, 0, 0)
        self.assertEqual(meu_lado(1, inicio, (5, 4, 4), 5), 1)
        self.assertEqual(meu_lado(1, inicio, (5, 5, 4), 5), 2)
        self.assertEqual(meu_lado(1, inicio, (5, 2, 5), 5), 2)
        self.assertEqual(meu_lado(1, inicio, (5, 11, 9), 5), 2)
        self.assertEqual(trocas(3, 8, 6, 5), 2)                      # set comum: 5 pontos não mudam nada

    def test_video_que_comeca_no_meio(self):
        self.assertEqual(meu_lado(2, (3, 6, 2), (3, 9, 9), 5), 2)
        self.assertEqual(meu_lado(2, (5, 6, 2), (5, 9, 9), 5), 2)     # já tinha trocado antes de gravar
        self.assertEqual(meu_lado(2, (5, 3, 2), (5, 5, 2), 5), 1)

    def test_partida_de_um_set_so(self):
        self.assertEqual(meu_lado(1, (1, 0, 0), (1, 5, 0), 1), 2)


class Placar(Caso):
    def setUp(self):
        super().setUp()
        self.ana = self.conta("ana@teste.com", "Ana")
        self.entrar(self.ana)

    def registrar(self, sets=(), **outros):
        dados = {"adversario_nome": "Pedro", "data": "2026-03-01", "melhor_de": 5, **outros}
        for n, (a, b) in enumerate(sets, 1):
            dados |= {f"meus_{n}": a, f"dele_{n}": b}
        return self.client.post(reverse("nova_partida"), dados)

    def test_registra_com_placar_e_reaproveita_o_adversario(self):
        self.registrar([(11, 7), (9, 11), (11, 5), (13, 11)])
        self.registrar([(3, 11), (5, 11), (9, 11)], adversario_nome="  pedro ")
        self.assertEqual(Adversario.objects.count(), 1)
        self.assertEqual({p.resultado for p in Partida.objects.all()}, {"vitoria", "derrota"})
        r = self.client.get(reverse("adversario", args=[Adversario.objects.get().pk]))
        self.assertEqual({k: r.context["contas"][k] for k in ("vitorias", "derrotas", "sets_meus", "sets_dele", "pontos_meus")},
                         {"vitorias": 1, "derrotas": 1, "sets_meus": 3, "sets_dele": 4, "pontos_meus": 61})

    def test_adversario_ligado_e_achado_pelo_nome_que_o_site_mostra(self):
        self.registrar()
        pedro, beto = Adversario.objects.get(), self.conta("beto@teste.com", "Beto Lima")
        Vinculo.objects.create(adversario=pedro, email=beto.email, para=beto, situacao="aceito")
        self.assertContains(self.client.get(reverse("nova_partida")), 'data-nome="Beto Lima"')
        for nome in ("Beto Lima", "beto  lima", "Pedro"):
            self.registrar(adversario_nome=nome)
        self.assertEqual((Adversario.objects.count(), pedro.partidas.count()), (1, 4))
        editar = reverse("editar_partida", args=[pedro.partidas.first().pk])
        self.assertContains(self.client.get(editar), 'value="Beto Lima"')
        self.client.post(editar, {"adversario_nome": "Beto Lima", "data": "2026-03-01", "melhor_de": 3})
        self.assertEqual((Adversario.objects.count(), pedro.partidas.count()), (1, 4))

    def test_nome_com_acento_em_maiusculas_e_a_mesma_pessoa(self):
        for nome in ("João", "JOÃO", "joão"):
            self.registrar(adversario_nome=nome)
        self.assertEqual(Adversario.objects.count(), 1)
        self.registrar(adversario_nome="Zé")
        r = self.client.post(reverse("adversario", args=[Adversario.objects.get(nome="Zé").pk]), {"nome": "JOÃO"})
        self.assertContains(r, "Você já tem um adversário com esse nome.")

    def test_sem_placar_tambem_vale(self):
        self.registrar()
        self.assertEqual(Partida.objects.get().resultado, "")

    def test_placares_impossiveis(self):
        for sets in ([(11, 11)], [(11, 2), (11, 2), (11, 2), (11, 2)], [(11, 2)] * 2 + [(2, 11)] * 3 + [(11, 2)]):
            self.assertEqual(self.registrar(sets).status_code, 200, sets)
        self.assertEqual(self.registrar(meus_1=11).status_code, 200)
        self.assertEqual(self.registrar(meus_2=11, dele_2=3).status_code, 200)
        self.assertEqual(self.registrar(data="2999-01-01").status_code, 200)
        self.assertFalse(Partida.objects.exists())

    def test_editar_troca_o_placar_inteiro(self):
        self.registrar([(11, 7), (11, 7), (11, 7)])
        p = Partida.objects.get()
        self.client.post(reverse("editar_partida", args=[p.pk]), {"adversario_nome": "Rui", "data": "2026-03-01", "melhor_de": 3, "meus_1": 4, "dele_1": 11})
        p = Partida.objects.get()
        self.assertEqual((str(p.adversario), p.placar), ("Rui", (0, 1)))

    def test_evolucao_abre_com_varias_partidas(self):
        for dia in range(1, 6):
            self.registrar([(11, 7), (9, 11), (11, 5)], data=f"2026-03-0{dia}")
        self.assertContains(self.client.get(reverse("evolucao")), "2 a 1 contra Pedro", count=5)

    def test_nome_com_codigo_aparece_como_texto(self):
        self.registrar(adversario_nome="<script>alert(1)</script>")
        for url in (reverse("partidas"), reverse("adversarios"), reverse("partida", args=[Partida.objects.get().pk])):
            self.assertNotContains(self.client.get(url), "<script>alert")


class VisaoGeral(Caso):
    """Os números de Minhas partidas e o período que muda a tela inteira."""
    def setUp(self):
        super().setUp()
        self.ana = self.conta("ana@teste.com", "Ana")
        self.entrar(self.ana)
        self.hoje = timezone.localdate()

    def ver(self, **filtro):
        return self.client.get(reverse("partidas"), filtro)

    def jogar(self, ha_dias, sets, contra="Pedro", dono=None):
        return self.partida(dono or self.ana, contra, sets, data=self.hoje - timedelta(days=ha_dias))

    def test_so_partida_terminada_entra_no_aproveitamento(self):
        ganhei, perdi = ((11, 5),) * 3, ((5, 11),) * 3
        for sets in (ganhei, ganhei, perdi, ((11, 5),), ()):               # a quarta parou no meio e a quinta não tem placar
            self.jogar(1, sets)
        r = self.ver()
        contas = r.context["contas"]
        self.assertEqual([contas[k] for k in ("partidas", "com_placar", "vitorias", "derrotas", "aproveitamento")], [5, 4, 2, 1, "66,7"])
        for texto in ("5 partidas", "66,7%", "Em aberto", "Sem placar"):
            self.assertContains(r, texto)

    def test_sem_partida_terminada_nao_divide_por_zero(self):
        self.jogar(1, ())
        for tela in ("partidas", "evolucao"):
            self.assertIsNone(self.client.get(reverse(tela)).context["contas"]["aproveitamento"])
        self.assertContains(self.ver(), "Sem partida terminada")
        self.jogar(1, ((11, 5),) * 3)
        self.assertEqual(self.ver().context["contas"]["aproveitamento"], "100")

    def test_o_periodo_muda_a_lista_e_os_numeros(self):
        self.jogar(2, ((11, 5),) * 3)
        antiga = self.jogar(200, ((5, 11),) * 3, "Rui")
        self.video(antiga, "erro")
        r = self.ver(dias=30)
        self.assertEqual([str(p.adversario) for p in r.context["partidas"]], ["Pedro"])
        self.assertEqual((r.context["contas"]["derrotas"], r.context["contas"]["aproveitamento"]), (0, "100"))
        self.assertEqual(len(r.context["pendentes"]), 1)                    # o aviso do vídeo não some com o período
        self.assertEqual(len(self.ver(dias=365).context["partidas"]), 2)
        for errado in ("7", "abc", "-1", ""):
            self.assertEqual(len(self.ver(dias=errado).context["partidas"]), 2, errado)

    def test_periodo_sem_partida_nao_parece_conta_vazia(self):
        self.jogar(200, ((11, 5),) * 3)
        r = self.ver(dias=30)
        self.assertContains(r, "Nenhuma partida neste período")
        self.assertNotContains(r, "Falta a sua primeira partida")

    def test_o_destaque_so_conta_os_meus_pontos_do_periodo(self):
        beto = self.conta("beto@teste.com", "Beto")
        for dono, ha_dias, quantos in ((self.ana, 2, 13), (self.ana, 200, 9), (beto, 2, 20)):
            filme = self.video(self.jogar(ha_dias, ((11, 5),) * 3, dono=dono), "pronto", meu_lado=1)
            Ponto.objects.bulk_create(Ponto(video=filme, ini=n, fim=n + 1, meu_lado=0, ganhei=False, como="fora", perdeu=0, certeza=1,
                                            quiques=[{"t": n, "lado": 0, "u": 0.1, "v": 0.9, "visto": True}]) for n in range(quantos))
        self.assertContains(self.ver(), "Rever os 22 pontos")
        r = self.ver(dias=30)
        self.assertContains(r, "Rever os 13 pontos")
        self.assertContains(r, "?zona=longa-esquerda&amp;dias=30")
        self.assertContains(self.client.get(reverse("mapa"), {"zona": "longa-esquerda", "dias": 30}), "13 dos 13 pontos")

    def test_adversarios_mostram_a_conta_de_cada_um(self):
        self.jogar(1, ((11, 5),) * 3)
        self.jogar(2, ((5, 11),) * 3)
        r = self.client.get(reverse("adversarios"))
        self.assertContains(r, 'max="2" value="1"')
        self.assertContains(r, "1 vitória · 1 derrota")
