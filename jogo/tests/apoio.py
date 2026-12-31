"""O que todos os testes usam: pastas temporárias, duas pessoas e uma partida com vídeo de cada uma."""
import json
import shutil
import tempfile
from pathlib import Path

from django.core.cache import cache
from django.test import TestCase, override_settings

from jogo.models import Adversario, Conta, Partida, Perfil, SetJogado, Video

SENHA = "saque-curto-42"


class Caso(TestCase):
    def setUp(self):
        cache.clear()                                    # zera o limite de tentativas de entrar
        self.pasta = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.pasta, ignore_errors=True)
        troca = override_settings(VIDEOS=self.pasta / "videos", FOTOS=self.pasta / "fotos", COPIAS=self.pasta / "copias", VITRINE=self.pasta / "vitrine",
                                  FOLGA_DISCO=0)
        troca.enable()
        self.addCleanup(troca.disable)

    def conta(self, email, nome, **outros):
        c = Conta.objects.create_user(email, SENHA, **outros)
        Perfil.objects.create(conta=c, nome=nome, mao="D")
        return c

    def partida(self, dono, contra="Pedro", sets=((11, 7), (9, 11), (11, 5), (11, 8)), **outros):
        a, _ = Adversario.objects.get_or_create(dono=dono, nome=contra)
        p = Partida.objects.create(dono=dono, adversario=a, **outros)
        SetJogado.objects.bulk_create(SetJogado(partida=p, numero=n, meus=x, dele=y) for n, (x, y) in enumerate(sets, 1))
        return p

    def video(self, partida, situacao="mesa", **outros):
        outros.setdefault("formato", "vertical")
        v = Video.objects.create(partida=partida, nome="jogo.mp4", extensao=".mp4", tamanho=1000, recebido=1000, situacao=situacao, **outros)
        v.pasta.mkdir(parents=True)
        v.original.write_bytes(bytes(1000))
        (v.pasta / "olhar.json").write_text(json.dumps({
            "largura": 1280, "altura": 720, "fps": 30, "duracao": 10, "confianca": 0.9, "jogadores": [[100, 200, 180, 480], [1000, 200, 1080, 480]],
            "cantos": [[300, 520], [340, 440], [940, 440], [980, 520]]}))
        for nome in ("olhar_mesa.jpg", "olhar_jogo.jpg", "vertical.mp4", "estatisticas.csv"):
            (v.pasta / nome).write_bytes(b"0123456789")
        return v

    def entrar(self, conta):
        self.client.force_login(conta)
