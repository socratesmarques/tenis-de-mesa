import os
import subprocess
import sys
import webbrowser

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand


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
            servidor = waitress.create_server(application, host="0.0.0.0" if rede or settings.NO_SITE else "127.0.0.1",
                                              port=porta, threads=8, ident=None)
        except OSError:
            sys.exit(f"A porta {porta} já está em uso. O programa já está aberto? Senão, tente --porta {porta + 1}.")
        ajudante = subprocess.Popen([sys.executable, str(settings.AQUI / "manage.py"), "trabalhador"], env=dict(os.environ))
        print(f"Abra no navegador: http://127.0.0.1:{porta}/", flush=True)
        if rede:
            print(f"No celular (mesmo Wi-Fi): http://{ip}:{porta}/", flush=True)
        if settings.EMAIL_EM_ARQUIVO:
            print(f"Este computador não envia e-mail: as mensagens ficam em {settings.DADOS / 'emails'}", flush=True)
        print("Para encerrar: Ctrl+C", flush=True)
        if not sem_abrir:
            webbrowser.open(f"http://127.0.0.1:{porta}/")
        try:
            servidor.run()
        except KeyboardInterrupt:
            pass
        finally:
            from app import parar
            parar(ajudante) if os.name == "nt" else ajudante.terminate()
