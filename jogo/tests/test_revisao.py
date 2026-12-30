"""A revisão inteligente: por que um ponto merece ser olhado, o que a análise deixou fora da conta, unir, dividir, desfazer e o painel de qualidade."""
import json
from unittest import mock

from django.urls import reverse

from jogo import contagem, duvidas, recortes, telas_pontos
from jogo.models import Correcao, Ponto, SetJogado, Video

from .test_pontos import ComPontos, achado


def rali(n, saca, **outros):
    """Um ponto com troca de bola, que a ordem dos saques não tira sozinha."""
    a = achado(n, saca=saca, quiques=[saca, 1 - saca, saca, 1 - saca])
    a["batidas"] = [[a["ini"] + 20 * k, (saca + k) % 2] for k in range(4)]
    return {**a, "trocado": False, **outros}


def devolvida(n, saca):
    return {**achado(n, saca=saca), "trocado": False}


class Revisao(ComPontos):
    def setUp(self):
        super().setUp()
        (self.filme.pasta / "clip.mp4").write_bytes(b"x")
        self.entrar(self.ana)

    def ler(self):
        video = Video.objects.get(pk=self.filme.pk)
        return telas_pontos.listar(video)

    def textos(self, n):
        return " ".join(m["texto"] for m in self.ler()[n]["motivos"])

    def mandar(self, rota, pk, **dados):
        def corta(ponto):
            ponto.clipe.write_bytes(b"novo")
            return True
        with mock.patch.object(telas_pontos, "recortar", side_effect=corta):
            return self.client.post(reverse(rota, args=[pk]), dados)

    def em_ordem(self, quantos=16, **outros):
        return [rali(n, contagem.vez(n), **outros) for n in range(quantos)]


class Descartados(Revisao):
    def analisar_com(self, pontos, descartados):
        (self.filme.pasta / "pontos.json").write_text(json.dumps({"fps": 30, "posicoes": {}, "pontos": pontos, "descartados": descartados}))
        contagem.guardar(Video.objects.get(pk=self.filme.pk))
        return list(self.filme.pontos.all())

    def test_ficam_guardados_com_o_motivo_e_a_pessoa_decide(self):
        a, b = self.analisar_com([achado(0)], [{**achado(1), "descarte": "devolvida"}])
        self.assertEqual((a.vale, b.vale, b.descarte, b.vale_dito), (True, False, "devolvida", False))
        self.assertFalse(self.ler()[1]["suspeito"])                                                # quase sempre a análise acerta: fica no filtro, não na fila
        self.assertIn("devolvida a quem ia sacar", self.textos(1))
        self.assertEqual({p.pk for p in recortes.com_recorte(self.filme)}, {a.pk, b.pk})          # dá para assistir antes de decidir
        self.mandar("salvar_ponto", b.pk, vale=1)
        a, b = self.analisar_com([achado(0)], [{**achado(1), "descarte": "devolvida"}])
        self.assertEqual((b.vale, b.descarte, b.vale_dito), (True, "devolvida", True))             # a análise nova não desdiz a pessoa
        self.assertFalse([m for m in self.ler()[1]["motivos"] if m["tipo"] == "deteccao"])

    def test_dizer_que_nao_foi_ponto_mesmo_tira_da_fila(self):
        _, b = self.analisar_com([achado(0)], [{**achado(1), "descarte": "quicada"}])
        self.mandar("salvar_ponto", b.pk, vale=0)
        self.assertEqual((self.ler()[1]["motivos"], self.filme.pontos.all()[1].vale_dito), ([], True))

    def test_conferido_nunca_sai_da_conta_sozinho(self):
        a, b = self.analisar([achado(0), achado(1)])
        Ponto.objects.filter(pk=b.pk).update(ganhei=True)
        a, b = self.analisar_com([], [{**achado(0), "descarte": "devolvida"}, {**achado(1), "descarte": "devolvida"}])
        self.assertEqual((a.vale, b.vale, b.ganhei), (False, True, True))
        a, b = self.analisar_com([achado(0), achado(1)], [])                                       # a conta melhorou: o que ninguém decidiu volta
        self.assertEqual((a.vale, a.descarte), (True, ""))


class Motivos(Revisao):
    def test_partida_em_ordem_nao_tem_duvida_de_deteccao(self):
        self.analisar(self.em_ordem())
        self.assertFalse([p for p in self.ler() if any(m["tipo"] == "deteccao" for m in p["motivos"])])

    def test_ponto_que_sobra_pela_ordem_dos_saques(self):
        jogo = self.em_ordem()
        jogo.insert(5, {**devolvida(5, 1 - contagem.vez(5))})
        self.analisar([{**p, "ini": 60 + 300 * n, "fim": 180 + 300 * n} for n, p in enumerate(jogo)])
        sobra = [n for n, p in enumerate(self.ler()) if any(m["peso"] == 6 for m in p["motivos"])]
        self.assertEqual(sobra, [5])
        self.assertEqual(self.ler()[5]["motivos"][0]["sugestao"]["campos"], {"vale": 0})
        self.assertTrue(self.filme.pontos.all()[5].vale)                                            # é só sugestão

    def test_ponto_que_falta(self):
        jogo = self.em_ordem()
        del jogo[4:6]
        self.analisar(jogo)
        self.assertIn("faltam 2 pontos antes", self.textos(4))

    def test_saque_mal_visto_sugere_e_a_pessoa_vence(self):
        jogo = self.em_ordem()
        jogo[6]["saca"] = 1 - jogo[6]["saca"]
        pontos = self.analisar(jogo)
        m = next(m for m in self.ler()[6]["motivos"] if m["tipo"] == "placar")
        self.assertIn("era a vez de Pedro sacar", m["texto"])
        self.assertEqual(m["sugestao"]["campos"], {"saque_dito": "ele"})
        self.assertEqual(self.filme.pontos.all()[6].saque_dito, "")
        self.mandar("salvar_ponto", pontos[6].pk, saque_dito="eu")                                 # ela viu que foi ela, contra a ordem
        self.assertFalse([m for m in self.ler()[6]["motivos"] if m["sugestao"]])
        self.assertEqual(self.filme.pontos.all()[6].saque_dito, "eu")

    def test_sem_ordem_confiavel_as_regras_calam(self):
        self.analisar([rali(n, (n * 7 // 3) % 2) for n in range(16)])
        self.assertFalse(any("ordem dos saques" in m["texto"] for p in self.ler() for m in p["motivos"]))
        self.analisar(self.em_ordem(6))
        self.assertIsNone(duvidas.ordem(self.filme, list(self.filme.pontos.all())))

    def test_passou_do_placar_informado(self):
        SetJogado.objects.create(partida=self.jogo, numero=1, meus=2, dele=11)
        jogo = self.em_ordem(3, certeza=0.9)                                                        # os três parecem meus: um está errado
        jogo[1]["certeza"], jogo[2]["certeza"] = 0.6, 0.7
        pontos = self.analisar(jogo)
        self.assertEqual(["1 ponto seu a mais" in self.textos(n) for n in range(3)], [False, True, True])
        self.mandar("salvar_ponto", pontos[1].pk, ganhei=0)
        self.assertFalse(any("a mais" in self.textos(n) for n in range(3)))
        SetJogado.objects.update(meus=11)                                                           # vídeo parcial: faltar ponto não acusa nenhum
        self.assertFalse(any("a mais" in self.textos(n) for n in range(3)))

    def test_o_set_ja_teria_acabado(self):
        self.analisar(self.em_ordem(13))
        self.assertIn("O set já teria acabado em 11 a 0", self.textos(11))
        self.assertNotIn("acabado", self.textos(12))

    def test_troca_de_lado_fora_de_hora(self):
        self.analisar([*self.em_ordem(3), rali(3, 0, trocado=True)])
        m = self.ler()[3]["motivos"][0]
        self.assertIn("trocaram de lado aqui, mas o set continua", m["texto"])
        self.assertEqual(m["sugestao"]["campos"], {"abre_set": 1})
        Video.objects.filter(pk=self.filme.pk).update(ate_set=2)
        contagem.recontar(Video.objects.get(pk=self.filme.pk))
        self.assertNotIn("trocaram de lado", self.textos(3))

    def test_no_set_decisivo_a_troca_e_aos_cinco(self):
        for antes, avisa in ((5, False), (3, True)):
            with self.subTest(antes=antes):
                self.filme.pontos.all().delete()
                Video.objects.filter(pk=self.filme.pk).update(do_set=5, ate_set=5)
                self.analisar([*self.em_ordem(antes), rali(antes, 0, trocado=True)])
                self.assertEqual("a troca é aos 5" in self.textos(antes), avisa)

    def test_trecho_partido_e_trecho_com_dois(self):
        a, b, c = rali(0, 0), rali(1, 0), rali(2, 1)
        b.update(ini=a["fim"] + 15, fim=a["fim"] + 100)
        c["quiques"][-1]["quadro"] = c["batidas"][-1][0] + 150
        pontos = self.analisar([a, b, c])
        lista = self.ler()
        self.assertEqual(lista[1]["motivos"][0]["sugestao"], {"rotulo": "Unir com o anterior", "acao": "unir", "de": pontos[0].pk})
        self.assertEqual(lista[2]["motivos"][0]["sugestao"]["acao"], "dividir")

    def test_o_que_a_pessoa_conferiu_deixa_de_ser_suspeito(self):
        p = self.analisar([achado(0, certeza=0.1)])[0]
        self.assertTrue(self.ler()[0]["suspeito"])
        self.mandar("salvar_ponto", p.pk, ganhei=1)
        self.assertEqual((self.ler()[0]["suspeito"], self.ler()[0]["motivos"]), (False, []))


class Corrigir(Revisao):
    def estado(self):
        return [(p.pk, p.ini, p.fim, p.ganhei, p.como, p.saque_dito, p.vale, p.vale_dito, p.descarte, p.abre_set, p.do_set) for p in self.filme.pontos.all()]

    def test_unir_e_desfazer(self):
        a, b, c = self.analisar([achado(0, saca=0, perdeu=1), achado(1, saca=1, perdeu=0), achado(2)])
        for p in (a, b):
            p.clipe.write_bytes(b"velho")
        self.mandar("salvar_ponto", a.pk, saque_dito="eu")
        self.mandar("salvar_ponto", b.pk, ganhei=0, como="rede")
        antes = self.estado()
        r = self.mandar("unir_pontos", a.pk).json()
        novo = Ponto.objects.get(pk=r["foco"])
        self.assertEqual((novo.ini, novo.fim, novo.saca, novo.perdeu, novo.ganhei, novo.como, novo.saque_dito, novo.vale), (a.ini, b.fim, 0, 0, False, "rede", "eu", True))
        self.assertEqual(([p["id"] for p in r["pontos"]], len(novo.golpes), novo.clipe.is_file()), ([novo.pk, c.pk], 4, True))
        self.assertEqual(self.mandar("salvar_ponto", a.pk, vale=1).status_code, 409)                 # o pedaço antigo já não se mexe sozinho
        clipe = novo.clipe
        self.assertEqual(self.mandar("desfazer", self.filme.pk).status_code, 200)
        self.assertEqual((self.estado(), clipe.exists(), a.clipe.read_bytes()), (antes, False, b"velho"))

    def test_dividir_e_desfazer(self):
        a = self.analisar([rali(0, 0)])[0]
        self.mandar("salvar_ponto", a.pk, ganhei=1, como="winner")
        antes = self.estado()
        r = self.mandar("dividir_ponto", a.pk, t=a.ini + 1).json()
        um, dois = self.filme.pontos.filter(vale=True)
        self.assertEqual((um.fim, dois.ini, um.saca, um.ganhei, dois.ganhei, dois.como, r["foco"]), (a.ini + 1, a.ini + 1, 0, None, True, "winner", um.pk))
        self.assertEqual(len(um.golpes) + len(dois.golpes), len(a.golpes))
        self.mandar("desfazer", self.filme.pk)
        self.assertEqual(self.estado(), antes)

    def test_analisar_de_novo_nao_separa_o_que_foi_unido_nem_junta_o_que_foi_dividido(self):
        jogo = [achado(0, saca=0), achado(1, saca=1, perdeu=0), rali(2, 0)]
        a, _, c = self.analisar(jogo)
        unido = self.mandar("unir_pontos", a.pk).json()["foco"]
        self.mandar("dividir_ponto", c.pk, t=c.ini + 1)
        antes = [(p["id"], p["ini"], p["fim"]) for p in self.ler()]
        self.analisar(jogo)
        self.assertEqual([(p["id"], p["ini"], p["fim"]) for p in self.ler()], antes)
        p = Ponto.objects.get(pk=unido)
        self.assertEqual((p.saca, p.perdeu, len(p.golpes)), (0, 0, 4))                              # o saque do primeiro, o fim do segundo

    def test_se_o_recorte_falha_nada_muda(self):
        a, _ = self.analisar([achado(0), achado(1)])
        antes = self.estado()
        with mock.patch.object(telas_pontos, "recortar", return_value=False):
            for rota, dados in (("unir_pontos", {}), ("dividir_ponto", {"t": a.ini + 1})):
                self.assertEqual(self.client.post(reverse(rota, args=[a.pk]), dados).status_code, 400)
        self.assertEqual((self.estado(), Correcao.objects.count()), (antes, 0))

    def test_pedidos_sem_sentido(self):
        a, b = self.analisar([achado(0), achado(1)])
        self.assertEqual(self.mandar("unir_pontos", b.pk).status_code, 400)
        for t in ("", "nan", "inf", "x", a.ini, a.fim, a.fim + 9):
            self.assertEqual(self.mandar("dividir_ponto", a.pk, t=t).status_code, 400, t)
        self.assertEqual(self.mandar("desfazer", self.filme.pk).status_code, 409)
        (self.filme.pasta / "clip.mp4").unlink()
        for rota in ("unir_pontos", "dividir_ponto"):
            self.assertEqual(self.mandar(rota, a.pk, t=a.ini + 1).status_code, 409)

    def test_desfazer_cada_toque_na_ordem(self):
        a, b, c = self.analisar([achado(0), achado(1), achado(2)])
        vistos = [self.estado()]
        for pk, dados in ((a.pk, {"ganhei": 1}), (b.pk, {"abre_set": 1}), (c.pk, {"vale": 0}), (a.pk, {"saque_dito": "ele"}), (a.pk, {"ganhei": "", "como": ""})):
            self.mandar("salvar_ponto", pk, **dados)
            vistos.append(self.estado())
        while len(vistos) > 1:
            vistos.pop()
            self.assertEqual(self.mandar("desfazer", self.filme.pk).status_code, 200)
            self.assertEqual(self.estado(), vistos[-1])
        self.assertEqual(Correcao.objects.count(), 0)

    def test_guarda_so_as_ultimas(self):
        a = self.analisar([achado(0)])[0]
        with mock.patch.object(Correcao, "GUARDADAS", 3):
            for n in range(6):
                self.mandar("salvar_ponto", a.pk, ganhei=n % 2)
        self.assertEqual(Correcao.objects.count(), 3)


class Painel(Revisao):
    def quadro(self):
        video = Video.objects.get(pk=self.filme.pk)
        lista = telas_pontos.listar(video)
        return duvidas.qualidade(video, lista, telas_pontos.por_set(video, lista))

    def test_sem_conferir_nada_nao_ha_taxa_de_acerto(self):
        self.analisar(self.em_ordem())
        q = self.quadro()
        self.assertEqual((q["detectados"], q["conferidos"], q["acertos"]), (16, 0, []))
        self.assertContains(self.client.get(reverse("video", args=[self.filme.pk])), "Ainda não dá para dizer")

    def test_a_taxa_vem_so_do_que_a_pessoa_disse(self):
        pontos = self.analisar(self.em_ordem(4))
        for p, ganhei in zip(pontos, (1, 1, 0)):
            self.mandar("salvar_ponto", p.pk, ganhei=ganhei)
        self.mandar("salvar_ponto", pontos[3].pk, vale=0)
        self.mandar("salvar_ponto", pontos[0].pk, saque_dito="ele")
        self.assertEqual({a["nome"]: (a["certos"], a["total"]) for a in self.quadro()["acertos"]}, {"Quem ganhou o ponto": (2, 3), "Quem sacou": (0, 1), "Se foi ponto ou não": (3, 4)})

    def test_cobertura_fica_guardada_e_arquivo_ruim_nao_derruba(self):
        self.analisar([achado(0)])
        (self.filme.pasta / "pontos.json").write_text(json.dumps({"fps": 30, "posicoes": {str(k): [0, 0] for k in range(60, 90)}, "pontos": [{"ini": 60, "fim": 119}]}))
        self.assertEqual(self.quadro()["cobertura"], 50)
        (self.filme.pasta / "pontos.json").write_text("{")
        self.assertEqual(self.quadro()["cobertura"], 50)
        Video.objects.filter(pk=self.filme.pk).update(medidas={"Montando": 75.2, "disco_mb": 900})
        q = self.quadro()
        self.assertEqual((q["cobertura"], [(e["nome"], e["tempo"]) for e in q["etapas"]]), (None, [("Montando", "1 min 15 s")]))

    def test_movimento_experimental(self):
        self.analisar(self.em_ordem(2))
        dois = [{"presenca": 0.9, "distancia": 0.8, "distancia_faixa": [0, 1], "lateral": 0.5, "saiu": 3, "voltou": 2, "tempo_de_volta": 0.6}, {"presenca": 0.0}]
        guardar = lambda trocas: (self.filme.pasta / "movimento.json").write_text(json.dumps({"trocas_vistas": trocas, "jogadores": dois}))
        tela, video = reverse("video", args=[self.filme.pk]), lambda: Video.objects.get(pk=self.filme.pk)
        self.assertNotContains(self.client.get(tela), "Movimento dos jogadores")
        guardar(False)
        self.assertContains(self.client.get(tela), "Movimento dos jogadores")
        self.assertEqual([j["nome"] for j in duvidas.movimento(video())], ["Você", "Pedro"])
        Video.objects.filter(pk=self.filme.pk).update(ate_set=3, meu_lado=2)                       # três sets sem ver as trocas: os dois podem estar misturados
        self.assertIsNone(duvidas.movimento(video()))
        guardar(True)
        self.assertEqual([(j["nome"], j["presenca"]) for j in duvidas.movimento(video())], [("Você", 0), ("Pedro", 90)])
        (self.filme.pasta / "movimento.json").write_text("[]")
        self.assertIsNone(duvidas.movimento(video()))
