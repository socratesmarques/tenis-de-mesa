from django.core.management.base import BaseCommand, CommandError

from jogo import vitrine
from jogo.models import Video


class Command(BaseCommand):
    help = ("Escolhe o vídeo que passa no fundo da página inicial. Atenção: quem abrir o site vê esse vídeo sem entrar. "
            "A plateia sai desfocada, mas os dois jogadores aparecem: use só com o ok deles.")

    def add_arguments(self, ap):
        ap.add_argument("video", nargs="?", help="o código do vídeo, que aparece no endereço da página dele")
        ap.add_argument("--tirar", action="store_true", help="tira o vídeo da página inicial")

    def handle(self, video, tirar, **_):
        try:
            if tirar:
                vitrine.tirar()
                return self.stdout.write("A página inicial voltou ao desenho, sem vídeo.")
            vitrine.fazer(self.achar(video), self.stdout.write)
        except PermissionError:
            raise CommandError("Alguém está com o vídeo atual aberto. Feche a página inicial e tente de novo.") from None
        self.stdout.write("Pronto: já está na página inicial.")

    def achar(self, video):
        achado = next((v for v in Video.objects.filter(situacao="pronto") if video and str(v.pk).startswith(video)), None)
        if not achado or not all(achado.tem(n) for n in ("pontos.json", "clip.mp4", "jogadores.json")):
            raise CommandError("Não achei esse vídeo pronto e com os pontos separados.")
        return achado
