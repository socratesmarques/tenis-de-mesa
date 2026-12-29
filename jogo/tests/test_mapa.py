"""Conferir em um toque, o mapa de calor e as situações que mais custam pontos."""
from fractions import Fraction
from math import comb
import gzip
import re
from datetime import date, timedelta
from unittest import mock

from django.contrib.staticfiles import finders
from django.db import connection
from django.test import SimpleTestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from jogo import mapa, treino
from jogo.models import Adversario, Partida, Ponto, SetJogado, Video

from .test_pontos import ComPontos, achado


def quicou(lado, u, v, t=1):
    return {"t": t, "lado": lado, "u": u, "v": v, "visto": True}


class Conferir(ComPontos):
    def setUp(self):
        super().setUp()
        self.entrar(self.ana)
        self.a, self.b, self.c = self.analisar([achado(0, saca=0, perdeu=0), achado(1, saca=0, perdeu=1), achado(2, certeza=0.3)])

    def tocar(self, ponto, **campos):
        r = self.client.post(reverse("salvar_ponto", args=[ponto.pk]), campos)
        ponto.refresh_from_db()
        return r

    def test_um_toque_confirma(self):
        r = self.tocar(self.a, ganhei="0", como="fora")
        self.assertEqual(r.status_code, 200)
        self.assertEqual((self.a.ganhei, self.a.como), (False, "fora"))
        self.assertEqual([(p["conferido"], p["ganhou"], p["placar"]) for p in r.json()["pontos"]], [(True, False, [0, 0]), (False, True, [0, 1]), (False, None, [1, 1])])
        self.assertIn("conferido", r.json()["fita"])
        self.tocar(self.a, ganhei="", como="")                 # tocar de novo desfaz
        self.assertIsNone(self.a.ganhei)

    def test_mudanca_que_e_so_do_ponto_nao_mexe_nos_outros(self):
        self.analisar([achado(n) for n in range(60)])
        for campos in ({"como": "rede"}, {"u": "0.3", "v": "0.4"}):
            with CaptureQueriesContext(connection) as q:
                r = self.tocar(self.a, **campos)
            self.assertEqual(list(r.json()), ["ponto"])
            self.assertLess(len(r.content), 2000)
            self.assertEqual(sum("UPDATE" in x["sql"] for x in q), 1)
        # e o que volta é o que a lista inteira diria
        na_lista = next(p for p in self.client.get(reverse("conferir_pontos", args=[self.filme.pk])).context["pontos"] if p["id"] == self.a.pk)
        self.assertEqual({**na_lista, **r.json()["ponto"]}, na_lista)

    def test_trocar_o_vencedor_muda_o_placar_de_todos_e_so_grava_quem_mudou(self):
        self.analisar([achado(n) for n in range(60)])
        with CaptureQueriesContext(connection) as q:
            r = self.tocar(self.a, ganhei="0")
        self.assertEqual([p["placar"] for p in r.json()["pontos"][:3]], [[0, 0], [0, 1], [1, 1]])
        self.assertEqual(sum("UPDATE" in x["sql"] for x in q), 1)                       # ninguém mudou de set nem de lado

    def test_corrigir_nao_apaga_o_que_a_imagem_disse(self):
        self.tocar(self.a, ganhei="1", como="winner")
        self.assertEqual((self.a.ganhei, self.a.perdeu, self.a.como_visto), (True, 0, "fora"))
        self.assertEqual(mapa.acerto(self.ana), {"quem": [0, 1], "como": [0, 0]})
        self.tocar(self.b, ganhei="1", como="rede")
        self.assertEqual(mapa.acerto(self.ana), {"quem": [1, 2], "como": [0, 1]})
        self.tocar(self.c, ganhei="1")                         # sem palpite não conta como acerto nem erro
        self.assertEqual(mapa.acerto(self.ana)["quem"], [1, 2])

    def test_marcar_onde_caiu_e_tirar_da_conta(self):
        self.tocar(self.a, u="0.25", v="0.5")
        self.assertEqual(self.a.caiu, {"u": 0.25, "v": 0.5})
        self.tocar(self.a, vale="0")
        self.assertEqual(self.client.get(reverse("dados_do_mapa")).json()["todos"], 2)

    def test_comeco_de_set_marcado_a_mao_mantem_as_viradas_que_ja_havia(self):
        SetJogado.objects.create(partida=self.jogo, numero=1, meus=0, dele=1)
        Video.objects.filter(pk=self.filme.pk).update(ate_set=3)
        self.analisar([achado(n) for n in range(3)])
        self.tocar(self.c, abre_set="1")
        self.assertEqual([p.do_set for p in self.filme.pontos.all()], [1, 2, 3])

    def test_recusa_o_que_nao_faz_sentido(self):
        for ruim in ({}, {"ganhei": "talvez"}, {"como": "milagre"}, {"u": "2", "v": "0"}, {"u": "nan", "v": "0"}, {"u": "0.5"}):
            self.assertEqual(self.tocar(self.a, **ruim).status_code, 400, ruim)
        self.assertIsNone(self.a.lugar)

    def test_tela_nao_afirma_o_que_e_palpite(self):
        r = self.client.get(reverse("video", args=[self.filme.pk]))
        self.assertContains(r, "3 pontos para conferir")
        self.assertContains(r, "sem conferir", 3)

    def test_marcar_um_ponto_que_faltou(self):
        url = reverse("novo_ponto", args=[self.filme.pk])
        self.assertEqual(self.client.post(url, {"ini": 40, "fim": 45}).status_code, 409)           # o vídeo inteiro não está mais aqui
        (self.filme.pasta / "clip.mp4").write_bytes(b"x")
        with mock.patch("jogo.telas_pontos.recortar", return_value=True):
            for ruim in ({"ini": 5, "fim": 4}, {"ini": -1, "fim": 4}, {"ini": 1, "fim": 900}, {"ini": "nan", "fim": 4}, {"ini": 1}):
                self.assertEqual(self.client.post(url, ruim).status_code, 400, ruim)
            self.assertEqual(self.client.post(url, {"ini": 2.5, "fim": 5}).status_code, 409, "já existe um ponto ali")
            r = self.client.post(url, {"ini": 40, "fim": 45})
        novo = self.filme.pontos.get(a_mao=True)
        self.assertIn(f"ponto={novo.pk}", r.json()["ir"])
        self.assertEqual((novo.ini, novo.meu_lado, novo.palpite), (40, 0, None))
        with mock.patch("jogo.telas_pontos.recortar", return_value=False):
            self.assertEqual(self.client.post(url, {"ini": 60, "fim": 65}).status_code, 400)
        self.assertEqual(self.filme.pontos.count(), 4)


class Zonas(SimpleTestCase):
    def test_a_mao_diz_o_nome_do_lado(self):
        self.assertEqual([mapa.nome_da_ala(a, "D") for a in mapa.ALAS], ["backhand", "meio", "forehand"])
        self.assertEqual([mapa.nome_da_ala(a, "C") for a in mapa.ALAS], ["forehand", "meio", "backhand"])
        self.assertEqual([mapa.nome_da_ala(a, "") for a in mapa.ALAS], list(mapa.ALAS))

    def test_zona_e_titulo(self):
        self.assertEqual(mapa.zona({"u": 0.0, "v": 1.0}), ("longa", "esquerda"))
        self.assertEqual(mapa.zona({"u": 0.5, "v": 0.1}), ("curta", "meio"))
        self.assertEqual(mapa.titulo("longa", "esquerda", "D", False), "Bola longa no seu backhand")
        self.assertEqual(mapa.titulo("media", "esquerda", "", True), "Bola média na esquerda do adversário")
        self.assertEqual(mapa.titulo("curta", "meio", "D", False), "Bola curta no meio")


class ComMapa(ComPontos):
    def criar(self, n, ganhou=False, u=0.1, v=0.9, saquei=False, filme=None, **outros):
        """n pontos em que estou no lado 0; a última bola caiu do lado de quem perdeu."""
        perdeu = 1 if ganhou else 0
        campos = {"como_visto": "fora", "certeza": 0.9, "saca": 0 if saquei else 1, "quiques": [quicou(1 - perdeu, 0.5, 0.5), quicou(perdeu, u, v)], **outros}
        return [Ponto.objects.create(video=filme or self.filme, ini=k, fim=k + 1, meu_lado=0, perdeu=perdeu, **campos) for k in range(n)]

    def resumo(self, **filtros):
        return mapa.montar(self.ana, "D", **filtros)


class Rapidez(ComMapa):
    def test_as_telas_que_so_mostram_a_frase_dizem_o_mesmo_que_o_mapa(self):
        self.criar(9)
        self.criar(5, ganhou=True)
        inteiro = self.resumo()["perdi"]
        so_a_frase = mapa.so_perdi(self.ana, "D")
        self.assertEqual(len(inteiro["pontos"]), 9)
        self.assertEqual(so_a_frase, {**inteiro, "pontos": [{"zona": p["zona"], "lugar": p["lugar"]} for p in inteiro["pontos"]]})
        self.assertEqual(inteiro["pontos"][0]["clipe"], reverse("clipe_do_ponto", args=[inteiro["pontos"][0]["id"]]))
        self.assertEqual(inteiro["pontos"][0]["capa"], reverse("capa_do_ponto", args=[inteiro["pontos"][0]["id"]]))

    def test_mais_pontos_nao_fazem_mais_perguntas_ao_banco(self):
        self.entrar(self.ana)
        contar = lambda: {nome: self.perguntas(nome) for nome in ("partidas", "mapa", "dados_do_mapa", "evolucao")}
        self.criar(2)
        poucos = contar()
        for n in range(4):
            self.criar(20, ganhou=n == 3, filme=self.video(self.partida(self.ana), "pronto"))
        self.assertEqual(contar(), poucos)

    def perguntas(self, nome):
        self.client.get(reverse(nome))
        with CaptureQueriesContext(connection) as q:
            self.assertEqual(self.client.get(reverse(nome)).status_code, 200)
        return len(q)

    def test_o_mapa_viaja_apertado(self):
        self.entrar(self.ana)
        self.criar(40)
        solto, apertado = (self.client.get(reverse("dados_do_mapa"), headers=h) for h in ({}, {"Accept-Encoding": "gzip"}))
        self.assertEqual(gzip.decompress(apertado.content), solto.content)
        self.assertLess(len(apertado.content), len(solto.content) / 5)


class TipoDeMapa(ComMapa):
    def ler(self, nome):
        with open(finders.find(f"jogo/{nome}"), encoding="utf-8") as f:
            return f.read()

    def test_a_tela_oferece_os_tipos_que_a_mesa_sabe_desenhar(self):
        self.entrar(self.ana)
        self.criar(1)
        pagina = self.client.get(reverse("mapa")).content.decode()
        tipos = re.search(r"const TIPOS = {(.*?)}", self.ler("mesao.js"))[1]
        self.assertEqual(re.findall(r'name="tipo" value="(\w+)"', pagina), re.findall(r"(\w+):", tipos))
        self.assertEqual(re.findall(r"(\w+):", tipos), ["bolas", "bolinhas", "manchas"])
        # os dados não sabem do tipo: trocar o desenho não troca nenhuma conta
        self.assertNotIn("tipo", self.client.get(reverse("dados_do_mapa")).json())

    def test_as_cores_das_manchas_sao_as_da_legenda(self):
        degraus = re.search(r"const DEGRAUS = \[(.*?)\];", self.ler("mesao.js"))[1]
        nas_manchas = ["#" + "".join(c) for c in re.findall(r"0x(\w\w), 0x(\w\w), 0x(\w\w)", degraus)]
        self.assertEqual(nas_manchas, re.findall(r"\.regua i:nth-of-type\(\d\){--d:\d+px;--c:(#\w{6})}", self.ler("estilo.css")))
        self.assertEqual(len(nas_manchas), 5)


class Mapa(ComMapa):
    def test_as_tres_situacoes(self):
        self.criar(7)
        self.criar(4, u=0.9, v=0.1, saquei=True, como_visto="rede")
        self.criar(3, quiques=[quicou(0, 0.5, 0.5)], saquei=True, como_visto="rede")      # só quicou do meu lado: errei o saque
        self.criar(2, u=0.5, v=0.5)
        self.criar(5, ganhou=True)
        d = self.resumo()["perdi"]
        self.assertEqual([(s["titulo"], s["n"], s["pct"]) for s in d["situacoes"]],
                         [("Bola longa no seu backhand", 7, 44), ("Bola curta no seu forehand", 4, 25), ("Erro no seu saque", 3, 19)])
        self.assertEqual(d["situacoes"][0]["detalhe"], "7 para fora; 7 recebendo o saque")
        self.assertTrue(d["conclui"] and d["destaca"])
        self.assertEqual((d["total"], d["conferidos"], d["erros_de_saque"], d["sem_lugar"]), (16, 0, 3, 0))
        self.assertEqual(self.resumo()["ganhei"]["zonas"], {"longa-esquerda": {"n": 5, "pct": 100}})

    def test_com_poucos_pontos_nao_conclui(self):
        self.criar(5)
        d = self.resumo()["perdi"]
        self.assertFalse(d["conclui"])
        self.assertEqual(d["faltam"], mapa.MINIMO_PARA_CONCLUIR - 5)

    def test_diferenca_pequena_pode_ser_acaso(self):
        for k in range(9):
            self.criar(2 + (k == 0), u=(k % 3 + 0.5) / 3, v=(k // 3 + 0.5) / 3)
        d = self.resumo()["perdi"]
        self.assertTrue(d["conclui"])
        self.assertFalse(d["destaca"])
        self.assertEqual(len(d["situacoes"]), 1)               # as outras têm menos de 3 pontos

    def test_ponto_sem_palpite_fica_de_fora_e_e_contado(self):
        self.criar(2, certeza=0.2)
        d = self.resumo()
        self.assertEqual((d["perdi"]["total"], d["ganhei"]["total"], d["sem_palpite"], d["por_conferir"]), (0, 0, 2, 2))

    def test_filtros(self):
        outro = Adversario.objects.create(dono=self.ana, nome="Bruna", mao="C")
        velha = Partida.objects.create(dono=self.ana, adversario=outro, data=date.today() - timedelta(days=60))
        filme = self.video(velha, "pronto", meu_lado=1)
        self.criar(3, do_set=1)
        self.criar(2, do_set=2, saquei=True)
        self.criar(4, filme=filme, ganhei=False)
        conta = lambda **f: self.resumo(**f)["perdi"]["total"]
        self.assertEqual(conta(), 9)
        self.assertEqual((conta(partida=self.jogo), conta(contra=outro), conta(dias=30)), (5, 4, 5))
        self.assertEqual((conta(do_set=2), conta(fase="saque"), conta(fase="recepcao"), conta(conferidos=True)), (2, 2, 7, 4))
        self.entrar(self.ana)
        url = reverse("dados_do_mapa")
        self.assertEqual(self.client.get(url, {"contra": outro.pk, "set": "1", "dias": "90"}).json()["perdi"]["total"], 4)
        self.assertEqual(self.client.get(url, {"set": "x", "dias": "-3", "fase": "nada", "contra": ""}).json()["perdi"]["total"], 9)
        self.assertContains(self.client.get(reverse("mapa"), {"partida": self.jogo.pk}), "Só a partida de")

    def test_nos_ganhos_a_mao_e_a_do_adversario(self):
        outro = Adversario.objects.create(dono=self.ana, nome="Bruna", mao="C")
        filme = self.video(Partida.objects.create(dono=self.ana, adversario=outro), "pronto", meu_lado=1)
        self.criar(12, ganhou=True, filme=filme)
        d = self.resumo(contra=outro)["ganhei"]
        self.assertEqual(d["situacoes"][0]["titulo"], "Bola longa no forehand do adversário")
        self.criar(1, ganhou=True)                             # com adversários de mãos diferentes ou desconhecidas, só esquerda e direita
        self.assertEqual(self.resumo()["ganhei"]["situacoes"][0]["titulo"], "Bola longa na esquerda do adversário")

    def test_sem_nenhum_ponto_a_tela_explica(self):
        self.entrar(self.ana)
        self.assertContains(self.client.get(reverse("mapa")), "O mapa nasce dos seus vídeos")


class Manchete(ComMapa):
    """A frase que abre as telas só afirma o que os números deixam."""
    def dita(self, lado="perdi", **filtros):
        return self.resumo(**filtros)[lado]["manchete"]

    def test_diz_o_lugar_quando_ele_se_destaca(self):
        self.criar(9)
        self.criar(3, u=0.9, v=0.1, ganhei=False)
        self.assertEqual(self.dita(), {"titulo": "Você perde mais em bola longa no seu backhand", "zona": "longa-esquerda", "texto": "9 dos 12 pontos que você perdeu. Contando 9 palpites."})

    def test_nao_afirma_com_pouco_ou_espalhado(self):
        self.assertEqual(self.dita()["titulo"], "Onde você perde pontos?")
        self.criar(5)
        self.assertEqual((self.dita()["titulo"], self.dita()["zona"]), ("O mapa está começando: 5 pontos", ""))
        self.assertIn("Com mais 7 pontos", self.dita()["texto"])
        self.criar(4, u=0.5, v=0.5)
        self.criar(4, u=0.9, v=0.1)
        self.assertEqual((self.dita()["titulo"], self.dita()["zona"]), ("Você perde pontos pela mesa toda", ""))

    def test_quando_nenhum_foi_perdido(self):
        self.criar(3, certeza=0.1)
        self.assertEqual(self.dita()["titulo"], "Falta dizer quem ganhou os pontos")
        Ponto.objects.all().delete()
        self.criar(3, ganhou=True)
        self.assertEqual(self.dita()["texto"], "Pelos palpites, você ganhou todos. Confira os pontos para ter certeza.")

    def test_erro_no_saque_tambem_vira_frase(self):
        self.criar(12, quiques=[quicou(0, 0.5, 0.5)], saquei=True, ganhei=False)
        self.assertEqual(self.dita(), {"titulo": "Você perde mais errando o próprio saque", "zona": "saque", "texto": "12 dos 12 pontos que você perdeu. Todos conferidos por você."})

    def test_a_entrada_a_partida_e_o_confronto_usam_so_os_pontos_da_pessoa(self):
        self.criar(12)
        beto = self.conta("beto@teste.com", "Beto")
        do_beto = self.partida(beto, "Ana")
        filme = self.video(do_beto, "pronto", meu_lado=1)
        self.criar(15, u=0.9, v=0.1, filme=filme)
        frase = "Você perde mais em bola longa no seu backhand"
        self.entrar(self.ana)
        for tela in (reverse("partidas"), reverse("partida", args=[self.jogo.pk]), reverse("mapa")):
            r = self.client.get(tela)
            self.assertContains(r, frase)
        self.assertEqual(len(self.client.get(reverse("partidas")).context["calor"]["lugares"]), 12)
        self.assertContains(self.client.get(reverse("adversario", args=[self.jogo.adversario_id])), f"Contra {self.jogo.adversario}, você perde mais em bola longa no seu backhand")
        self.entrar(beto)
        self.assertEqual(len(self.client.get(reverse("partidas")).context["calor"]["lugares"]), 15)


class AntesEAgora(ComMapa):
    def em(self, dias, n, **como):
        """n pontos perdidos numa partida de tantos dias atrás."""
        jogo = Partida.objects.create(dono=self.ana, adversario=self.jogo.adversario, data=date.today() - timedelta(days=dias))
        self.criar(n, filme=self.video(jogo, "pronto", meu_lado=1), **como)

    def test_so_diz_que_mudou_quando_nao_parece_acaso(self):
        self.em(90, 14)
        self.em(60, 4, u=0.5, v=0.5)
        self.em(20, 16, u=0.9, v=0.1)
        d = mapa.antes_e_agora(self.ana, "D")
        self.assertEqual([(p["nome"], p["partidas"], p["total"]) for p in d["partes"]], [("antes", 2, 18), ("agora", 1, 16)])
        self.assertIn(d["titulo"], ("Bola curta no seu forehand: de 0% para 100%",))
        self.assertIn("Essa parte das suas perdas cresceu.", d["texto"])

    def test_diferenca_pequena_nao_vira_afirmacao(self):
        self.em(90, 8), self.em(80, 6, u=0.5, v=0.5)
        self.em(20, 6), self.em(10, 8, u=0.5, v=0.5)
        self.assertEqual(mapa.antes_e_agora(self.ana, "D")["titulo"], "Ainda não dá para dizer que mudou")

    def test_sem_pontos_dos_dois_lados_nao_compara(self):
        self.assertIsNone(mapa.antes_e_agora(self.ana, "D"))
        self.em(90, 5), self.em(20, 40)
        self.assertIsNone(mapa.antes_e_agora(self.ana, "D"))

    def test_a_tela_mostra_as_duas_mesas(self):
        self.em(90, 14), self.em(20, 14, u=0.9, v=0.1)
        for p in Partida.objects.filter(dono=self.ana, sets=None):
            SetJogado.objects.create(partida=p, numero=1, meus=5, dele=11)
        self.entrar(self.ana)
        r = self.client.get(reverse("evolucao"))
        self.assertContains(r, 'data-calor="calor-antes"')
        self.assertContains(r, 'data-calor="calor-agora"')

    def test_conta_do_acaso(self):
        self.assertAlmostEqual(mapa.trocou_por_acaso(3, 4, 1, 4), 0.4857, places=3)          # exemplo clássico do teste de Fisher (as xícaras de chá)
        self.assertEqual(mapa.trocou_por_acaso(5, 10, 5, 10), 1.0)

    def test_a_conta_do_acaso_da_o_mesmo_que_a_conta_exata(self):
        for de in range(0, 9):
            for em in range(0, 9):
                for a in range(de + 1):
                    for b in range(em + 1):
                        chance = {x: Fraction(comb(de, x) * comb(em, a + b - x), comb(de + em, a + b)) for x in range(max(0, a + b - em), min(de, a + b) + 1)}
                        certa = sum(c for c in chance.values() if c <= chance[a])
                        self.assertAlmostEqual(mapa.trocou_por_acaso(a, de, b, em), float(certa), places=12, msg=(a, de, b, em))

    def test_as_contas_do_acaso_aguentam_anos_de_pontos(self):
        self.assertAlmostEqual(mapa.por_acaso(2, 2), 1 / 9)                     # as duas bolas na mesma zona: 9 vezes 1/81
        self.assertAlmostEqual(mapa.por_acaso(5, 12), 0.0615, places=3)
        self.assertEqual(mapa.por_acaso(1100, 10000), 1.0)
        self.assertLess(mapa.por_acaso(1400, 10000), 1e-9)
        self.assertEqual(mapa.trocou_por_acaso(500, 5000, 500, 5000), 1.0)
        self.assertEqual(mapa.trocou_por_acaso(0, 5000, 5000, 5000), 0.0)


class PerdasETaxa(ComMapa):
    """Onde se juntam mais perdas e onde cada bola custa mais são perguntas diferentes."""
    def cair(self, n, onde, perdidas):
        """n bolas que caíram do meu lado em `onde`; em `perdidas` delas o ponto acabou ali. Nas outras, eu devolvi e ganhei."""
        self.criar(perdidas, u=onde[0], v=onde[1])
        self.criar(n - perdidas, ganhou=True, quiques=[quicou(1, 0.5, 0.5), quicou(0, *onde), quicou(1, 0.5, 0.5)])

    def test_zona_muito_atacada_nao_e_a_de_maior_taxa(self):
        self.cair(120, (0.1, 0.9), 18)
        self.cair(14, (0.9, 0.1), 10)
        d = self.resumo()["perdi"]
        self.assertEqual((d["manchete"]["zona"], d["taxa"]["zona"]), ("longa-esquerda", "curta-direita"))
        self.assertIn("Das 120 bolas vistas caindo ali, 18 acabaram em ponto perdido.", d["manchete"]["texto"])
        self.assertIn("Bola curta no seu forehand: das 14 bolas que caíram ali, 10 acabaram em ponto perdido (71%). No resto da mesa, 18 de 120 (15%).", d["taxa"]["texto"])
        self.entrar(self.ana)
        r = self.client.get(reverse("treino"))
        self.assertContains(r, "18 dos 28 pontos que você perdeu")
        self.assertContains(r, "Onde cada bola custa mais")
        self.assertContains(r, "?foco=curta-direita")

    def test_poucas_bolas_nao_viram_taxa(self):
        self.cair(120, (0.1, 0.9), 18)
        self.cair(4, (0.9, 0.1), 4)
        self.assertEqual(self.resumo()["perdi"]["taxa"]["zona"], "")

    def test_a_taxa_so_conta_o_que_a_imagem_mediu(self):
        self.criar(3)
        self.criar(2, lugar={"u": 0.1, "v": 0.9, "de": "eu"})                     # marcado à mão: aumenta as perdas, não as bolas vistas
        self.criar(2, saquei=True, quiques=[quicou(0, 0.1, 0.9)], como_visto="rede")      # o quique do meu saque não é bola que eu tive de jogar
        d = self.resumo()["perdi"]
        self.assertEqual((d["zonas"]["longa-esquerda"]["n"], d["taxa"]["zonas"]), (5, {"longa-esquerda": {"acabaram": 3, "bolas": 3}}))

    def test_sem_ver_onde_caiu_nao_aponta_lugar(self):
        self.criar(3)
        self.criar(15, quiques=[])
        d = self.resumo()["perdi"]
        self.assertEqual((d["destaca"], d["manchete"]["titulo"], d["manchete"]["zona"]), (False, "Falta ver onde a bola caiu", ""))
        self.assertIn("Em 15 deles não deu para ver onde a bola caiu.", d["manchete"]["texto"])
        self.entrar(self.ana)
        r = self.client.get(reverse("treino"))
        self.assertContains(r, "ainda pode ser acaso")
        self.assertContains(r, "Em 15 não deu para ver onde a bola caiu.")

    def test_erro_de_saque_nao_entra_na_conta_das_zonas(self):
        for k in range(9):
            self.criar(2, u=(k % 3 + 0.5) / 3, v=(k // 3 + 0.5) / 3)
        self.criar(3, u=0.1, v=0.9)
        antes = self.resumo()["perdi"]["destaca"]
        self.criar(4, saquei=True, quiques=[quicou(0, 0.5, 0.5)])                 # 5 na zona e 4 no saque: nenhum se destaca, e o saque não muda a conta da mesa
        d = self.resumo()["perdi"]
        self.assertEqual((antes, d["destaca"], d["com_lugar"], d["erros_de_saque"]), (False, False, 21, 4))
        self.criar(16, saquei=True, quiques=[quicou(0, 0.5, 0.5)])
        self.assertEqual(self.resumo()["perdi"]["manchete"]["zona"], "saque")

    def test_treino_nao_conta_perda_sem_lugar_como_se_fosse_em_outro(self):
        self.criar(6)
        self.criar(6, quiques=[])
        self.criar(8, ganhou=True)
        pontos = mapa.buscar(self.ana)
        self.assertEqual(treino.contar(pontos, "longa-esquerda"), (6, 14))
