"""O que a pessoa informa e corrige não pode desandar: o placar mexe nos sets e nos lados, a marca na mesa é de quem perdeu o ponto, o envio
retomado é do mesmo arquivo e o vídeo sem pontos também aceita um marcado à mão."""
import hashlib
import io
import json
import shutil
import subprocess
from unittest import mock, skipUnless

from django.conf import settings
from django.urls import reverse

from jogo import contagem, mapa, relatorio, trabalho
from jogo.models import Partida, Ponto, SetJogado, Video

from .apoio import Caso
from .test_pontos import ComPontos, achado


class PlacarCorrigido(ComPontos):
    def setUp(self):
        super().setUp()
        self.entrar(self.ana)

    def editar(self, *sets, jogo=None, melhor_de=5):
        jogo = jogo or self.jogo
        dados = {"adversario_nome": "Pedro", "data": jogo.data.isoformat(), "local": "", "melhor_de": melhor_de}
        for n, (meus, dele) in enumerate(sets, 1):
            dados |= {f"meus_{n}": meus, f"dele_{n}": dele}
        r = self.client.post(reverse("editar_partida", args=[jogo.pk]), dados)
        self.assertEqual(r.status_code, 302, r.context and r.context["form"].errors)

    def conferir(self, ganhei, filme=None, **campos):
        """Um vídeo com todos os pontos conferidos."""
        filme = filme or self.filme
        Video.objects.filter(pk=filme.pk).update(resumo={"fps": 30}, **campos)
        for p, g in zip(self.analisar([achado(n, saca=n // 2 % 2) for n in range(len(ganhei))], filme), ganhei):
            Ponto.objects.filter(pk=p.pk).update(ganhei=g)
        contagem.recontar(Video.objects.get(pk=filme.pk))

    def onde(self, filme=None):
        return [(p.do_set, p.meu_lado) for p in (filme or self.filme).pontos.filter(vale=True)]

    def o_do_documento(self):
        self.editar((11, 7))
        self.conferir([n % 2 == 0 for n in range(16)] + [True] * 4, do_set=1, ate_set=2)
        self.assertEqual(self.onde()[17:], [(1, 0), (2, 1), (2, 1)])

    def test_corrigir_o_placar_muda_o_set_e_o_lado_na_hora(self):
        self.o_do_documento()
        self.editar((11, 8))
        self.assertEqual(self.onde()[17:], [(1, 0), (1, 0), (2, 1)])

    def test_todas_as_telas_concordam_depois_da_correcao(self):
        self.o_do_documento()
        self.editar((11, 8))
        tela = self.client.get(reverse("conferir_pontos", args=[self.filme.pk]))
        self.assertEqual([len(s["pontos"]) for s in tela.context["sets"]], [19, 1])
        no_mapa = mapa.buscar(self.ana, do_set=2)
        self.assertEqual(len(no_mapa), 1)
        self.assertEqual([len([p for p in mapa.buscar(self.ana, partida=self.jogo) if p.do_set == s["numero"]]) for s in relatorio.da_partida(self.ana, self.jogo, "D")["sets"]], [19, 1])
        from jogo import levar
        self.assertEqual([linha[2] for linha in levar.dos_pontos(self.ana)], [1] * 19 + [2])
        trabalho.pontos_da_pessoa(Video.objects.get(pk=self.filme.pk))
        self.assertEqual([p["set"] for p in json.loads((self.filme.pasta / "pontos_meus.json").read_text())["pontos"]], [1] * 19 + [2])

    def test_a_marca_de_comeco_de_set_feita_a_mao_continua(self):
        self.o_do_documento()
        marcado = self.filme.pontos.all()[10]
        Ponto.objects.filter(pk=marcado.pk).update(abre_set=True)
        self.editar((11, 8))
        self.assertEqual([s for s, _ in self.onde()], [1] * 10 + [2] * 10)
        self.assertEqual([p.pk for p in self.filme.pontos.filter(abre_set=True)], [marcado.pk])

    def test_video_que_comeca_no_meio_do_set(self):
        self.editar((11, 7), (11, 5))
        self.conferir([True] * 6, do_set=1, ate_set=2, comeca_meus=9, comeca_dele=5)               # faltam 4 pontos para o set 1 acabar
        self.assertEqual([s for s, _ in self.onde()], [1, 1, 1, 1, 2, 2])
        self.editar((11, 9), (11, 5))
        self.assertEqual([s for s, _ in self.onde()], [1] * 6)

    def test_muda_todos_os_videos_da_partida_e_nenhum_de_outra(self):
        outro = self.video(self.jogo, "pronto", meu_lado=2)
        alheio = self.video(self.partida(self.ana, "Bia", sets=((2, 1),)), "pronto", meu_lado=1)
        for filme in (self.filme, outro, alheio):
            self.conferir([True, True, False, True], filme, ate_set=2)
        self.editar((3, 0))
        self.assertEqual((self.onde(), self.onde(outro)), ([(1, 0)] * 3 + [(2, 1)], [(1, 1)] * 3 + [(2, 0)]))
        self.assertEqual(self.onde(alheio), [(1, 0)] * 3 + [(2, 1)])
        self.editar((3, 1))
        self.assertEqual((self.onde(), self.onde(outro)), ([(1, 0)] * 4, [(1, 1)] * 4))

    def test_dez_a_dez_vai_ate_dois_de_vantagem(self):
        dono = [n % 2 == 0 for n in range(20)] + [True, False, True, True, True]                  # 10 a 10, 11 a 11, 13 a 11
        self.conferir(dono, do_set=1, ate_set=2)
        self.assertEqual([s for s, _ in self.onde()], [1] * 24 + [2])
        self.editar((13, 11))
        self.assertEqual([s for s, _ in self.onde()], [1] * 24 + [2])

    def test_mudar_o_melhor_de_liga_a_troca_aos_cinco(self):
        self.conferir([True] * 7, do_set=3, ate_set=3)
        self.assertEqual({lado for _, lado in self.onde()}, {0})
        self.editar((11, 5), (5, 11), melhor_de=3)
        self.assertEqual([lado for _, lado in self.onde()], [0] * 5 + [1] * 2)
        self.editar((11, 5), (5, 11), melhor_de=5)
        self.assertEqual({lado for _, lado in self.onde()}, {0})

    def test_video_de_um_set_que_a_partida_nao_tem_mais_avisa_e_nao_perde_nada(self):
        self.conferir([True] * 11 + [False] * 3, do_set=4, ate_set=5)
        antes = self.onde()
        self.editar((11, 5), melhor_de=3)
        v = Video.objects.get(pk=self.filme.pk)
        self.assertEqual((v.do_set, v.ate_set, v.pontos.count()), (4, 5, 14))
        self.assertEqual([s for s, _ in self.onde()], [4] * 11 + [5] * 3)
        for tela in (reverse("partida", args=[self.jogo.pk]), reverse("video", args=[v.pk])):
            self.assertContains(self.client.get(tela), "Este vídeo diz mostrar os sets 4 a 5, mas a partida é melhor de 3")
        self.editar((11, 5), melhor_de=5)
        self.assertEqual(self.onde(), antes)
        self.assertNotContains(self.client.get(reverse("video", args=[v.pk])), "diz mostrar")

    def acertar_sets(self, **campos):
        return self.client.post(reverse("acao_video", args=[self.filme.pk]), {"qual": "sets", "do_set": 1, "ate_set": 1, "comeca_meus": 0, "comeca_dele": 0, **campos})

    def test_corrigir_os_sets_do_video_nao_pede_analise_nova(self):
        self.conferir([True] * 13, do_set=1, ate_set=1)
        self.assertEqual(self.acertar_sets(ate_set=2).status_code, 200)
        v = Video.objects.get(pk=self.filme.pk)
        self.assertEqual((v.situacao, v.ate_set), ("pronto", 2))
        self.assertEqual(self.onde(), [(1, 0)] * 11 + [(2, 1)] * 2)
        self.assertEqual(self.acertar_sets(ate_set=2, comeca_meus=9).status_code, 200)
        self.assertEqual([s for s, _ in self.onde()], [1] * 2 + [2] * 11)
        for ruim in ({"do_set": 3, "ate_set": 2}, {"ate_set": 6}, {"comeca_meus": -1}, {"do_set": "x"}):
            self.assertEqual(self.acertar_sets(**ruim).status_code, 400, ruim)

    def test_confirmar_a_mesa_conta_de_novo_antes_de_montar(self):
        """O vídeo é montado com o que está no banco: a conta não pode esperar o fim da análise."""
        self.conferir([True] * 13, do_set=1, ate_set=1)
        cantos = [[300, 520], [340, 440], [940, 440], [980, 520]]
        Video.objects.filter(pk=self.filme.pk).update(cantos=cantos)
        r = self.client.post(reverse("confirmar_mesa", args=[self.filme.pk]), {"cantos": json.dumps(cantos), "ponta": "1", "do_set": 1, "ate_set": 2, "formato": "vertical"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.onde(), [(1, 1)] * 11 + [(2, 0)] * 2)
        self.assertFalse(Video.objects.get(pk=self.filme.pk).mesa_nova)

    def test_video_montado_com_placar_velho_e_avisado(self):
        self.o_do_documento()
        v = Video.objects.get(pk=self.filme.pk)
        trabalho.comando(v)                                          # foi montado agora, com o placar de agora
        Video.objects.filter(pk=v.pk).update(resumo={"fps": 30, "placar": [3, 1]})
        tela, aviso = reverse("video", args=[v.pk]), "Este vídeo foi feito com o placar antigo"
        self.assertNotContains(self.client.get(tela), aviso)
        self.editar((11, 8))
        self.assertContains(self.client.get(tela), aviso)
        self.assertContains(self.client.get(tela), "Refazer o vídeo")
        self.editar((11, 7))                                          # voltou ao que era: o vídeo está certo de novo
        self.assertNotContains(self.client.get(tela), aviso)
        self.editar((11, 8))
        Video.objects.filter(pk=v.pk).update(original_apagado="2026-12-01T00:00Z")
        self.assertContains(self.client.get(tela), aviso)
        self.assertNotContains(self.client.get(tela), "Refazer o vídeo")


class LugarDaUltimaBola(ComPontos):
    def setUp(self):
        super().setUp()
        self.entrar(self.ana)

    def tocar(self, p, **campos):
        r = self.client.post(reverse("salvar_ponto", args=[p.pk]), campos)
        self.assertEqual(r.status_code, 200, r.content)
        p.refresh_from_db()
        return p.caiu

    def test_a_marca_nao_passa_para_a_outra_pessoa(self):
        for primeiro, depois in (("1", "0"), ("0", "1")):
            with self.subTest(primeiro=primeiro):
                p = self.analisar([achado(0, certeza=0.1)])[0]
                self.tocar(p, ganhei=primeiro)
                self.assertEqual(self.tocar(p, u="0.2", v="0.1"), {"u": 0.2, "v": 0.1})
                self.assertNotEqual(self.tocar(p, ganhei=depois), {"u": 0.2, "v": 0.1})
                self.assertNotIn("curta-esquerda", mapa.montar(self.ana, "D")["perdi" if depois == "0" else "ganhei"]["zonas"])
                self.assertEqual(self.tocar(p, ganhei=primeiro), {"u": 0.2, "v": 0.1})             # desfez a troca: a marca volta
                Ponto.objects.all().delete()

    def test_a_tela_pede_o_lugar_de_novo(self):
        p = self.analisar([achado(0, certeza=0.1)])[0]
        self.tocar(p, ganhei="1", u="0.2", v="0.1")
        r = self.client.post(reverse("salvar_ponto", args=[p.pk]), {"ganhei": "0"}).json()["pontos"][0]
        self.assertEqual((r["lugar_meu"], r["lugar_do_outro"], r["caiu"]), (False, True, None))

    def test_lugar_novo_no_mesmo_pedido_vale(self):
        p = self.analisar([achado(0, certeza=0.1)])[0]
        self.tocar(p, ganhei="1", u="0.2", v="0.1")
        self.assertEqual(self.tocar(p, ganhei="0", u="0.7", v="0.8"), {"u": 0.7, "v": 0.8})

    def test_corrigir_sem_mudar_quem_ganhou_mantem_a_marca(self):
        p = self.analisar([achado(0, certeza=0.1)])[0]
        self.tocar(p, ganhei="1", u="0.2", v="0.1")
        self.assertEqual(self.tocar(p, como="rede"), {"u": 0.2, "v": 0.1})
        self.assertEqual(self.tocar(p, ganhei="1", como="fora"), {"u": 0.2, "v": 0.1})

    def test_desfazer_a_confirmacao(self):
        a, b = self.analisar([achado(0), achado(1)])                 # palpite: ganhei os dois
        self.tocar(a, ganhei="1", u="0.2", v="0.1")
        self.assertEqual(self.tocar(a, ganhei="", como=""), {"u": 0.2, "v": 0.1})                    # o palpite concorda
        self.tocar(b, ganhei="0", u="0.2", v="0.1")
        self.assertNotEqual(self.tocar(b, ganhei="", como=""), {"u": 0.2, "v": 0.1})                 # o palpite diz o contrário

    def test_reanalise_guarda_a_marca_e_a_medicao_separadas(self):
        p = self.analisar([achado(0)])[0]
        self.tocar(p, u="0.2", v="0.1")                              # ainda é palpite: ganhei
        depois = self.analisar([achado(0, saca=1, perdeu=0)])[0]     # a análise nova diz que perdi
        self.assertEqual((depois.pk, depois.quiques[-1]["u"], depois.lugar["u"]), (p.pk, 0.1, 0.2))
        self.assertEqual(depois.caiu, {"u": 0.1, "v": 0.9})
        self.assertEqual(self.tocar(depois, ganhei="1"), {"u": 0.2, "v": 0.1})

    def test_sem_dono_nao_da_para_marcar(self):
        p = self.analisar([achado(0, certeza=0.1)])[0]
        r = self.client.post(reverse("salvar_ponto", args=[p.pk]), {"u": "0.2", "v": "0.1"})
        self.assertEqual(r.status_code, 400)


def prova(dados, bloco=None):
    """A mesma conta do envio.js: o resumo dos resumos de cada bloco."""
    bloco = bloco or settings.PEDACO
    return hashlib.sha256("".join(hashlib.sha256(dados[i:i + bloco]).hexdigest() for i in range(0, len(dados), bloco)).encode()).hexdigest()


class Retomada(Caso):
    A, B = b"AAAAAAAA", b"BBBBBBBB"

    def setUp(self):
        super().setUp()
        self.ana = self.conta("ana@teste.com", "Ana")
        self.jogo = self.partida(self.ana)
        self.entrar(self.ana)

    def criar(self, conteudo, **mais):
        return self.client.post(reverse("criar_video", args=[self.jogo.pk]), {"nome": "jogo.mp4", "tamanho": len(conteudo), **mais}).json()

    def escolher(self, conteudo):
        """O que a página faz quando a pessoa escolhe um arquivo."""
        r = self.criar(conteudo)
        if "incompletos" in r:
            r = self.criar(conteudo, provas=json.dumps([{"id": i["id"], "ate": i["recebido"], "prova": prova(conteudo[:i["recebido"]], r["bloco"])} for i in r["incompletos"]]))
        return r

    def parte(self, envio, de, dados):
        return self.client.post(reverse("receber_parte", args=[envio["id"]]) + f"?de={de}", dados, content_type="application/octet-stream", headers={"X-Envio": envio.get("chave", "")})

    def test_outro_arquivo_com_o_mesmo_nome_e_tamanho_comeca_outro_envio(self):
        a = self.escolher(self.A)
        self.parte(a, 0, self.A[:4])
        b = self.escolher(self.B)
        self.assertNotEqual(b["id"], a["id"])
        self.assertEqual(b["recebido"], 0)
        self.parte(b, 0, self.B)
        self.assertEqual(Video.objects.get(pk=b["id"]).original.read_bytes(), self.B)
        de_novo = self.escolher(self.A)                              # o primeiro continua de onde estava
        self.assertEqual((de_novo["id"], de_novo["recebido"]), (a["id"], 4))
        self.parte(de_novo, 4, self.A[4:])
        self.assertEqual(Video.objects.get(pk=a["id"]).original.read_bytes(), self.A)

    def test_sem_a_prova_ou_com_prova_errada_nao_retoma(self):
        a = self.escolher(self.A)
        self.parte(a, 0, self.A[:4])
        self.assertNotIn("id", self.criar(self.B))
        for ruim in ("nada", "[1]", "{}", '[{"id": 5}]', json.dumps([{"id": a["id"], "ate": 4, "prova": prova(self.B[:4])}]), json.dumps([{"id": a["id"], "ate": 0, "prova": prova(b"")}])):
            r = self.criar(self.B, provas=ruim)
            self.assertNotEqual(r.get("id"), a["id"], ruim)

    def test_arquivo_diferente_so_no_segundo_bloco(self):
        with self.settings(PEDACO=4):
            igual = self.A[:4]
            a = self.escolher(self.A + b"1234")
            self.parte(a, 0, igual)
            self.parte(a, 4, self.A[4:])
            b = self.escolher(igual + b"BBBB1234")
            self.assertNotEqual(b["id"], a["id"])

    def test_a_segunda_aba_toma_o_envio_e_a_primeira_para(self):
        """As duas começaram juntas, com arquivos diferentes, antes de qualquer byte chegar."""
        um, dois = self.escolher(self.A), self.escolher(self.B)
        self.assertEqual(self.parte(dois, 0, self.B[:4]).status_code, 200)
        r = self.parte(um, 0, self.A[:4])
        if um["id"] == dois["id"]:
            self.assertEqual(r.status_code, 409)
            self.assertNotIn("recebido", r.json(), "a primeira aba não pode continuar com o arquivo dela em cima do outro")
        self.parte(um, 4, self.A[4:])
        self.parte(dois, 4, self.B[4:])
        self.assertEqual(Video.objects.get(pk=dois["id"]).original.read_bytes(), self.B)

    def test_gravacao_recusada_nao_toca_no_que_ja_foi_aceito(self):
        """A aba atrasada leu que nada tinha chegado e tenta gravar outra coisa por cima."""
        envio = self.escolher(self.A)
        atrasado = Video.objects.get()
        self.parte(envio, 0, self.A[:4])
        with mock.patch("jogo.videos.meu_video", return_value=atrasado):
            self.assertEqual(self.parte(envio, 0, b"XXXX").status_code, 409)
        self.assertEqual(atrasado.original.read_bytes(), self.A[:4])

    def test_resposta_perdida_pedaco_repetido_e_uma_entrada_so_na_fila(self):
        envio = self.escolher(self.A)
        with mock.patch("jogo.videos.por_na_fila", wraps=trabalho.por_na_fila) as fila:
            self.parte(envio, 0, self.A[:4])
            r = self.parte(envio, 0, self.A[:4])                     # a resposta se perdeu e a página mandou de novo
            self.assertEqual((r.status_code, r.json()["recebido"]), (409, 4))
            self.assertEqual(self.parte(envio, 4, self.A[4:]).status_code, 200)
            self.assertEqual(self.parte(envio, 4, self.A[4:]).status_code, 409)
            self.assertEqual(fila.call_count, 1)
        v = Video.objects.get()
        self.assertEqual((v.situacao, v.original.read_bytes()), ("olhar", self.A))

    def test_conexao_que_cai_no_meio_do_pedaco(self):
        envio = self.escolher(self.A)
        self.parte(envio, 0, self.A[:4])
        r = self.client.generic("POST", reverse("receber_parte", args=[envio["id"]]) + "?de=4", b"AA", content_type="application/octet-stream", headers={"X-Envio": envio.get("chave", "")},
                                **{"CONTENT_LENGTH": "4", "wsgi.input": io.BytesIO(b"AA")})
        self.assertEqual(r.status_code, 400)
        v = Video.objects.get()
        self.assertEqual((v.recebido, v.original.read_bytes()), (4, self.A[:4]))
        self.parte(self.escolher(self.A), 4, self.A[4:])
        self.assertEqual(v.original.read_bytes(), self.A)

    def test_o_envio_de_outra_pessoa_nao_aparece(self):
        self.parte(self.escolher(self.A), 0, self.A[:4])
        beto = self.conta("beto@teste.com", "Beto")
        self.entrar(beto)
        jogo = self.partida(beto)
        r = self.client.post(reverse("criar_video", args=[jogo.pk]), {"nome": "jogo.mp4", "tamanho": 8}).json()
        self.assertEqual(r["recebido"], 0)
        self.assertNotIn("incompletos", r)


    @skipUnless(shutil.which("node"), "sem o Node")
    def test_o_celular_em_http_faz_a_mesma_conta(self):
        """Sem https o navegador não empresta a conta dele: a do resumo.js precisa dar o mesmo, em todos os tamanhos que mudam o caminho."""
        programa = (settings.AQUI / "jogo/static/jogo/resumo.js").read_text(encoding="utf-8")
        tamanhos = [0, 1, 55, 56, 63, 64, 65, 119, 120, 1000, 100003]
        fala = "for (const n of %s) console.log(resumirAqui(Uint8Array.from({length: n}, (_, i) => i * 7 + n & 255)))" % tamanhos
        saida = subprocess.run(["node", "-"], input=programa + fala, capture_output=True, text=True, encoding="utf-8", check=True).stdout.split()
        self.assertEqual(saida, [hashlib.sha256(bytes((i * 7 + n) & 255 for i in range(n))).hexdigest() for n in tamanhos])


class VideoSemPontos(ComPontos):
    def setUp(self):
        super().setUp()
        self.entrar(self.ana)
        for nome in ("fonte.mp4", "clip.mp4"):
            (self.filme.pasta / nome).write_bytes(b"x")
        (self.filme.pasta / "clip.json").write_text(json.dumps({"inicio": 0, "duracao": 20.0, "continuo": True}))
        self.tela = reverse("video", args=[self.filme.pk])

    def marcar(self, ini, fim):
        with mock.patch("jogo.telas_pontos.recortar", return_value=True):
            return self.client.post(reverse("novo_ponto", args=[self.filme.pk]), {"ini": ini, "fim": fim})

    def test_da_para_marcar_o_primeiro_ponto(self):
        self.analisar([])
        r = self.client.get(self.tela)
        self.assertContains(r, 'id="guardar-ponto"')
        r = self.marcar(3, 8)
        self.assertEqual(r.status_code, 200, r.content)
        p = self.filme.pontos.get()
        self.assertEqual(self.client.get(r.json()["ir"]).status_code, 200)
        self.client.post(reverse("salvar_ponto", args=[p.pk]), {"ganhei": "1"})
        r = self.client.get(reverse("relatorio", args=[self.jogo.pk]))
        self.assertEqual(r.context["dados"]["linhas"][0], ("Pontos ganhos", 1, 0))
        self.assertContains(self.client.get(reverse("partida", args=[self.jogo.pk])), reverse("relatorio", args=[self.jogo.pk]))

    def test_o_trecho_precisa_caber_no_video(self):
        self.analisar([])
        for ini, fim in ((18, 25), (30, 35), (-1, 3)):
            self.assertEqual(self.marcar(ini, fim).status_code, 400, (ini, fim))
        self.assertEqual(self.marcar(15, 20).status_code, 200)       # até o último instante

    def test_todos_os_pontos_descartados(self):
        self.analisar([achado(0)])
        Ponto.objects.update(vale=False)
        r = self.client.get(self.tela)
        self.assertContains(r, 'id="guardar-ponto"')
        self.assertNotContains(r, "Todos os pontos conferidos")
        self.assertEqual(self.marcar(3, 8).status_code, 200)

    def test_sem_o_video_inteiro_ou_com_analise_antiga_nao_oferece(self):
        self.analisar([])
        (self.filme.pasta / "clip.mp4").unlink()
        self.assertNotContains(self.client.get(self.tela), 'id="guardar-ponto"')
        self.assertEqual(self.marcar(3, 8).status_code, 409)
        (self.filme.pasta / "pontos.json").unlink()
        self.assertContains(self.client.get(self.tela), "Analisar de novo")
