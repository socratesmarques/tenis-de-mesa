import os
import signal
import subprocess
import sys
import threading
import webbrowser

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand


class Ajudante:
    """Mantém aberto o programa que analisa os vídeos. Se ele cair (falta de memória, por exemplo), abre outro: sem isso o site
    continuaria no ar e os vídeos ficariam na fila para sempre."""
    ESPERA = 5

    def __init__(self, comando):
        self.comando, self.fim, self.processo = comando, threading.Event(), None
        self.abrir()
        threading.Thread(target=self.vigiar, daemon=True).start()

    def abrir(self):
        self.processo = subprocess.Popen(self.comando, env=dict(os.environ))

    def vigiar(self):
        while True:
            self.processo.wait()
            if self.fim.wait(self.ESPERA):
                return
            print("O programa que analisa os vídeos fechou sozinho. Abrindo de novo.", flush=True)
            self.abrir()

    def fechar(self):
        from app import parar
        self.fim.set()
        if os.name == "nt":
            return parar(self.processo)
        self.processo.terminate()                      # ele para a análise em curso, que continua de onde parou na próxima vez
        try:
            self.processo.wait(10)
        except subprocess.TimeoutExpired:
            self.processo.kill()


class Command(BaseCommand):
    help = "Abre o sistema: prepara o banco, liga a análise dos vídeos e o site."

    def add_arguments(self, ap):
        ap.add_argument("--porta", type=int, default=8000)
        ap.add_argument("--rede", action="store_true", help="libera para o celular no mesmo Wi-Fi")
        ap.add_argument("--sem-abrir", action="store_true", help="não abre o navegador")

    def handle(self, porta, rede, sem_abrir, **_):
        import waitress
        from app import meu_ip
        from raiox.wsgi import application
        ip = meu_ip() if rede else ""
        if rede and ip not in settings.ALLOWED_HOSTS:
            settings.ALLOWED_HOSTS.append(ip)
        call_command("migrate", verbosity=0)
        try:
            servidor = waitress.create_server(application, host="0.0.0.0" if rede else "127.0.0.1",
                                              port=porta, threads=8, ident=None)
        except OSError:
            sys.exit(f"A porta {porta} já está em uso. O programa já está aberto? Senão, tente --porta {porta + 1}.")
        for nome in ("SIGINT", "SIGTERM", "SIGHUP"):       # Ctrl+C, o sistema mandou fechar, fecharam a janela: em todos, o ajudante fecha junto
            if hasattr(signal, nome):
                signal.signal(getattr(signal, nome), lambda *_: sys.exit())
        ajudante = Ajudante([sys.executable, str(settings.AQUI / "manage.py"), "trabalhador"])
        try:
            print(f"Abra no navegador: http://127.0.0.1:{porta}/", flush=True)
            if rede:
                print(f"No celular (mesmo Wi-Fi): http://{ip}:{porta}/", flush=True)
            if settings.EMAIL_EM_ARQUIVO:
                print(f"Este computador não envia e-mail: as mensagens ficam em {settings.DADOS / 'emails'}", flush=True)
            print("Para encerrar: Ctrl+C", flush=True)
            if not sem_abrir:
                webbrowser.open(f"http://127.0.0.1:{porta}/")
            servidor.run()
        except (KeyboardInterrupt, SystemExit):
            pass
        finally:
            ajudante.fechar()
