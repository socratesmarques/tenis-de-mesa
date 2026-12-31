"""A faxina só apaga o que a pessoa mandou apagar."""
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
