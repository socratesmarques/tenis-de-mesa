from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from jogo.copia import fazer


class Command(BaseCommand):
    help = "Faz agora uma cópia de segurança do banco (contas, partidas e números; os vídeos não entram)."

    def add_arguments(self, ap):
        ap.add_argument("destino", nargs="?", help="arquivo da cópia (padrão: dados/copias/)")

    def handle(self, destino=None, **_):
        final = Path(destino) if destino else settings.COPIAS / f"mao-{timezone.localtime():%Y-%m-%d-%H%M%S}.sqlite3"
        self.stdout.write(f"Cópia feita: {fazer(final)}")
