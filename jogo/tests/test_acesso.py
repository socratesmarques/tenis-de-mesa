"""Cada pessoa só acessa o que é dela: percorre TODAS as rotas do sistema como dona, como outra pessoa e sem entrar."""
import json

from django.conf import settings
from django.urls import get_resolver, reverse

from jogo.models import Conta, Partida, Ponto, Treino, Video, Vinculo
from jogo.urls import urlpatterns

from .apoio import Caso

ABERTAS = {"apresentacao", "privacidade", "usar_convite", "vitrine"}      # vitrine: só o vídeo escolhido, veja test_vitrine.py


class Acesso(Caso):
    def setUp(self):
        super().setUp()
        self.ana, self.beto = self.conta("ana@teste.com", "Ana"), self.conta("beto@teste.com", "Beto")
        self.jogo = self.partida(self.ana, "Pedro Secreto")
        self.filme = self.video(self.jogo, "bola")
        (self.filme.pasta / "bola.h264").write_bytes(b"x")
        (self.filme.pasta / "fundo.raw").write_bytes(b"x")
        (self.filme.pasta / "bola_info.json").write_text(json.dumps({"quadros": 600, "largura": 1280, "altura": 720}))
        self.rival = self.jogo.adversario
        self.ponto = Ponto.objects.create(video=self.filme, ini=1, fim=4, saca=0, perdeu=1, certeza=0.9, meu_lado=0, quiques=[{"t": 2, "lado": 1, "u": 0.2, "v": 0.9, "visto": True}])
        self.ponto.clipe.write_bytes(b"0123456789")
        self.ponto.capa.write_bytes(b"0123456789")
        # rota -> (caminho, dados do POST ou None, só aceita POST)
        self.com_dono = {
            "partida": ([self.jogo.pk], False), "relatorio": ([self.jogo.pk], False), "editar_partida": ([self.jogo.pk], False), "apagar_partida": ([self.jogo.pk], False),
            "adversario": ([self.rival.pk], False), "pedir_vinculo": ([self.rival.pk], True),
            "criar_video": ([self.jogo.pk], True), "video": ([self.filme.pk], False), "receber_parte": ([self.filme.pk], True),
            "estado_video": ([self.filme.pk], False), "confirmar_mesa": ([self.filme.pk], True), "acao_video": ([self.filme.pk], True),
            "apagar_video": ([self.filme.pk], False), "arquivo_video": ([self.filme.pk, "pronto"], False), "foto": ([self.ana.pk], False),
            "conferir_pontos": ([self.filme.pk], False), "novo_ponto": ([self.filme.pk], True), "salvar_ponto": ([self.ponto.pk], True),
            "desfazer": ([self.filme.pk], True), "unir_pontos": ([self.ponto.pk], True), "dividir_ponto": ([self.ponto.pk], True),
            "clipe_do_ponto": ([self.ponto.pk], False), "capa_do_ponto": ([self.ponto.pk], False),
        }

    def test_toda_rota_nova_precisa_entrar_neste_teste(self):
        """Quem criar uma rota com número na URL tem de dizer aqui de quem ela é."""
        for r in urlpatterns:
            if r.name and "<" in str(r.pattern) and r.name not in ABERTAS | {"responder_vinculo"}:
                self.assertIn(r.name, self.com_dono)

    def test_outra_pessoa_recebe_404_em_tudo(self):
        self.entrar(self.beto)
        for nome, (args, so_post) in self.com_dono.items():
            url = reverse(nome, args=args)
            with self.subTest(nome):
                if not so_post:
                    self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.post(url, {"qual": "cancelar", "nome": "a.mp4", "tamanho": 5}).status_code, 404)
        self.assertTrue(Partida.objects.filter(pk=self.jogo.pk).exists())
        self.assertEqual(Video.objects.get(pk=self.filme.pk).situacao, "bola")
        self.assertTrue(self.filme.original.exists())
        self.assertEqual((Ponto.objects.get().ganhei, Ponto.objects.count()), (None, 1))

    def test_mapa_so_conta_os_meus_pontos(self):
        self.entrar(self.beto)
        for filtro in ({"partida": self.jogo.pk}, {"contra": self.rival.pk}):
            for nome in ("mapa", "dados_do_mapa", "saque", "momentos"):
                self.assertEqual(self.client.get(reverse(nome), filtro).status_code, 404)
        self.assertEqual(self.client.get(reverse("dados_do_mapa")).json()["todos"], 0)
        self.assertNotContains(self.client.get(reverse("mapa")), "Pedro Secreto")
        self.entrar(self.ana)
        for filtro in ({}, {"partida": self.jogo.pk}, {"contra": self.rival.pk}):
            self.assertEqual(self.client.get(reverse("dados_do_mapa"), filtro).json()["todos"], 1)

    def test_treino_e_saque_so_mostram_e_mudam_o_que_e_meu(self):
        meu = Treino.objects.create(dono=self.ana, foco="longa-esquerda")
        self.entrar(self.beto)
        for fazer in ("fiz", "parar"):
            self.client.post(reverse("treino"), {"fazer": fazer, "dono": self.ana.pk, "pk": meu.pk})
        meu.refresh_from_db()
        self.assertEqual((meu.feitos, meu.terminou), ([], None))
        self.assertNotContains(self.client.get(reverse("treino")), "Treinei hoje")
        self.assertNotContains(self.client.get(reverse("partidas")), "Treino da semana")
        self.assertContains(self.client.get(reverse("saque")), "Onde os seus saques caem?")
        self.client.post(reverse("treino"), {"fazer": "comecar", "foco": "saque"})
        self.assertEqual((self.beto.treinos.count(), self.ana.treinos.count()), (1, 1))
        self.entrar(self.ana)
        self.assertContains(self.client.get(reverse("treino")), "Treinei hoje")

    def test_outra_pessoa_nao_alcanca_os_arquivos_da_analise(self):
        self.entrar(self.beto)
        for rota in ("bola_info", "bola_fundo", "bola_video", "bola_parcial"):
            self.assertEqual(self.client.get(f"/analise/{rota}", {"id": self.filme.pk}).status_code, 404, rota)
        for rota in ("bola", "bola_parcial"):
            r = self.client.post(f"/analise/{rota}?id={self.filme.pk}", b"{}", content_type="text/plain", headers={"X-Rali": "1"})
            self.assertEqual(r.status_code, 404, rota)
        self.entrar(self.ana)
        for rota in ("bola_info", "bola_fundo", "bola_video", "bola_parcial"):
            self.assertEqual(self.client.get(f"/analise/{rota}", {"id": self.filme.pk}).status_code, 200, rota)

    def test_sem_entrar_tudo_pede_login(self):
        for r in urlpatterns:
            if r.name in ABERTAS:
                continue
            args = self.com_dono.get(r.name, ([1] if "<" in str(r.pattern) else [], False))[0]
            url = reverse(r.name, args=args) if r.name else "/analise/" + ("ort/ort.webgpu.min.mjs" if "ort" in str(r.pattern) else f"bola_info?id={self.filme.pk}")
            for resposta in (self.client.get(url), self.client.post(url)):
                with self.subTest(url):
                    self.assertEqual(resposta.status_code, 302)
                    self.assertIn("/conta/login/", resposta["Location"])

    def test_listas_so_mostram_o_que_e_meu(self):
        self.entrar(self.beto)
        for nome in ("partidas", "adversarios", "evolucao", "perfil", "nova_partida", "mapa", "saque", "momentos", "treino"):
            self.assertNotContains(self.client.get(reverse(nome)), "Pedro Secreto")
        self.entrar(self.ana)
        self.assertContains(self.client.get(reverse("partidas")), "Pedro Secreto")

    def test_dona_acessa(self):
        self.entrar(self.ana)
        Video.objects.filter(pk=self.filme.pk).update(situacao="pronto")
        for nome, (args, so_post) in self.com_dono.items():
            if not so_post and nome != "foto":
                self.assertEqual(self.client.get(reverse(nome, args=args)).status_code, 200, nome)

    def test_partida_com_adversario_de_outro_nao_reaproveita_o_registro(self):
        self.entrar(self.beto)
        self.client.post(reverse("nova_partida"), {"adversario_nome": "Pedro Secreto", "data": "2026-01-10", "melhor_de": 5})
        self.assertNotEqual(self.beto.partidas.get().adversario_id, self.rival.pk)

    def test_post_da_analise_exige_o_cabecalho(self):
        self.entrar(self.ana)
        r = self.client.post(f"/analise/bola?id={self.filme.pk}", b"{}", content_type="text/plain")
        self.assertEqual(r.status_code, 403)

    def test_formularios_exigem_o_codigo_de_seguranca(self):
        from django.test import Client
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.ana)
        for nome in ("apagar_partida", "editar_partida", "criar_video"):
            self.assertEqual(c.post(reverse(nome, args=[self.jogo.pk])).status_code, 403, nome)
        for nome in ("receber_parte", "confirmar_mesa", "acao_video", "apagar_video", "novo_ponto", "desfazer"):
            self.assertEqual(c.post(reverse(nome, args=[self.filme.pk])).status_code, 403, nome)

    def test_convites_so_para_a_conta_dona(self):
        self.entrar(self.beto)
        self.assertRedirects(self.client.get(reverse("convites")), reverse("partidas"))
        self.client.post(reverse("convites"), {"para": "Zé"})
        self.assertFalse(self.beto.convites.exists())

    def test_arquivos_e_caminhos_estranhos(self):
        self.entrar(self.ana)
        for nome in ("original.mp4", "olhar.json", "..", "bola.json", "momento-0", "momento-100", "momento-", "momento-1.jpg", "momento_0.jpg"):
            self.assertEqual(self.client.get(f"/videos/{self.filme.pk}/arquivo/{nome}/").status_code, 404)
        for rota in ("../dados/chave.txt", "chave", "bola_info?id=../..", "bola_info?id=1"):
            self.assertEqual(self.client.get("/analise/" + rota).status_code, 404, rota)
        self.assertEqual(self.client.get("/analise/ort/segredo.txt").status_code, 404)

    def test_momento_do_video_so_para_o_dono(self):
        (self.filme.pasta / "momento_0.jpg").write_bytes(b"foto")
        url = reverse("arquivo_video", args=[self.filme.pk, "momento-0"])
        self.entrar(self.ana)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.entrar(self.beto)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_imagem_ao_vivo_da_analise_so_para_o_dono(self):
        """O que aparece na tela enquanto o vídeo é analisado é o próprio vídeo da pessoa."""
        url, estado = reverse("arquivo_video", args=[self.filme.pk, "agora"]), reverse("estado_video", args=[self.filme.pk])
        self.entrar(self.ana)
        self.assertEqual(self.client.get(url).status_code, 404)                  # ainda não há o que mostrar
        self.assertIsNone(self.client.get(estado).json()["agora"])
        (self.filme.pasta / "agora.jpg").write_bytes(b"foto")
        r = self.client.get(url)
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/jpeg"))
        self.assertIn("no-store", r["Cache-Control"])
        self.assertIsInstance(self.client.get(estado).json()["agora"], int)
        self.entrar(self.beto)
        self.assertEqual((self.client.get(url).status_code, self.client.get(estado).status_code), (404, 404))
        self.client.logout()
        self.assertEqual((self.client.get(url).status_code, self.client.get(estado).status_code), (302, 302))

    def test_imagem_do_resumo_e_capa_so_para_o_dono(self):
        for nome, arquivo in (("resumo", "resumo.png"), ("capa", "previa.png")):
            (self.filme.pasta / arquivo).write_bytes(b"foto")
            url = reverse("arquivo_video", args=[self.filme.pk, nome])
            for quem, codigo in ((self.ana, 200), (self.beto, 404)):
                self.entrar(quem)
                self.assertEqual(self.client.get(url).status_code, codigo, nome)
                self.assertEqual(self.client.get(url + "?baixar=1").status_code, codigo, nome)
            self.client.logout()
            self.assertEqual(self.client.get(url).status_code, 302, nome)

    def test_cabecalhos_de_seguranca_e_cache(self):
        self.entrar(self.ana)
        r = self.client.get(reverse("arquivo_video", args=[self.filme.pk, "pronto"]))
        self.assertIn("no-store", r["Cache-Control"])
        self.assertIn("frame-ancestors 'none'", r["Content-Security-Policy"])
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")

    def test_sem_painel_de_administracao(self):
        self.assertFalse(any("admin" in str(p.pattern) for p in get_resolver().url_patterns))
        self.assertFalse(settings.DEBUG)


class Vinculos(Caso):
    def setUp(self):
        super().setUp()
        self.ana, self.beto, self.caio = (self.conta(f"{n}@teste.com", n.title()) for n in ("ana", "beto", "caio"))
        self.rival = self.partida(self.ana, "Betinho").adversario

    def pedir(self, email):
        self.entrar(self.ana)
        return self.client.post(reverse("pedir_vinculo", args=[self.rival.pk]), {"email": email}, follow=True)

    def test_a_resposta_nao_conta_se_o_email_tem_conta(self):
        com = self.pedir("beto@teste.com").content.decode().replace("beto@teste.com", "X")
        Vinculo.objects.all().delete()
        sem = self.pedir("ninguem@teste.com").content.decode().replace("ninguem@teste.com", "X")
        limpar = lambda t: "\n".join(l for l in t.splitlines() if "csrf" not in l)
        self.assertEqual(limpar(com), limpar(sem))

    def test_so_vale_depois_do_aceite_e_so_quem_recebeu_responde(self):
        self.pedir("BETO@teste.com")
        v = Vinculo.objects.get()
        self.assertContains(self.client.get(reverse("adversario", args=[self.rival.pk])), "Betinho")
        self.entrar(self.caio)
        self.assertEqual(self.client.post(reverse("responder_vinculo", args=[v.pk]), {"resposta": "aceitar"}).status_code, 404)
        self.entrar(self.ana)
        self.assertEqual(self.client.post(reverse("responder_vinculo", args=[v.pk]), {"resposta": "aceitar"}).status_code, 404)
        self.entrar(self.beto)
        self.assertContains(self.client.get(reverse("perfil")), "Ana diz que jogou contra você")
        self.client.post(reverse("responder_vinculo", args=[v.pk]), {"resposta": "aceitar"})
        # aceitar o vínculo não abre as partidas de ninguém
        self.assertEqual(self.client.get(reverse("partida", args=[self.ana.partidas.get().pk])).status_code, 404)
        self.entrar(self.ana)
        self.assertContains(self.client.get(reverse("adversario", args=[self.rival.pk])), "Ligado à conta de Beto")

    def test_foto_so_para_quem_esta_ligado(self):
        (self.pasta / "fotos").mkdir()
        (self.pasta / "fotos" / "b.jpg").write_bytes(b"foto")
        self.beto.perfil.foto = "b.jpg"
        self.beto.perfil.save()
        url = reverse("foto", args=[self.beto.pk])
        self.entrar(self.ana)
        self.assertEqual(self.client.get(url).status_code, 404)
        Vinculo.objects.create(adversario=self.rival, email=self.beto.email, para=self.beto, situacao="aceito")
        self.assertEqual(self.client.get(url).status_code, 200)
        self.entrar(self.caio)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_recusado_nao_pode_ser_pedido_de_novo(self):
        self.pedir("beto@teste.com")
        self.entrar(self.beto)
        self.client.post(reverse("responder_vinculo", args=[Vinculo.objects.get().pk]), {"resposta": "recusar"})
        self.entrar(self.ana)
        self.client.post(reverse("pedir_vinculo", args=[self.rival.pk]), {"desfazer": "1"})
        self.pedir("beto@teste.com")
        self.assertEqual(Vinculo.objects.get().situacao, "recusado")


class SemContas(Caso):
    def test_primeira_tela_num_sistema_vazio(self):
        self.assertFalse(Conta.objects.exists())
        self.assertContains(self.client.get("/"), "Criar a primeira conta")
