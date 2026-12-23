"""Envio em pedaços, conferência da mesa, posições da bola em partes, fila e cópia de segurança."""
import json
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import TransactionTestCase, override_settings
from django.urls import reverse

from jogo import copia, trabalho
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
        return self.client.post(reverse("receber_parte", args=[pk]) + f"?de={de}", dados, content_type="application/octet-stream")

    def test_envia_em_pedacos_e_retoma(self):
        conteudo = bytes(range(250)) * 10
        pk = self.criar().json()["id"]
        self.assertEqual(self.parte(pk, 0, conteudo[:1000]).json(), {"recebido": 1000})
        # caiu e a pessoa escolheu o arquivo de novo: mesmo vídeo, a partir de onde parou
        self.assertEqual(self.criar().json(), {"id": pk, "recebido": 1000})
        r = self.parte(pk, 0, conteudo[:1000])                       # pedaço repetido não estraga nada
        self.assertEqual((r.status_code, r.json()["recebido"]), (409, 1000))
        self.parte(pk, 1000, conteudo[1000:2000])
        self.parte(pk, 2000, conteudo[2000:])
        v = Video.objects.get()
        self.assertEqual((v.situacao, v.original.read_bytes()), ("olhar", conteudo))
        self.assertEqual(self.parte(pk, 2500, b"mais").status_code, 409)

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
        self.assertContains(r, "<b>1:09</b>")
        for n, m in enumerate(r.context["olhar"]["momentos"]):
            (self.filme.pasta / f"momento_{n}.jpg").write_bytes(b"foto %d" % n)
            foto = self.client.get(m["url"])
            self.assertEqual((foto["Content-Type"], b"".join(foto)), ("image/jpeg", b"foto %d" % n))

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

    def test_recusa_partes_estranhas(self):
        for corpo in (b"", b"nada", b"[]", {"de": 0, "feito": 601, "posicoes": {}}, {"de": 0, "feito": 300, "posicoes": {"300": [1, 1]}},
                      {"de": 0, "feito": 300, "posicoes": {"1": [99999, 1]}}, {"de": 0, "feito": 300, "posicoes": {"1": [float("nan"), 1]}},
                      {"de": 0, "feito": 300, "posicoes": {"../x": [1, 1]}}, {"de": True, "feito": 300, "posicoes": {}},
                      *({"de": 0, "feito": 300, "posicoes": {}, "candidatas": {"1": c}} for c in (
                          [[1, 1, 0.5]], [[1, 1, 7, 3]], [[1, -1, 0.5, 3]], [[1, 1, 0.5, 0]], [[1, 1, 0.5, 3]] * 9, "x", 5))):
            self.assertIn(self.mandar("bola_parcial", corpo).status_code, (400, 409), corpo)
        self.assertFalse(self.filme.tem("bola_parcial.json"))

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
        numeradas = ["agora_812.jpg", "pedaco_1.mp4", "pedaco_12.mp4"]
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

    def test_interrompido_volta_para_a_fila(self):
        import threading
        Video.objects.update(situacao="rodando")
        fim = threading.Event()
        fim.set()
        with mock.patch.object(trabalho.navegador, "preparar"), mock.patch.object(trabalho.threading, "Thread"):
            trabalho.trabalhar(fim)
        self.assertEqual(Video.objects.get().situacao, "fila")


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
