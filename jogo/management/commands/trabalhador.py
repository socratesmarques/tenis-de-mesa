import signal

from django.core.management.base import BaseCommand

from jogo.trabalho import FECHANDO, ficar_sozinho, trabalhar


class Command(BaseCommand):
    help = "Processa os vídeos da fila. Deixe um só aberto."

    def handle(self, **_):
        for nome in ("SIGINT", "SIGTERM", "SIGHUP"):
            if hasattr(signal, nome):
                signal.signal(getattr(signal, nome), lambda *_: FECHANDO.set())
        trava = ficar_sozinho()
        if trava is None:
            self.stdout.write("Já existe um trabalhador aberto. Este espera e assume se o outro fechar.")
        while trava is None and not FECHANDO.wait(5):
            trava = ficar_sozinho()
        if trava:
            trabalhar(FECHANDO)
            trava.close()
