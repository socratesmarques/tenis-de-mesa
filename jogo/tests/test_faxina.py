"""A faxina só apaga o que a pessoa mandou apagar."""
import shutil
from unittest import mock

from django.conf import settings

from jogo import arquivos
from jogo.models import Video

from .apoio import Caso


class Faxina(Caso):
    def setUp(self):
        super().setUp()
        self.filme = self.video(self.partida(self.conta("ana@teste.com", "Ana")))
        self.pasta_dele = self.filme.pasta

    def apagar(self):
        with self.captureOnCommitCallbacks(execute=True):
            Video.objects.get(pk=self.filme.pk).delete()

    def test_pasta_que_so_nao_esta_no_banco_fica(self):
        """O banco voltou de uma cópia antiga: o vídeo não está nele, mas ninguém mandou apagar."""
        Video.objects.filter(pk=self.filme.pk)._raw_delete("default")
        arquivos.varrer()
        self.assertTrue(self.filme.original.exists())

    def test_apagado_some_na_hora_sem_deixar_recado(self):
        self.apagar()
        self.assertFalse(self.pasta_dele.exists())
        self.assertEqual(list((settings.VIDEOS / arquivos.A_APAGAR).iterdir()), [])

    def test_em_uso_na_hora_some_na_faxina_seguinte(self):
        with mock.patch.object(arquivos.shutil, "rmtree"):       # o Windows não deixou
            self.apagar()
            arquivos.varrer()
        self.assertTrue(self.pasta_dele.exists())
        arquivos.varrer()
        self.assertFalse(self.pasta_dele.exists())
        self.assertEqual(list((settings.VIDEOS / arquivos.A_APAGAR).iterdir()), [])

    def test_recado_de_video_que_existe_ou_com_nome_estranho_nao_apaga_nada(self):
        fila = settings.VIDEOS / arquivos.A_APAGAR
        fila.mkdir()
        for nome in (str(self.filme.pk), "notas"):
            (fila / nome).touch()
        (settings.VIDEOS / "notas").mkdir()
        arquivos.varrer()
        self.assertTrue(self.filme.original.exists() and (settings.VIDEOS / "notas").exists())


class PastaSumida(Caso):
    """O vídeo está no banco e a pasta não está no disco: a página não pode oferecer o que não existe."""
    def test_a_pagina_diz_a_verdade_e_nada_vai_para_a_fila(self):
        ana = self.conta("ana@teste.com", "Ana")
        self.entrar(ana)
        for situacao in ("pronto", "cancelado", "erro"):
            with self.subTest(situacao):
                filme = self.video(self.partida(ana), situacao, meu_lado=1, cantos=[[0, 0], [1, 0], [1, 1], [0, 1]])
                tela, acao = f"/videos/{filme.pk}/", f"/videos/{filme.pk}/acao/"
                self.assertNotContains(self.client.get(tela), "não estão mais neste computador")
                shutil.rmtree(filme.pasta)
                r = self.client.get(tela)
                self.assertContains(r, "não estão mais neste computador")
                for oferta in ("Baixar o vídeo", "Gerar neste formato", "Continuar de onde parou", "Tentar de novo", "Analisar de novo"):
                    self.assertNotContains(r, oferta)
                self.assertContains(r, "Apagar o vídeo")
                for qual in ("formato", "continuar", "refazer"):
                    self.assertEqual(self.client.post(acao, {"qual": qual, "formato": "vertical"}).status_code, 409)
                self.assertEqual(Video.objects.get(pk=filme.pk).situacao, situacao)
