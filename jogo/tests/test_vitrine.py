"""O vídeo da página inicial é a única coisa de alguém que abre sem entrar: só o trecho escolhido, e some junto com o original."""
import json
from io import StringIO
from unittest import mock

import cv2
import numpy as np
from django.core.management import CommandError, call_command
from django.urls import reverse

from jogo import arquivos, vitrine

from .apoio import Caso


class Vitrine(Caso):
    def setUp(self):
        super().setUp()
        self.ana = self.conta("ana@teste.com", "Ana", is_staff=True)
        self.filme = self.video(self.partida(self.ana, "Pedro Secreto"), "pronto")

    def escolher(self, dono=None):
        pasta = self.pasta / "vitrine"
        pasta.mkdir()
        for nome in vitrine.ARQUIVOS:
            (pasta / nome).write_bytes(b"0123456789")
        (pasta / "origem.txt").write_text(str(dono or self.filme.pk))

    def abrir(self, nome):
        return self.client.get(reverse("vitrine", args=[nome]))

    def test_sem_escolher_nada_abre_e_a_pagina_usa_o_desenho(self):
        for nome in vitrine.ARQUIVOS:
            self.assertEqual(self.abrir(nome).status_code, 404)
        r = self.client.get("/")
        self.assertNotContains(r, "<video")
        self.assertContains(r, "jogo/rali.json")

    def test_escolhido_abre_sem_entrar_e_mais_nada(self):
        self.escolher()
        for nome in vitrine.ARQUIVOS:
            self.assertEqual(self.abrir(nome).status_code, 200)
        for nome in ("origem.txt", "original.mp4", "..", "..%2Fchave.txt"):
            self.assertEqual(self.client.get(f"/vitrine/{nome}").status_code, 404, nome)
        r = self.client.get("/")
        self.assertContains(r, "<video")
        self.assertNotContains(r, "Pedro Secreto")
        self.assertNotContains(r, str(self.filme.pk))
        self.assertEqual(self.client.get(reverse("arquivo_video", args=[self.filme.pk, "pronto"])).status_code, 302)      # o original continua fechado

    def test_o_navegador_pode_pedir_um_pedaco(self):
        self.escolher()
        r = self.client.get(reverse("vitrine", args=["video.mp4"]), headers={"Range": "bytes=2-4"})
        self.assertEqual((r.status_code, b"".join(r.streaming_content)), (206, b"234"))

    def test_apagar_o_original_tira_da_pagina_inicial(self):
        outro = self.video(self.filme.partida, "pronto")
        self.escolher()
        with self.captureOnCommitCallbacks(execute=True):
            outro.delete()
        self.assertTrue(vitrine.versao())
        with self.captureOnCommitCallbacks(execute=True):
            self.ana.delete()                                  # a conta inteira
        self.assertFalse((self.pasta / "vitrine").exists())

    def test_a_varredura_tira_o_que_ficou_para_tras(self):
        self.escolher("0" * 8 + "-0000-0000-0000-" + "0" * 12)
        arquivos.varrer()
        self.assertFalse((self.pasta / "vitrine").exists())
        self.escolher()
        arquivos.varrer()
        self.assertTrue(vitrine.versao())

    def test_comando(self):
        with self.assertRaises(CommandError):
            call_command("vitrine", "nao-existe")
        with self.assertRaises(CommandError):
            call_command("vitrine")
        with self.assertRaises(CommandError):                  # ainda sem os pontos separados
            call_command("vitrine", str(self.filme.pk))
        self.escolher()
        call_command("vitrine", "--tirar", stdout=StringIO())
        self.assertEqual(vitrine.versao(), 0)

    def test_fazer_recorta_o_maior_rali_e_desfoca_quem_nao_joga(self):
        de = self.filme.pasta
        listras = np.zeros((180, 320, 3), np.uint8)
        listras[:, ::4] = listras[:, 1::4] = 255
        grava = cv2.VideoWriter(str(de / "clip.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 20, (320, 180))
        for q in range(80):
            quadro = listras.copy()
            quadro[40:160, 20:80] = np.roll(listras, q, 1)[40:160, 20:80]      # só o jogador se mexe
            grava.write(quadro)
        grava.release()
        quique = lambda q, lado: {"quadro": q, "x": 0.6 + lado * 1.4, "y": 0.5, "lado": lado, "visto": True}
        (de / "pontos.json").write_text(json.dumps({"fps": 20, "posicoes": {str(q): [100 + q, 90] for q in range(80)}, "pontos": [
            {"ini": 2, "fim": 12, "batidas": [[2, 0]], "quiques": [quique(5, 0)]},
            {"ini": 30, "fim": 50, "batidas": [[30, 0], [40, 1]], "quiques": [quique(32, 0), quique(36, 1), {"quadro": 44, "x": None, "y": None, "lado": 0, "visto": False}]}]}))
        (de / "mesa.json").write_text(json.dumps({"pontos": [[120, 100], [130, 80], [190, 80], [200, 100], [160, 80], [160, 100]]}))
        (de / "jogadores.json").write_text(json.dumps({str(q): {"ESQUERDA": {"caixa": [20, 40, 80, 160]}} for q in range(80)}))

        def recortar(quadro, caixa, *_):
            (a, b, c, d), dele = caixa, np.zeros(quadro.shape[:2], np.float32)
            dele[b:d, a:c + 200] = 1                          # pegou também quem está parado atrás
            return dele, dele * 0
        with mock.patch.object(vitrine, "recortar", recortar):
            call_command("vitrine", str(self.filme.pk)[:8], stdout=StringIO())
        dados = json.loads(b"".join(self.abrir("rali.json").streaming_content))
        self.assertEqual((dados["golpes"], [q["t"] for q in dados["quiques"]]), ([0.7, 1.2], [0.8, 1.0]))      # começa 0,7 s antes do rali
        self.assertEqual(len(dados["pessoas"]), 14 + 21 + 20)
        self.assertNotIn(str(self.filme.pk), json.dumps(dados))
        capa = cv2.imread(str(self.pasta / "vitrine" / "capa.jpg"), 0).astype(float)
        self.assertGreater(capa[60:140, 35:65].std(), 60)      # o jogador continua nítido
        self.assertLess(capa[60:140, 230:300].std(), 25)       # em volta, as listras viram um borrão
        self.assertEqual(arquivos.de_quem_e_a_vitrine(), str(self.filme.pk))
        self.ana.is_staff = False
        self.ana.save()
        with self.assertRaises(CommandError):                  # vídeo de quem só usa o sistema nunca vai para a página aberta
            call_command("vitrine", str(self.filme.pk))
