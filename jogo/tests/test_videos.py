"""Envio em pedaços, conferência da mesa, posições da bola em partes, fila e cópia de segurança."""
import contextlib
import io
import json
import sqlite3
import sys
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.db import OperationalError
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from jogo import copia, trabalho
from jogo.management.commands import abrir
from jogo.models import Video

from .apoio import Caso

INFO = {"quadros": 600, "largura": 1280, "altura": 720}


class Envio(Caso):
    def setUp(self):
        super().setUp()
        self.ana = self.conta("ana@teste.com", "Ana")
        self.jogo = self.partida(self.ana)
        self.entrar(self.ana)

    def criar(self, nome="jogo.mp4", tamanho=2500):
        return self.client.post(reverse("criar_video", args=[self.jogo.pk]), {"nome": nome, "tamanho": tamanho})

    def parte(self, pk, de, dados):
        """Um pedaço mandado pela janela que está com a vez."""
        return self.client.post(reverse("receber_parte", args=[pk]) + f"?de={de}", dados, content_type="application/octet-stream", headers={"X-Envio": Video.objects.get(pk=pk).chave_envio})

    def test_envia_em_pedacos_e_retoma(self):
        conteudo = bytes(range(250)) * 10
        pk = self.criar().json()["id"]
        self.assertEqual(self.parte(pk, 0, conteudo[:1000]).json(), {"recebido": 1000})
        # caiu e a pessoa escolheu o arquivo de novo: a página prova que é o mesmo (test_integridade.py) e continua de onde parou
        self.assertEqual(self.criar().json()["incompletos"], [{"id": pk, "recebido": 1000}])
        r = self.parte(pk, 0, conteudo[:1000])                       # pedaço repetido não estraga nada
        self.assertEqual((r.status_code, r.json()["recebido"]), (409, 1000))
        self.parte(pk, 1000, conteudo[1000:2000])
        self.parte(pk, 2000, conteudo[2000:])
        v = Video.objects.get()
        self.assertEqual((v.situacao, v.original.read_bytes()), ("olhar", conteudo))
        self.assertEqual(self.parte(pk, 2500, b"mais").status_code, 409)

    def test_duas_janelas_no_mesmo_envio_nao_estragam_o_arquivo(self):
        pk = self.criar().json()["id"]
        atrasada = Video.objects.get()                                  # leu que nada tinha chegado
        self.parte(pk, 0, b"a" * 1000)
        self.parte(pk, 1000, b"b" * 1000)
        with mock.patch("jogo.videos.meu_video", return_value=atrasada):
            self.assertEqual(self.parte(pk, 0, b"a" * 1000).status_code, 409)
        self.assertEqual(atrasada.original.read_bytes(), b"a" * 1000 + b"b" * 1000)

    def test_recusa_o_que_nao_serve(self):
        for nome, tamanho in (("virus.exe", 10), ("jogo.mp4", 0), ("jogo.mp4", -5), ("jogo.mp4", "x"), ("jogo.mp4", settings.LIMITE_VIDEO + 1)):
            self.assertIn(self.criar(nome, tamanho).status_code, (400, 413), (nome, tamanho))
        self.assertFalse(Video.objects.exists())
        pk = self.criar().json()["id"]
        self.assertEqual(self.parte(pk, 0, bytes(2501)).status_code, 400)          # maior que o prometido
        self.assertEqual(self.parte(pk, 0, b"").status_code, 400)

    def test_nome_com_caminho_nao_sai_da_pasta(self):
        self.criar("../../fora/jogo.mp4")
        v = Video.objects.get()
        self.assertEqual((v.nome, v.original.parent), ("jogo.mp4", settings.VIDEOS / str(v.pk)))

    @override_settings(FOLGA_DISCO=1 << 60)
    def test_sem_espaco_em_disco(self):
        self.assertEqual(self.criar().status_code, 507)

    def test_apagar_o_video_apaga_a_pasta(self):
        v = self.video(self.jogo)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("apagar_video", args=[v.pk]))
        self.assertFalse(v.pasta.exists() or Video.objects.exists())

    def test_apagar_a_partida_leva_os_videos(self):
        v = self.video(self.jogo)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("apagar_partida", args=[self.jogo.pk]))
        self.assertFalse(v.pasta.exists() or Video.objects.exists())

    def test_o_aviso_do_video_sai_da_tela(self):
        dela, outra = self.conta("caio@teste.com", "Caio"), self.conta("duda@teste.com", "Duda")
        jogo = self.partida(dela)
        avisos = lambda: [v.situacao for v in self.client.get("/partidas/").context["pendentes"]]
        self.entrar(dela)
        cancelado, ruim, andando = self.video(jogo, "cancelado"), self.video(jogo, "erro"), self.video(jogo, "rodando")
        self.assertCountEqual(avisos(), ["erro", "rodando"])                     # cancelar já foi uma decisão: não vira aviso
        self.assertContains(self.client.get(f"/partidas/{jogo.pk}/"), "Cancelado")                # mas o vídeo continua na partida
        fechar = lambda v: self.client.post(f"/videos/{v.pk}/acao/", {"qual": "fechar_aviso"}).status_code
        self.assertEqual((fechar(ruim), fechar(andando)), (200, 409))            # o que está andando sai sozinho quando acaba
        self.assertEqual(avisos(), ["rodando"])
        trabalho.por_na_fila(ruim)                                                   # tentou de novo: volta a avisar
        self.assertCountEqual(avisos(), ["fila", "rodando"])
        Video.objects.filter(pk=ruim.pk).update(situacao="erro")
        self.entrar(outra)
        self.assertEqual(fechar(ruim), 404)

    def test_a_velocidade_so_aparece_quando_foi_medida(self):
        conta = self.conta("bia@teste.com", "Bia")
        numeros = lambda *rapidas: {"estatisticas": [{"nome": n, "golpes": 9, "curtas": 1, "medias": 2, "longas": 3, "mais_rapida": v} for n, v in zip(("Bia", "Pedro"), rapidas)]}
        self.entrar(conta)
        for resumo, tem, nao_tem in ((numeros(51, 30), "51 km/h", "sem medida"), (numeros(51, 0), "sem medida", "0 km/h"), (numeros(0, 0), "Bolas longas", "Bola mais rápida")):
            v = self.video(self.partida(conta), "pronto", resumo=resumo)
            pagina = self.client.get(f"/videos/{v.pk}/")
            self.assertContains(pagina, tem)
            self.assertNotContains(pagina, nao_tem)

    def test_video_em_pedacos_para_o_iphone(self):
        v = self.video(self.jogo, "pronto")
        url = reverse("arquivo_video", args=[v.pk, "pronto"])
        for faixa, certo, corpo in (("bytes=0-1", "bytes 0-1/10", b"01"), ("bytes=7-", "bytes 7-9/10", b"789"), ("bytes=-3", "bytes 7-9/10", b"789"), ("bytes=5-99", "bytes 5-9/10", b"56789")):
            r = self.client.get(url, headers={"Range": faixa})
            self.assertEqual((r.status_code, r["Content-Range"], b"".join(r.streaming_content)), (206, certo, corpo))
        self.assertEqual(self.client.get(url, headers={"Range": "bytes=50-60"}).status_code, 416)

    def test_imagem_que_some_ou_muda_na_hora_de_mandar(self):
        """A imagem do momento é trocada várias vezes por minuto e apagada no fim da análise."""
        v = self.video(self.jogo, "rodando")
        agora, url = v.pasta / "agora.jpg", reverse("arquivo_video", args=[v.pk, "agora"])
        agora.write_bytes(b"pequena")
        with mock.patch("jogo.arquivos.open", side_effect=FileNotFoundError, create=True):
            self.assertEqual(self.client.get(url).status_code, 404)

        def trocar_e_abrir(*a):
            agora.write_bytes(b"uma imagem bem maior")
            return open(*a)
        with mock.patch("jogo.arquivos.open", side_effect=trocar_e_abrir, create=True):
            r = self.client.get(url)
        self.assertEqual((r["Content-Length"], b"".join(r)), ("20", b"uma imagem bem maior"))


class Mesa(Caso):
    CANTOS = [[300, 520], [340, 440], [940, 440], [980, 520]]          # os 2 primeiros: ponta da esquerda

    def setUp(self):
        super().setUp()
        self.ana = self.conta("ana@teste.com", "Ana")
        self.filme = self.video(self.partida(self.ana))
        self.entrar(self.ana)

    def confirmar(self, **outros):
        dados = {"cantos": json.dumps(self.CANTOS), "ponta": "0", "do_set": 1, "ate_set": 4, "formato": "horizontal", **outros}
        return self.client.post(reverse("confirmar_mesa", args=[self.filme.pk]), dados)

    def lado(self, **outros):
        Video.objects.update(situacao="mesa")
        self.assertEqual(self.confirmar(**outros).status_code, 200)
        return Video.objects.get().meu_lado

    def test_da_para_passar_pelos_momentos_do_video(self):
        tela = reverse("video", args=[self.filme.pk])
        self.assertNotContains(self.client.get(tela), 'id="momento"')                # vídeo olhado antes desta novidade
        olhar = json.loads((self.filme.pasta / "olhar.json").read_text())
        (self.filme.pasta / "olhar.json").write_text(json.dumps({**olhar, "momentos": [9.7, 10.6, 11.6], "de_fora": 5, "jogo_em": 69.7}))
        r = self.client.get(tela)
        self.assertContains(r, 'id="momento" min="0" max="2"')
        self.assertContains(r, "Em 5 de 8 momentos a câmera estava em outro lugar")
        self.assertContains(r, ">1:09</b>")
        for n, m in enumerate(r.context["olhar"]["momentos"]):
            (self.filme.pasta / f"momento_{n}.jpg").write_bytes(b"foto %d" % n)
            foto = self.client.get(m["url"])
            self.assertEqual((foto["Content-Type"], b"".join(foto)), ("image/jpeg", b"foto %d" % n))

    def test_da_para_ver_outra_imagem_dos_jogadores(self):
        tela = reverse("video", args=[self.filme.pk])
        self.assertNotContains(self.client.get(tela), 'id="outra-imagem"')           # vídeo olhado antes desta novidade
        olhar = json.loads((self.filme.pasta / "olhar.json").read_text())
        dois = [[1, 2, 3, 4], [5, 6, 7, 8]]
        (self.filme.pasta / "olhar.json").write_text(json.dumps({**olhar, "jogo_em": 48, "jogos": [{"t": 48, "jogadores": dois}, {"t": 78, "jogadores": dois}]}))
        (self.filme.pasta / "jogo_1.jpg").write_bytes(b"outra")
        r = self.client.get(tela)
        self.assertContains(r, 'id="outra-imagem"')
        self.assertEqual(b"".join(self.client.get(r.context["olhar"]["jogos"][1]["url"])), b"outra")
        self.client.logout()
        self.assertNotEqual(self.client.get(r.context["olhar"]["jogos"][1]["url"]).status_code, 200)

    def test_sem_mesa_achada_a_tela_ensina_a_procurar(self):
        olhar = json.loads((self.filme.pasta / "olhar.json").read_text())
        (self.filme.pasta / "olhar.json").write_text(json.dumps({**olhar, "cantos": None, "momentos": [0, 1, 2], "de_fora": 0}))
        self.assertContains(self.client.get(reverse("video", args=[self.filme.pk])), "até um momento em que a mesa apareça bem")

    def test_lado_de_quem_joga(self):
        self.assertEqual((self.lado(ponta="0"), self.lado(ponta="1")), (1, 2))
        ao_contrario = json.dumps(self.CANTOS[2:] + self.CANTOS[:2])       # a mesma mesa, contada a partir da outra ponta
        self.assertEqual((self.lado(cantos=ao_contrario, ponta="0"), self.lado(cantos=ao_contrario, ponta="1")), (2, 1))
        atras = json.dumps([[420, 600], [860, 600], [760, 380], [520, 380]])
        self.assertEqual((self.lado(cantos=atras, ponta="0"), self.lado(cantos=atras, ponta="1")), (1, 2))

    def test_vai_para_a_fila_com_o_que_a_pessoa_disse(self):
        self.confirmar(comeca_meus=3, comeca_dele=2)
        v = Video.objects.get()
        self.assertEqual((v.situacao, v.cantos, v.mesa_nova, v.do_set, v.ate_set, v.comeca_meus, v.formato), ("fila", self.CANTOS, True, 1, 4, 3, "horizontal"))

    def test_recusa_mesa_impossivel(self):
        ruins = ["", "[]", "nada", json.dumps(self.CANTOS[:3]), json.dumps([[0, 0]] * 4), json.dumps([[300, 520], [940, 440], [340, 440], [980, 520]]),
                 json.dumps([[300, 520], [340, 440], [940, 440], [99999, 520]]), '[[NaN,1],[2,3],[4,5],[6,7]]', '[["a",1],[2,3],[4,5],[6,7]]']
        for cantos in ruins:
            self.assertEqual(self.confirmar(cantos=cantos).status_code, 400, cantos)
        for outros in ({"ponta": "2"}, {"do_set": 3, "ate_set": 2}, {"ate_set": 9}, {"formato": "x"}, {"comeca_meus": -1}, {"do_set": "a"}):
            self.assertEqual(self.confirmar(**outros).status_code, 400, outros)
        self.assertEqual(Video.objects.get().situacao, "mesa")

    def test_nao_mexe_no_meio_da_analise(self):
        Video.objects.update(situacao="rodando")
        self.assertEqual(self.confirmar().status_code, 409)

    def test_comando_da_analise(self):
        with mock.patch.object(trabalho, "navegador_pronto", return_value=True):
            self.confirmar(ate_set=1, ponta="1")
            cmd = trabalho.comando(Video.objects.get())
            self.assertIn("--pontas", cmd)
            self.assertIn("--bola-fora", cmd)
            self.assertEqual([c for c in cmd if c.startswith("--nome")], ["--nome1=Pedro", "--nome2=Ana"])
            Video.objects.update(situacao="mesa")
            self.assertFalse([c for c in cmd if c.startswith("--troca-em")])
            self.confirmar(comeca_meus=3)                                # vários sets: depois do 11 os nomes trocariam de lado
            self.assertIn("--troca-em=5", trabalho.comando(Video.objects.get()))


class Bola(Caso):
    def setUp(self):
        super().setUp()
        self.ana = self.conta("ana@teste.com", "Ana")
        self.filme = self.video(self.partida(self.ana), "bola")
        (self.filme.pasta / "bola.h264").write_bytes(b"x")
        (self.filme.pasta / "bola_info.json").write_text(json.dumps(INFO))
        self.entrar(self.ana)

    def mandar(self, rota, corpo):
        return self.client.post(f"/analise/{rota}?id={self.filme.pk}", json.dumps(corpo) if not isinstance(corpo, bytes) else corpo,
                                content_type="text/plain", headers={"X-Rali": "1"})

    def test_o_que_o_navegador_baixa(self):
        """Os dois motores: o programa vem sempre novo; os pesos podem ficar guardados. Sem o arquivo dos pesos, sobra a biblioteca."""
        pesos = Path(self.enterContext(tempfile.TemporaryDirectory())) / "pesos.bin"
        with mock.patch("jogo.analise.navegador_pronto", return_value=True), mock.patch.dict("jogo.analise.DO_MODELO", pesos=pesos):
            self.assertEqual(self.client.get("/analise/pesos").status_code, 404)
            pesos.write_bytes(b"123")
            r = self.client.get("/analise/pesos")
            self.assertEqual((b"".join(r.streaming_content), r["Cache-Control"]), (b"123", "private, max-age=2592000"))
        for nome in ("bola.js", "placa.js"):
            r = self.client.get("/analise/" + nome)
            self.assertEqual((b"".join(r.streaming_content), r["Cache-Control"]), ((settings.AQUI / nome).read_bytes(), "no-cache"))

    def test_guarda_em_partes_e_continua(self):
        self.assertEqual(self.mandar("bola_parcial", {"de": 0, "feito": 300, "posicoes": {"5": [10, 20], "299": [1, 2]}}).status_code, 200)
        self.assertEqual(self.mandar("bola_parcial", {"de": 0, "feito": 300, "posicoes": {}}).status_code, 409)      # outra janela
        self.assertEqual(self.mandar("bola_parcial", {"de": 300, "feito": 600, "posicoes": {"300": [3, 4]}, "candidatas": {"301": [[5, 6, 0.4, 9]]}}).status_code, 200)
        r = self.client.get("/analise/bola_parcial", {"id": self.filme.pk}).json()
        self.assertEqual(r, {"feito": 600, "posicoes": {"5": [10, 20], "299": [1, 2], "300": [3, 4]}, "candidatas": {"301": [[5, 6, 0.4, 9]]}})

    def trecho(self, de, ate):
        return {"de": de, "feito": ate, "posicoes": {str(q): [q % 1000, 20] for q in range(de, ate)}, "candidatas": {str(q): [[q % 1000, 20, 0.5, 9]] for q in range(de, ate, 2)}}

    def guardado(self):
        r = self.client.get("/analise/bola_parcial", {"id": self.filme.pk}).json()
        return r["feito"], sorted(map(int, r["posicoes"])), r["candidatas"]

    def test_em_partes_da_o_mesmo_que_de_uma_vez(self):
        for de in range(0, 600, 150):
            self.assertEqual(self.mandar("bola_parcial", self.trecho(de, de + 150)).status_code, 200)
            self.assertEqual(self.mandar("bola_parcial", self.trecho(de, de + 150)).status_code, 409)        # a resposta se perdeu e veio de novo
        inteiro = self.trecho(0, 600)
        self.assertEqual(self.client.get("/analise/bola_parcial", {"id": self.filme.pk}).json(), {k: inteiro[k] for k in ("feito", "posicoes", "candidatas")})

    def test_continua_um_video_comecado_na_versao_antiga(self):
        velho = self.trecho(0, 300)
        (self.filme.pasta / "bola_parcial.json").write_text(json.dumps({k: velho[k] for k in ("feito", "posicoes")}))         # de quando nem havia candidatas
        self.assertEqual(self.guardado()[0], 300)
        self.assertEqual(self.mandar("bola_parcial", self.trecho(0, 300)).status_code, 409)
        self.assertEqual(self.mandar("bola_parcial", self.trecho(300, 600)).status_code, 200)
        self.assertEqual(self.guardado()[:2], (600, list(range(600))))

    def test_parte_estragada_e_seguida_de_novo(self):
        for de in (0, 200, 400):
            self.mandar("bola_parcial", self.trecho(de, de + 200))
        (self.filme.pasta / "bola_parte_0000200_0000400.json").write_text('{"posicoes": {"2')
        self.assertEqual(self.guardado()[:2], (200, list(range(200))))
        self.assertEqual(self.mandar("bola_parcial", self.trecho(200, 400)).status_code, 200)
        self.assertEqual(self.guardado()[0], 400)
        self.assertEqual(self.mandar("bola_parcial", self.trecho(400, 500)).status_code, 200)                 # outro tamanho de parte também serve
        self.assertEqual(self.mandar("bola_parcial", self.trecho(500, 600)).status_code, 200)
        self.assertEqual(self.guardado()[:2], (600, list(range(600))))
        self.assertFalse(list(self.filme.pasta.glob("*.part")))

    def test_recusa_partes_estranhas(self):
        for corpo in (b"", b"nada", b"[]", {"de": 0, "feito": 601, "posicoes": {}}, {"de": 0, "feito": 300, "posicoes": {"300": [1, 1]}},
                      {"de": 0, "feito": 300, "posicoes": {"1": [99999, 1]}}, {"de": 0, "feito": 300, "posicoes": {"1": [float("nan"), 1]}},
                      {"de": 0, "feito": 300, "posicoes": {"../x": [1, 1]}}, {"de": True, "feito": 300, "posicoes": {}},
                      *({"de": 0, "feito": 300, "posicoes": {}, "candidatas": {"1": c}} for c in (
                          [[1, 1, 0.5]], [[1, 1, 7, 3]], [[1, -1, 0.5, 3]], [[1, 1, 0.5, 0]], [[1, 1, 0.5, 3]] * 9, "x", 5))):
            self.assertIn(self.mandar("bola_parcial", corpo).status_code, (400, 409), corpo)
        self.assertFalse(list(self.filme.pasta.glob("bola_parte*")))

    def test_estado_pede_a_bola_e_o_fim_volta_para_a_fila(self):
        url = reverse("estado_video", args=[self.filme.pk])
        self.assertTrue(self.client.get(url).json()["pede_bola"])
        with mock.patch("jogo.analise.receber_bola", return_value=True):
            self.assertEqual(self.mandar("bola", {"0": [1, 2]}).status_code, 200)
        self.assertEqual(Video.objects.get().situacao, "fila")
        self.assertFalse(self.client.get(url).json()["pede_bola"])

    def test_passar_para_o_servidor_e_cancelar(self):
        acao = reverse("acao_video", args=[self.filme.pk])
        self.client.post(acao, {"qual": "bola_aqui"})
        v = Video.objects.get()
        self.assertEqual((v.situacao, v.bola_aqui), ("fila", True))
        self.client.post(acao, {"qual": "cancelar"})
        self.assertEqual(Video.objects.get().situacao, "cancelado")
        self.assertEqual(self.client.post(acao, {"qual": "cancelar"}).status_code, 409)
        self.client.post(acao, {"qual": "continuar"})
        self.assertEqual(Video.objects.get().situacao, "olhar")           # a mesa ainda não tinha sido conferida


class Fila(Caso, TransactionTestCase):
    """Roda programinhas de verdade no lugar do rastrear.py e confere o que acontece com cada código de saída."""
    def setUp(self):
        super().setUp()
        self.filme = self.video(self.partida(self.conta("ana@teste.com", "Ana")), "fila")

    def analisar(self, programa):
        with mock.patch.object(trabalho, "comando", return_value=[sys.executable, "-c", programa]):
            trabalho.analisar(trabalho.proximo("fila"))
        return Video.objects.get()

    def test_codigos_de_saida(self):
        for codigo, situacao in ((3, "mesa"), (4, "bola"), (1, "erro")):
            Video.objects.update(situacao="fila")
            self.assertEqual(self.analisar(f"import sys; print('=== Uma etapa'); sys.exit({codigo})").situacao, situacao)

    def test_sem_espaco_em_disco_nem_comeca(self):
        with self.settings(FOLGA_DISCO=1 << 60):
            filme = self.analisar("raise SystemExit(0)")
        self.assertEqual(filme.situacao, "erro")
        self.assertIn("Libere espaço", filme.aviso)

    def test_bola_que_chega_na_hora_de_sair_nao_prende_o_video(self):
        (self.filme.pasta / "bola.json").write_text("{}")
        self.assertEqual(self.analisar("import sys; sys.exit(4)").situacao, "fila")

    def test_pronto_guarda_os_numeros_e_limpa_as_sobras(self):
        numeradas = ["agora_812.jpg", "pedaco_1.mp4", "pedaco_12.mp4", "bola_parte_0000000_0000300.json"]
        for nome in [*trabalho.SOBRAS, *numeradas]:
            (self.filme.pasta / nome).write_bytes(b"x")
        v = self.analisar("import json; print('=== Montando'); json.dump({'ralis': []}, open('resumo.json', 'w'))")
        self.assertEqual((v.situacao, v.resumo, list(v.medidas)), ("pronto", {"ralis": []}, ["Montando", "disco_mb", "Recortando os pontos"]))
        self.assertIn("agora.jpg", trabalho.SOBRAS)
        self.assertFalse([n for n in [*trabalho.SOBRAS, *numeradas] if v.tem(n)])
        self.assertTrue(v.original.exists() and v.tem("vertical.mp4"))

    def test_um_trabalhador_so(self):
        with override_settings(DADOS=self.pasta):
            primeiro = trabalho.ficar_sozinho()
            self.assertIsNotNone(primeiro)
            self.assertIsNone(trabalho.ficar_sozinho())
            primeiro.close()
            segundo = trabalho.ficar_sozinho()
            self.assertIsNotNone(segundo)
            segundo.close()

    def girar(self, situacao, fazer, voltas):
        """Roda a fila `voltas` vezes, sem esperar o tempo de verdade."""
        fim, feitos = threading.Event(), []

        def contar(video):
            feitos.append(video.pk)
            if len(feitos) >= voltas:
                fim.set()
            fazer(video)
        with mock.patch.object(fim, "wait"), mock.patch.object(trabalho, "close_old_connections"), contextlib.redirect_stdout(io.StringIO()):
            trabalho.repetir(fim, situacao, contar)
        return feitos

    def test_video_com_problema_nao_prende_os_outros(self):
        Video.objects.update(situacao="olhar", na_fila_desde=timezone.now())
        outro = self.video(self.partida(self.filme.partida.dono), "olhar", na_fila_desde=timezone.now())

        def olhar(video):
            if video.pk == self.filme.pk:
                raise OSError("a pasta sumiu")
            Video.objects.filter(pk=video.pk).update(situacao="mesa")
        self.assertEqual(self.girar("olhar", olhar, 3), [self.filme.pk, outro.pk, self.filme.pk])       # ganha outra chance, depois dos outros
        v = Video.objects.get(pk=self.filme.pk)
        self.assertEqual((v.situacao, v.aviso, Video.objects.get(pk=outro.pk).situacao), ("erro", trabalho.PAROU, "mesa"))

    def test_falha_no_meio_nao_deixa_o_video_analisando_para_sempre(self):
        with mock.patch.object(trabalho, "comando", side_effect=MemoryError):
            self.girar("fila", trabalho.analisar, 1)
            self.assertEqual(Video.objects.get().situacao, "fila")
            self.girar("fila", trabalho.analisar, 2)
        self.assertEqual(Video.objects.get().situacao, "erro")

    def test_cancelado_nao_volta_por_causa_de_uma_falha(self):
        def falhar(video):
            Video.objects.update(situacao="cancelado")
            raise OSError
        self.girar("fila", falhar, 1)
        self.assertEqual(Video.objects.get().situacao, "cancelado")

    def test_se_a_fila_falha_o_programa_que_ela_abriu_nao_fica_solto(self):
        abertos, abrir = [], trabalho.subprocess.Popen

        def lembrar(*a, **k):
            abertos.append(abrir(*a, **k))
            return abertos[-1]
        with mock.patch.object(trabalho.subprocess, "Popen", side_effect=lembrar), mock.patch.object(trabalho.time, "time", side_effect=OSError), self.assertRaises(OSError):
            trabalho.rodar(self.filme, [sys.executable, "-c", "print('=== Etapa', flush=True); import time; time.sleep(60)"])
        self.assertIsNotNone(abertos[0].poll())

    def test_fechar_o_programa_para_a_analise_que_depois_continua(self):
        comecou = time.monotonic()
        trabalho.FECHANDO.set()
        self.addCleanup(trabalho.FECHANDO.clear)
        v = self.analisar("import time; time.sleep(60)")
        self.assertLess(time.monotonic() - comecou, 20)
        self.assertEqual((v.situacao, v.aviso), ("rodando", ""))                 # quem abre de novo põe na fila (teste de baixo)

    def test_banco_ocupado_nao_tira_o_botao_de_cancelar(self):
        comecou = time.monotonic()
        with mock.patch.object(trabalho, "Video") as banco:
            parar = banco.objects.filter.return_value.values_list.return_value.first
            parar.side_effect = [OperationalError("database is locked"), True]      # na primeira pergunta o banco não responde; na segunda, a pessoa cancelou
            codigo, *_ = trabalho.rodar(self.filme, [sys.executable, "-c", "import time; time.sleep(60)"])
        self.assertEqual(parar.call_count, 2)
        self.assertNotEqual(codigo, 0)
        self.assertLess(time.monotonic() - comecou, 20)

    def test_interrompido_volta_para_a_fila(self):
        Video.objects.update(situacao="rodando")
        fim = threading.Event()
        fim.set()
        with mock.patch.object(trabalho.navegador, "preparar"), mock.patch.object(trabalho.threading, "Thread"):
            trabalho.trabalhar(fim)
        self.assertEqual(Video.objects.get().situacao, "fila")


class Ajudante(SimpleTestCase):
    def test_quem_analisa_os_videos_e_aberto_de_novo_se_cair(self):
        with tempfile.TemporaryDirectory() as pasta, contextlib.redirect_stdout(io.StringIO()) as dito, mock.patch.object(abrir.Ajudante, "ESPERA", 0.01):
            vezes = Path(pasta) / "vezes"
            a = abrir.Ajudante([sys.executable, "-c", f"import os, time; f = open({str(vezes)!r}, 'a'); f.write('x'); f.close(); time.sleep(60 if os.path.getsize({str(vezes)!r}) > 2 else 0)"])
            limite = time.monotonic() + 20
            while time.monotonic() < limite and not (vezes.exists() and vezes.stat().st_size > 2):
                time.sleep(0.05)
            a.fechar()
            a.processo.wait(10)
            time.sleep(0.2)
            self.assertEqual(vezes.read_text(), "xxx")                         # caiu duas vezes, ficou na terceira e não voltou depois de fechado
        self.assertEqual(dito.getvalue().count("Abrindo de novo"), 2)


class Copia(Caso):
    def test_copia_abre_inteira_e_guarda_so_as_ultimas(self):
        banco = self.pasta / "rali.sqlite3"
        with closing(sqlite3.connect(banco)) as b:
            b.execute("create table t (x)")
            b.execute("insert into t values (7)")
            b.commit()
        settings.COPIAS.mkdir()
        for dia in range(1, 21):
            (settings.COPIAS / f"rali-2026-01-{dia:02}.sqlite3").touch()
        (settings.COPIAS / "minha-copia.sqlite3").touch()
        with mock.patch.dict(settings.DATABASES["default"], {"NAME": banco}):
            nova = copia.do_dia()
            self.assertIsNone(copia.do_dia())
        with closing(sqlite3.connect(nova)) as b:
            self.assertEqual(b.execute("select x from t").fetchone(), (7,))
        self.assertEqual(len(list(settings.COPIAS.glob("rali-*.sqlite3"))), copia.GUARDAR)
        self.assertTrue((settings.COPIAS / "minha-copia.sqlite3").exists())
        self.assertIsInstance(nova, Path)
