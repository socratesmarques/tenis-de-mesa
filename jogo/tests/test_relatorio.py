"""O relatório da partida e o "como jogar contra": a conta dos dois, as sequências e a história de cada set, sem inventar quando falta ponto."""
from django.contrib.staticfiles import finders
from django.urls import reverse
from django.utils import timezone

from jogo import relatorio
from jogo.models import Ponto, SetJogado, Video

from .test_mapa import ComMapa, quicou


class Relatorio(ComMapa):
    def jogar(self, placar, do_set=1, filme=None, **outros):
        """Um ponto por letra: g ganhei, p perdi, ? sem dono."""
        filme = filme or self.filme
        ja = filme.pontos.count()
        return [Ponto.objects.create(video=filme, ini=ja + k, fim=ja + k + 0.9, meu_lado=0, do_set=do_set, **{
            "saca": 0, "perdeu": None if c == "?" else int(c == "g"), "certeza": 0.9, "como_visto": "fora", **outros}) for k, c in enumerate(placar)]

    def ver(self):
        return relatorio.da_partida(self.ana, self.jogo, "D")

    def contas(self):
        return {o_que: (eu, outro) for o_que, eu, outro in self.ver()["linhas"]}

    def historias(self):
        return [s["historia"] for s in self.ver()["sets"]]

    def test_a_conta_dos_dois(self):
        self.jogar("ggp"), self.jogar("gppp", saca=1, como_visto="rede"), self.jogar("?")
        c = self.contas()
        self.assertEqual((c["Pontos ganhos"], c["Ganhos no próprio saque"]), ((3, 4), ("2 de 3", "3 de 4")))
        self.assertEqual((c["Bolas na rede"], c["Bolas para fora"]), ((3, 1), (1, 2)))
        self.assertEqual((self.ver()["sem_dono"], self.ver()["por_conferir"]), (1, 8))

    def test_erro_de_saque_nao_conta_de_novo_como_bola_na_rede(self):
        self.jogar("pp", como_visto="rede", quiques=[quicou(0, 0.5, 0.5)])
        self.jogar("g", saca=1, como_visto="rede", quiques=[quicou(1, 0.5, 0.5)])
        self.assertEqual((self.contas()["Erros de saque"], self.contas()["Bolas na rede"]), ((2, 1), (0, 0)))

    def test_sem_ver_o_saque_a_tabela_nao_mostra_zero(self):
        self.jogar("gp", saca=None)
        self.assertEqual(self.contas()["Ganhos no próprio saque"], ("sem dado", "sem dado"))

    def test_sequencia_para_no_fim_do_set_e_no_ponto_sem_dono(self):
        self.jogar("pggg"), self.jogar("gg?gpp", do_set=2)
        self.assertEqual(self.contas()["Maior sequência"], (3, 2))
        self.jogar("ggggg", do_set=2)
        self.assertEqual(self.contas()["Maior sequência"], (5, 2))

    def test_historia_de_cada_set(self):
        self.jogar("ppppp" + "g" * 11, 1), self.jogar("gggg" + "p" * 11, 2), self.jogar("pg" * 9 + "gg", 3), self.jogar("g" * 11, 4), self.jogar("pp" + "g" * 11, 5)
        self.assertEqual(self.historias(), ["Você virou: perdia de 0 a 5.", "Pedro virou: você ganhava de 4 a 0.", "Decidido nos últimos pontos.",
                                            "Você nunca esteve atrás.", "Pedro chegou a ficar 2 pontos na frente, no 0 a 2."])

    def test_com_ponto_faltando_nao_conta_historia(self):
        self.jogar("ppppp" + "g" * 10 + "?", 1), self.jogar("ppppp" + "g" * 9, 2), self.jogar("ppppp" + "g" * 11, 3)
        SetJogado.objects.create(partida=self.jogo, numero=3, meus=11, dele=7)          # a pessoa informou 11 a 7: faltam 2 pontos dele
        r = self.ver()["sets"]
        self.assertEqual([s["historia"] for s in r], [None, None, None])
        self.assertEqual((r[2]["meus"], r[2]["dele"]), (11, 7))
        Video.objects.update(comeca_meus=3)                                             # o vídeo começou com o set andando
        self.jogar("g" * 11, 4)
        self.assertEqual(self.historias()[0], None)

    def test_set_em_dois_videos_na_ordem_do_jogo(self):
        self.jogar("ppppp")
        outro = self.video(self.jogo, "pronto", meu_lado=1, comeca_dele=5)
        self.jogar("g" * 11, filme=outro)
        Video.objects.filter(pk=outro.pk).update(criado=timezone.now() + timezone.timedelta(minutes=5))
        self.assertEqual(self.historias(), ["Você virou: perdia de 0 a 5."])

    def test_videos_para_rever(self):
        a = self.jogar("g" * 9 + "pp")
        longo = self.jogar("g", golpes=[[k, k % 2] for k in range(9)], do_set=2)[0]
        r = self.ver()
        self.assertEqual({l["nome"]: l["ids"] for l in r["listas"]}, {
            "Sua maior sequência": [p.pk for p in a[:9]], "Perdidos na reta final": [a[9].pk, a[10].pk], "Os ralis mais longos": [longo.pk]})
        self.assertCountEqual([p["id"] for p in r["pontos"]], [p.pk for p in a] + [longo.pk])

    def test_a_tela(self):
        self.entrar(self.ana)
        url = reverse("relatorio", args=[self.jogo.pk])
        self.assertRedirects(self.client.get(url), reverse("partida", args=[self.jogo.pk]))            # sem pontos não há relatório
        self.assertNotContains(self.client.get(reverse("partida", args=[self.jogo.pk])), url)
        self.jogar("ppppp" + "g" * 11)
        self.assertContains(self.client.get(reverse("partida", args=[self.jogo.pk])), url)
        r = self.client.get(url)
        for texto in ("Você virou: perdia de 0 a 5.", "Sua maior sequência", "relatorio.js", "ainda são palpite"):
            self.assertContains(r, texto)
        self.assertIsNotNone(finders.find("jogo/relatorio.js"))


class ComoJogarContra(ComMapa):
    def plano(self):
        return relatorio.plano(self.ana, "D", contra=self.jogo.adversario)

    def test_so_entra_o_que_se_destaca(self):
        self.assertIsNone(self.plano())
        self.criar(4)
        self.assertEqual((self.plano()["firmes"], len(self.plano()["abertos"])), ([], 4))
        self.criar(16)
        p = self.plano()
        self.assertEqual([(f["assunto"], f["titulo"]) for f in p["firmes"]], [("O que proteger", "Você perde mais em bola longa no seu backhand")])
        self.assertEqual(p["abertos"], ["onde jogar a bola", "o saque", "a hora do jogo"])
        self.criar(16, ganhou=True)
        f = self.plano()["firmes"][0]
        self.assertEqual((f["assunto"], f["titulo"]), ("Onde jogar a bola", "Você ganha mais em bola longa na esquerda do adversário"))
        self.assertIn(f"contra={self.jogo.adversario_id}&lado=ganhei&zona=longa-esquerda", f["url"])

    def test_outro_adversario_nao_entra(self):
        self.criar(16, filme=self.video(self.partida(self.ana, "Joana"), "pronto"))
        self.assertIsNone(self.plano())

    def test_a_tela(self):
        self.entrar(self.ana)
        url = reverse("adversario", args=[self.jogo.adversario_id])
        self.assertContains(self.client.get(url), "Ainda não há pontos em vídeo contra Pedro")
        self.criar(16)
        r = self.client.get(url)
        self.assertContains(r, "Como jogar")
        self.assertContains(r, "O que proteger")
