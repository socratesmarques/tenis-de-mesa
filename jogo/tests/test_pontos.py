"""Do que a análise achou ao que a pessoa vê: set, lado, palpite, correção e prazo do vídeo original."""
import json
from datetime import timedelta
from unittest import mock

from django.utils import timezone

from jogo import contagem, recortes, trabalho
from jogo.models import Ponto, SetJogado, Video

from .apoio import Caso


def achado(n, saca=0, perdeu=1, certeza=0.8, como="fora", quiques=None, passo=300):
    """Um ponto como o pontos.py escreve: o n-ésimo do vídeo, a 30 quadros por segundo."""
    ini = 60 + n * passo
    q = lambda k, lado: {"quadro": ini + 5 + 20 * k, "x": 1.0, "y": 0.5, "lado": lado, "u": 0.1, "v": 0.9, "visto": True}
    quiques = [saca, 1 - saca, *([perdeu] if perdeu == saca else [])] if quiques is None else quiques
    return {"ini": ini, "fim": ini + 120, "saca": saca, "batidas": [[ini, saca], [ini + 30, 1 - saca]],
            "quiques": [q(k, lado) for k, lado in enumerate(quiques)], "perdeu": perdeu, "como": como, "certeza": certeza}


class ComPontos(Caso):
    def setUp(self):
        super().setUp()
        self.ana = self.conta("ana@teste.com", "Ana")
        self.jogo = self.partida(self.ana, sets=(), melhor_de=5)
        self.filme = self.video(self.jogo, "pronto", meu_lado=1)

    def analisar(self, lista, filme=None):
        filme = filme or self.filme
        (filme.pasta / "pontos.json").write_text(json.dumps({"fps": 30, "posicoes": {}, "pontos": lista}))
        contagem.guardar(Video.objects.get(pk=filme.pk))
        return list(filme.pontos.all())


class Guardar(ComPontos):
    def test_o_que_a_imagem_mostrou(self):
        p = self.analisar([achado(0, saca=0, perdeu=1)])[0]
        self.assertEqual((p.ini, p.fim, p.saca, p.do_set, p.meu_lado), (2.0, 6.0, 0, 1, 0))
        self.assertIs(p.saquei, True)
        self.assertIs(p.palpite, True)                       # perdeu o lado 1 e eu estou no 0
        self.assertFalse(p.conferido)
        self.assertEqual((p.terminou, p.caiu), ("fora", {"u": 0.1, "v": 0.9}))

    def test_sem_certeza_nao_da_palpite(self):
        p = self.analisar([achado(0, certeza=0.35)])[0]
        self.assertIsNone(p.palpite)
        self.assertIsNone(p.ganhou)
        self.assertEqual((p.terminou, p.caiu), ("", None))

    def test_analisar_de_novo_mantem_o_que_a_pessoa_disse(self):
        a, b, c = self.analisar([achado(0), achado(1), achado(2)])
        Ponto.objects.filter(pk=a.pk).update(ganhei=False, como="rede")
        Ponto.objects.filter(pk=b.pk).update(vale=False, vale_dito=True)
        c.clipe.write_bytes(b"x")
        novo = achado(0, perdeu=0)
        novo["ini"] += 6                                     # a mesa mudou um pouco e o começo também
        depois = self.analisar([novo, achado(1)])
        self.assertEqual([p.pk for p in depois], [a.pk, b.pk])            # o terceiro sumiu e ninguém tinha mexido nele
        self.assertEqual((depois[0].ganhei, depois[0].como, depois[0].perdeu, depois[0].ini), (False, "rede", 0, 2.2))
        self.assertFalse(depois[1].vale)
        self.assertFalse(c.clipe.exists())
        self.assertEqual([p.pk for p in self.analisar([])], [a.pk, b.pk])  # o que a pessoa decidiu fica mesmo que a análise nova não ache

    def test_resposta_dada_enquanto_a_analise_grava_nao_se_perde(self):
        a, b = self.analisar([achado(0), achado(1)])
        Ponto.objects.filter(pk=b.pk).update(a_mao=True)
        gravar = Ponto.save

        def no_mesmo_instante(ponto, *args, **mais):
            Ponto.objects.filter(pk=ponto.pk).update(ganhei=True, como="rede", saque_dito="ele")
            gravar(ponto, *args, **mais)

        with mock.patch.object(Ponto, "save", autospec=True, side_effect=no_mesmo_instante):
            self.analisar([achado(0, certeza=0.6), achado(1, certeza=0.6)])
        for p in self.filme.pontos.all():
            self.assertEqual((p.ganhei, p.como, p.saque_dito, p.certeza), (True, "rede", "ele", 0.6))

    def test_ponto_corrigido_perde_o_lugar_que_a_imagem_deu(self):
        p = self.analisar([achado(0, saca=0, perdeu=1)])[0]
        p.ganhei = False                                     # a última bola vista caiu do lado dele: a minha ninguém viu
        self.assertEqual((p.terminou, p.caiu), ("", None))
        p.lugar = {"u": 0.5, "v": 0.2}
        self.assertEqual(p.caiu, {"u": 0.5, "v": 0.2})

    def test_erro_de_saque_nao_vira_lugar_no_mapa(self):
        p = self.analisar([achado(0, saca=0, perdeu=0, quiques=[0], como="rede")])[0]
        self.assertTrue(p.erro_de_saque)
        self.assertIsNone(p.caiu)


class SetsELados(ComPontos):
    def test_o_set_vira_pelo_placar_informado(self):
        SetJogado.objects.create(partida=self.jogo, numero=1, meus=2, dele=1)
        Video.objects.filter(pk=self.filme.pk).update(ate_set=2)
        pontos = self.analisar([achado(n) for n in range(5)])
        self.assertEqual([p.do_set for p in pontos], [1, 1, 1, 2, 2])
        self.assertEqual([p.meu_lado for p in pontos], [0, 0, 0, 1, 1])

    def test_sem_placar_vale_a_regra_dos_11(self):
        Video.objects.filter(pk=self.filme.pk).update(ate_set=2)
        self.assertEqual([p.do_set for p in self.analisar([achado(n) for n in range(13)])], [1] * 11 + [2] * 2)

    def test_a_marca_da_pessoa_vence(self):
        Video.objects.filter(pk=self.filme.pk).update(ate_set=2)
        pontos = self.analisar([achado(n) for n in range(13)])
        Ponto.objects.filter(pk=pontos[4].pk).update(abre_set=True)
        contagem.recontar(Video.objects.get(pk=self.filme.pk))
        self.assertEqual([p.do_set for p in self.filme.pontos.all()], [1] * 4 + [2] * 9)

    def decisivo(self, troca, dono, certeza=0.8, erra=()):
        """Set decisivo com troca de lado no ponto `troca`. dono: quem ganha cada ponto (1 = eu)."""
        lista = []
        for n, eu in enumerate(dono):
            meu, sacador = int(n >= troca), contagem.vez(n)                # eu abro sacando
            perdeu = 1 - meu if eu else meu
            lista.append(achado(n, saca=meu if sacador == 0 else 1 - meu, perdeu=1 - perdeu if n in erra else perdeu, certeza=certeza))
        Video.objects.filter(pk=self.filme.pk).update(do_set=5, ate_set=5)
        return self.analisar(lista)

    def test_no_set_decisivo_o_saque_denuncia_a_troca(self):
        dono = [1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 1, 0]                        # 5 a 2 depois do 7º ponto
        for erra in ((), (0, 3), (1, 4)):                                  # mesmo com palpites errados
            with self.subTest(erra=erra):
                self.assertEqual([p.meu_lado for p in self.decisivo(7, dono, erra=erra)], [0] * 7 + [1] * 5)

    def test_tudo_conferido_vale_o_placar(self):
        dono = [1, 0, 1, 1, 0, 1, 1, 0, 1]
        for p, eu in zip(self.decisivo(9, dono), dono):                    # o saque não denuncia nada
            Ponto.objects.filter(pk=p.pk).update(ganhei=bool(eu))
        contagem.recontar(Video.objects.get(pk=self.filme.pk))
        self.assertEqual([p.meu_lado for p in self.filme.pontos.all()], [0] * 7 + [1] * 2)


class TrocasVistas(ComPontos):
    """As trocas de lado que a imagem mostrou (trocas.py) valem mais do que a conta dos pontos achados, que tem falhas e sobras."""
    def filmar(self, trocados, **campos):
        Video.objects.filter(pk=self.filme.pk).update(**campos)
        return self.analisar([{**achado(n), **({} if t is None else {"trocado": bool(t)})} for n, t in enumerate(trocados)])

    def onde(self):
        contagem.recontar(Video.objects.get(pk=self.filme.pk))
        return [(p.do_set, p.meu_lado) for p in self.filme.pontos.filter(vale=True)]

    def test_o_lado_vem_da_imagem_mesmo_com_os_sets_errados(self):
        self.assertEqual([p.meu_lado for p in self.filmar([0, 0, 0, 1, 1, 0], ate_set=1)], [0, 0, 0, 1, 1, 0])
        self.assertEqual({s for s, _ in self.onde()}, {1})            # quantos sets são é a pessoa que confirma

    def test_a_tela_propoe_os_sets_e_um_toque_separa(self):
        self.filmar([0, 0, 1, 1, 0, 0, 1, 1, 0, 0, 1], ate_set=1)     # 5 trocas em melhor de 5: a última é a do meio do set decisivo
        self.entrar(self.ana)
        tela, acao = f"/videos/{self.filme.pk}/", f"/videos/{self.filme.pk}/acao/"
        self.assertContains(self.client.get(tela), "Parece que ele vai do set 1 ao 5")
        self.assertEqual(self.client.post(acao, {"qual": "sets", "do_set": 1, "ate_set": 5}).status_code, 200)
        self.assertEqual(self.onde(), [(1, 0)] * 2 + [(2, 1)] * 2 + [(3, 0)] * 2 + [(4, 1)] * 2 + [(5, 0)] * 2 + [(5, 1)])
        self.assertNotContains(self.client.get(tela), "Parece que ele vai")

    def test_ponto_a_mao_e_descartado_nao_atrapalham(self):
        a, *_ = self.filmar([0, 0, 1, 1], ate_set=2)
        Ponto.objects.create(video=self.filme, ini=25, fim=26, a_mao=True)
        Ponto.objects.filter(pk=a.pk).update(vale=False)
        self.assertEqual(self.onde(), [(1, 0), (2, 1), (2, 1), (2, 1)])

    def test_a_marca_da_pessoa_vence_nos_sets_mas_nao_no_lado(self):
        pontos = self.filmar([0, 0, 1, 1], ate_set=2)
        Ponto.objects.filter(pk=pontos[1].pk).update(abre_set=True)
        self.assertEqual(self.onde(), [(1, 0), (2, 0), (2, 1), (2, 1)])

    def test_sem_ver_as_trocas_vale_a_conta_de_antes(self):
        self.filmar([None] * 13, ate_set=2)
        self.assertEqual([s for s, _ in self.onde()], [1] * 11 + [2] * 2)
        self.assertIsNone(Video.objects.get(pk=self.filme.pk).sets_pelas_trocas())

    def test_o_video_recebe_quem_esta_em_cada_ponta_mesmo_sem_conferir(self):
        self.filmar([0, 1, 1], ate_set=2, resumo={"fps": 30})
        trabalho.pontos_da_pessoa(Video.objects.get(pk=self.filme.pk))
        feitos = json.loads((self.filme.pasta / "pontos_meus.json").read_text())["pontos"]
        self.assertEqual([(p["trocado"], p["vencedor"]) for p in feitos], [(False, 0), (True, 0), (True, 0)])


class PrazoDoOriginal(ComPontos):
    def test_so_apaga_vencido_e_com_todos_os_recortes(self):
        a, b = self.analisar([achado(0), achado(1)])
        for nome in ("clip.mp4", "fonte.mp4", "momento_0.jpg", "momento_12.jpg"):
            (self.filme.pasta / nome).write_bytes(b"x")
        a.clipe.write_bytes(b"x")
        b.clipe.write_bytes(b"x")
        recortes.apagar_originais()
        self.assertTrue(self.filme.original.exists(), "ainda está no prazo")
        Video.objects.filter(pk=self.filme.pk).update(criado=timezone.now() - timedelta(days=31))
        b.clipe.unlink()
        recortes.apagar_originais()
        self.assertTrue(self.filme.original.exists(), "falta um recorte")
        b.clipe.write_bytes(b"x")
        recortes.apagar_originais()
        self.assertFalse(self.filme.original.exists())
        self.assertFalse((self.filme.pasta / "clip.mp4").exists())
        self.assertEqual(list(self.filme.pasta.glob("momento_*.jpg")), [])
        self.assertTrue((self.filme.pasta / "vertical.mp4").exists() and a.clipe.exists())
        self.assertIsNotNone(Video.objects.get(pk=self.filme.pk).original_apagado)
        self.assertEqual(self.filme.pontos.count(), 2)

    def test_sem_pontos_separados_o_original_fica(self):
        Video.objects.filter(pk=self.filme.pk).update(criado=timezone.now() - timedelta(days=90))
        recortes.apagar_originais()
        self.assertTrue(self.filme.original.exists())


class ContaNova(ComPontos):
    def separar(self, versao, candidatas=True):
        """Um vídeo analisado com a conta `versao`, com um ponto conferido, vai ser montado de novo."""
        a = self.analisar([achado(0)])[0]
        Ponto.objects.filter(pk=a.pk).update(ganhei=True)
        pasta = self.filme.pasta
        velho = json.loads((pasta / "pontos.json").read_text())
        (pasta / "pontos.json").write_text(json.dumps({**velho, "versao": versao}))
        (pasta / "bola.json").write_text(json.dumps({"candidatas": {"1": []} if candidatas else {}}))
        (pasta / "mesa.json").write_text("{}")
        (pasta / "clip.mp4").write_bytes(b"x")
        novo = achado(0)
        novo["ini"] += 15                                    # a raquetada do saque era meio segundo depois
        novo["batidas"][0][0] += 15

        def rodar(video, cmd):
            (pasta / "pontos.json").write_text(json.dumps({"fps": 30, "posicoes": {}, "pontos": [novo]}))
            return 0, [], {}

        with mock.patch.object(trabalho, "rodar", side_effect=rodar) as vezes:
            trabalho.separar_com_a_conta_nova(Video.objects.get(pk=self.filme.pk))
        return a.pk, vezes.call_count, self.filme.pontos.get()

    def test_video_antigo_e_separado_de_novo_sem_perder_o_que_foi_conferido(self):
        antes, vezes, p = self.separar(1)
        self.assertEqual((vezes, p.pk, p.ganhei, p.ini, p.golpes[0][0]), (1, antes, True, 2.5, 2.5))

    def test_video_em_dia_ou_sem_a_bola_guardada_fica_como_esta(self):
        self.assertEqual(self.separar(99)[1], 0)
        self.assertEqual(self.separar(1, candidatas=False)[1], 0)


class PlacarDoVideo(ComPontos):
    """O que o site manda para o video.py: com um palpite no meio, nada de placar; com tudo conferido, o de cada ponto."""

    def filmar(self, quantos, ganhei, **campos):
        Video.objects.filter(pk=self.filme.pk).update(resumo={"fps": 30}, **campos)
        self.filme.refresh_from_db()
        for p, g in zip(self.analisar([achado(n, saca=n // 2 % 2) for n in range(quantos)]), ganhei):
            Ponto.objects.filter(pk=p.pk).update(ganhei=g)
        contagem.recontar(self.filme)
        cmd = trabalho.comando(Video.objects.get(pk=self.filme.pk))
        return cmd, json.loads((self.filme.pasta / "pontos_meus.json").read_text())["pontos"]

    def test_palpite_no_meio_deixa_sem_placar(self):
        cmd, pontos = self.filmar(3, [True, None, False])
        self.assertFalse([c for c in cmd if c.startswith(("--pontos", "--sets", "--saca"))])
        self.assertIn("--nome1=Ana", cmd)                    # um set só, sem troca de lado: os nomes são certos
        self.assertEqual([(p["vencedor"], "placar" in p) for p in pontos], [(0, False)] * 3)

    def test_tudo_conferido_leva_o_placar_de_cada_ponto(self):
        SetJogado.objects.create(partida=self.jogo, numero=1, meus=7, dele=11)
        cmd, pontos = self.filmar(3, [True, True, False], meu_lado=2, do_set=2, ate_set=2, comeca_meus=4, comeca_dele=6)
        # quem está na ponta 1 é o Pedro: tudo sai na ordem dele e depois eu
        self.assertTrue({"--nome1=Pedro", "--nome2=Ana", "--eu=2", "--pontos=6-4", "--sets=1-0", "--saca=1"} <= set(cmd), cmd)
        self.assertEqual([p["placar"] for p in pontos], [[6, 4], [6, 5], [6, 6]])
        self.assertEqual([p["vencedor"] for p in pontos], [2, 2, 1])
        self.assertEqual({p["trocado"] for p in pontos}, {False})

    def test_dois_sets_no_mesmo_video_trocam_de_lado(self):
        cmd, pontos = self.filmar(4, [True, True, False, True], ate_set=2, comeca_meus=9, comeca_dele=3)
        self.assertTrue({"--nome1=Ana", "--nome2=Pedro", "--eu=1"} <= set(cmd))
        self.assertEqual([(p["set"], p["trocado"], p["placar"], p["sets"]) for p in pontos],
                         [(1, False, [9, 3], [0, 0]), (1, False, [10, 3], [0, 0]), (2, True, [0, 0], [1, 0]), (2, True, [0, 1], [1, 0])])

    def test_ultimo_set_avisa_quando_podem_trocar_de_lado(self):
        SetJogado.objects.bulk_create(SetJogado(partida=self.jogo, numero=n, meus=11 * (n % 2), dele=11 * (1 - n % 2)) for n in range(1, 5))
        cmd, _ = self.filmar(2, [None, None], do_set=5, ate_set=5, comeca_meus=2)
        self.assertIn("--troca-em=1", cmd)                   # aos 5 pontos os dois trocam de lado; a folga é para ponto não achado
        cmd, pontos = self.filmar(2, [True, True], do_set=5, ate_set=5, comeca_meus=4, comeca_dele=1)
        self.assertFalse([c for c in cmd if c.startswith("--troca-em")])
        self.assertEqual([(p["trocado"], p["placar"]) for p in pontos], [(False, [4, 1]), (True, [5, 1])])


class FormatoNoFim(ComPontos):
    """A análise vem primeiro. O vídeo do jogo só é montado quando a pessoa escolhe o formato."""
    def setUp(self):
        super().setUp()
        self.entrar(self.ana)
        Video.objects.filter(pk=self.filme.pk).update(formato="")
        self.tela, self.acao = f"/videos/{self.filme.pk}/", f"/videos/{self.filme.pk}/acao/"

    def comando(self):
        return trabalho.comando(Video.objects.get(pk=self.filme.pk))

    def test_sem_formato_nao_monta_e_a_pessoa_escolhe_depois(self):
        self.analisar([achado(0)])
        self.assertIn("--sem-video", self.comando())
        self.assertFalse([c for c in self.comando() if c.startswith("--formato")])
        r = self.client.get(self.tela)
        self.assertContains(r, "Escolha o formato do vídeo")
        for so_depois in ("Baixar o vídeo", "Gerar neste formato"):
            self.assertNotContains(r, so_depois)
        self.assertContains(self.client.get(f"/partidas/{self.jogo.pk}/"), "Falta escolher o formato")
        self.assertEqual(self.client.get(self.tela + "conferir/").status_code, 200)                   # os pontos não esperam o vídeo
        for errado in ("", "x"):
            self.assertEqual(self.client.post(self.acao, {"qual": "formato", "formato": errado}).status_code, 409)
        self.assertEqual(self.client.post(self.acao, {"qual": "formato", "formato": "quadrado"}).status_code, 200)
        v = Video.objects.get(pk=self.filme.pk)
        self.assertEqual((v.situacao, v.formato), ("fila", "quadrado"))
        self.assertIn("--formato=quadrado", self.comando())
        self.assertNotIn("--sem-video", self.comando())

    def test_com_o_original_vencido_nao_oferece_montar(self):
        self.analisar([achado(0)])
        Video.objects.filter(pk=self.filme.pk).update(original_apagado=timezone.now())
        r = self.client.get(self.tela)
        self.assertContains(r, "não dá mais para montar")
        self.assertNotContains(r, "Montar o vídeo")

    def test_conferir_a_mesa_nao_pergunta_o_formato(self):
        Video.objects.filter(pk=self.filme.pk).update(situacao="mesa")
        self.assertNotContains(self.client.get(self.tela), "Quadrado")
        r = self.client.post(self.tela + "mesa/", {"cantos": json.dumps([[300, 520], [340, 440], [940, 440], [980, 520]]), "ponta": "0", "do_set": 1, "ate_set": 1})
        self.assertEqual((r.status_code, Video.objects.get(pk=self.filme.pk).formato), (200, ""))
