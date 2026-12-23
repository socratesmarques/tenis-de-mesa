import signal
import threading

from django.core.management.base import BaseCommand

from jogo.trabalho import ficar_sozinho, trabalhar


class Command(BaseCommand):
    help = "Processa os vídeos da fila. Deixe um só aberto."

    def handle(self, **_):
        fim = threading.Event()
        for sinal in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sinal, lambda *_: fim.set())
        trava = ficar_sozinho()
        if trava is None:
            self.stdout.write("Já existe um trabalhador aberto. Este não vai fazer nada.")
            return
        trabalhar(fim)
        trava.close()
