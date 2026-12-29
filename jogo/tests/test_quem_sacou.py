"""A pessoa corrige quem sacou. A resposta é sobre a pessoa, e não sobre o lado da mesa, e não inventa o que a imagem não viu."""
import json

from django.urls import reverse

import video as montagem
from jogo import contagem, levar, mapa, momentos, relatorio, saque, trabalho
from jogo.models import Ponto, SetJogado, Video

from .test_pontos import ComPontos, achado


class QuemSacou(ComPontos):
    def setUp(self):
        super().setUp()
        self.entrar(self.ana)

    def dizer(self, p, quem, **mais):
        r = self.client.post(reverse("salvar_ponto", args=[p.pk]), {"saque_dito": quem, **mais})
        p.refresh_from_db()
        return r

    def test_as_quatro_respostas(self):
        p = self.analisar([achado(0, saca=0)])[0]
        self.assertTrue(p.saquei)
        for quem, saquei, lado in (("ele", False, 1), ("nao_sei", None, None), ("eu", True, 0), ("", True, 0)):
            self.assertEqual(self.dizer(p, quem).status_code, 200)
            self.assertEqual((p.saquei, p.sacou, p.saca), (saquei, lado, 0), quem)               # a detecção fica guardada como era
        self.assertEqual(self.dizer(p, "juiz").status_code, 400)

    def test_a_tela_oferece_as_quatro(self):
        self.analisar([achado(0)])
        r = self.client.get(reverse("conferir_pontos", args=[self.filme.pk]))
        for texto in ("Eu", "Adversário", "Não sei", "Usar detecção"):
            self.assertContains(r, f">{texto}</button>")

    def test_analisar_de_novo_nao_apaga(self):
        a, b = self.analisar([achado(0), achado(1)])
        self.dizer(a, "ele")
        self.dizer(b, "nao_sei")
        depois = self.analisar([achado(0, saca=1, perdeu=0)])        # o segundo sumiu da análise nova, mas a pessoa mexeu nele
        self.assertEqual([(p.pk, p.saque_dito) for p in depois], [(a.pk, "ele"), (b.pk, "nao_sei")])
        self.assertEqual(depois[0].saca, 1)

    def test_a_troca_de_lado_nao_muda_quem_sacou(self):
        SetJogado.objects.create(partida=self.jogo, numero=1, meus=1, dele=0)
        Video.objects.update(ate_set=2)
        p = self.analisar([achado(0), achado(1, saca=0)])[1]
        self.assertEqual((p.meu_lado, p.saquei), (1, False))
        self.dizer(p, "eu")
        self.assertEqual((p.saquei, p.sacou), (True, 1))
        Video.objects.update(ate_set=1)
        contagem.recontar(Video.objects.get())
        p.refresh_from_db()
        self.assertEqual((p.meu_lado, p.saquei, p.sacou), (0, True, 0))

    def test_filtros_e_contas_usam_a_correcao(self):
        pontos = self.analisar([achado(n, saca=0, perdeu=1) for n in range(3)])
        for p in pontos:
            Ponto.objects.filter(pk=p.pk).update(ganhei=True)
        self.dizer(pontos[0], "ele")
        self.dizer(pontos[1], "nao_sei")
        self.assertEqual([len(mapa.buscar(self.ana, fase=f)) for f in ("saque", "recepcao")], [1, 1])
        r = saque.raio_x(self.ana)
        self.assertEqual(([(c["nome"], c["n"]) for c in r["comparar"]], r["nao_vi"], len(r["pontos"])), ([("Sacando", 1), ("Recebendo", 1)], 1, 1))
        linhas = {nome: (eu, dele) for nome, eu, dele in relatorio.da_partida(self.ana, self.jogo, "D")["linhas"]}
        self.assertEqual(linhas["Ganhos no próprio saque"], ("1 de 1", "0 de 1"))
        self.assertEqual([(l[5], l[-1]) for l in levar.dos_pontos(self.ana)], [("não", "sim"), ("", "sim"), ("sim", "não")])
        guardado = levar.juntar(self.ana)["partidas"][0]["videos"][0]["pontos"][0]
        self.assertEqual((guardado["saca"], guardado["saque_dito"]), (0, "ele"))

    def test_dizer_quem_sacou_nao_inventa_o_quique_nem_o_golpe_do_saque(self):
        a = achado(0, saca=0, perdeu=1)
        a["saca"] = None                                             # a imagem só pegou a bola com o ponto andando
        p = self.analisar([a])[0]
        antes = mapa.golpes(p)
        self.dizer(p, "eu")
        self.assertTrue(p.saquei)
        self.assertEqual(mapa.golpes(p), antes)
        self.assertIsNone(saque.caiu(p))
        self.assertEqual(momentos.separar(self.ana)[0][1], "")       # sem ver o saque não se sabe o tamanho do ponto

    def test_contra_a_deteccao_o_saque_nao_foi_visto(self):
        p = self.analisar([achado(0, saca=0, perdeu=1)])[0]
        self.assertIsNotNone(saque.caiu(p))
        self.dizer(p, "ele")
        self.assertFalse(p.viu_o_saque)
        self.assertEqual((mapa.golpes(p), saque.caiu(p)), (2, None))

    def test_ponto_sem_golpes_nao_da_conta_negativa(self):
        p = Ponto.objects.create(video=self.filme, ini=1, fim=3, a_mao=True, saca=0, meu_lado=0)
        for quem in ("", "eu", "ele", "nao_sei"):
            self.dizer(p, quem)
            self.assertEqual(mapa.golpes(p), 0, quem)

    def test_erro_na_rede_no_meio_do_rali_nao_vira_erro_de_saque(self):
        a = achado(0, saca=0, perdeu=0, quiques=[0], como="rede")
        p = self.analisar([a])[0]
        self.assertTrue(p.erro_de_saque)                             # a imagem viu o saque e ele não passou
        a["saca"] = None
        p = self.analisar([a])[0]
        self.dizer(p, "eu", ganhei="0", como="rede")
        self.assertFalse(p.erro_de_saque)                            # fui eu que saquei, mas a bola na rede pode ter vindo depois
        self.assertEqual(mapa.frase(p, "Pedro"), "Sua bola ficou na rede")

    def test_no_set_decisivo_a_resposta_ajuda_a_achar_a_troca(self):
        """Quem disse que sacou não muda de resposta porque trocou de lado."""
        dono = [1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 1, 0]
        lista = []
        for n, eu in enumerate(dono):
            meu = int(n >= 7)
            lista.append(achado(n, saca=meu if contagem.vez(n) == 0 else 1 - meu, perdeu=1 - meu if eu else meu))
        Video.objects.update(do_set=5, ate_set=5)
        pontos = self.analisar(lista)
        for n in (0, 9):
            self.dizer(pontos[n], "eu" if contagem.vez(n) == 0 else "ele")
        self.assertEqual([p.meu_lado for p in self.filme.pontos.all()], [0] * 7 + [1] * 5)

    def test_o_video_recebe_a_correcao(self):
        Video.objects.update(resumo={"fps": 30})
        pontos = self.analisar([achado(n, saca=0) for n in range(3)])
        for p in pontos:
            Ponto.objects.filter(pk=p.pk).update(ganhei=True)
        self.dizer(pontos[1], "ele")
        self.dizer(pontos[2], "nao_sei")
        args = trabalho.pontos_da_pessoa(Video.objects.get())
        feitos = json.loads((self.filme.pasta / "pontos_meus.json").read_text())["pontos"]
        self.assertEqual([(p["saca"], p.get("saque_dito", False)) for p in feitos], [(0, False), (1, True), (None, True)])
        self.assertIn("--saca=1", args)
        ralis = [{k: v for k, v in p.items() if v is not None} for p in feitos]
        self.assertEqual(montagem.quem_a_pessoa_disse(ralis, ["A", "A", "B", "B"], ["A", "B"]), ["A", "B", None, "B"])
        self.dizer(pontos[0], "nao_sei")
        self.assertFalse([a for a in trabalho.pontos_da_pessoa(Video.objects.get()) if a.startswith("--saca")])
