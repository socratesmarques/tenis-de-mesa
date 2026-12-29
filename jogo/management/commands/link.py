import os
import re
import shutil
import subprocess
import sys
import threading

from django.conf import settings
from django.core.management.base import BaseCommand

ENDERECO = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")
ESPERA = 60


def servir(porta):
    """O site para quem vem pelo link. Não liga o programa que analisa os vídeos: quem faz isso é o iniciar.bat, com os mesmos dados."""
    import waitress
    from raiox.wsgi import application
    # quem fala com esta porta é o cloudflared, neste computador: ele diz se a visita veio por https e de que endereço
    return waitress.create_server(application, host="127.0.0.1", port=porta, threads=8, ident=None, trusted_proxy="127.0.0.1",
                                  trusted_proxy_count=1, trusted_proxy_headers={"x-forwarded-proto", "x-forwarded-for"})


def achar_endereco(linhas, achou):
    """Lê o que o cloudflared escreve até o fim: se ninguém lesse, ele travaria."""
    for linha in linhas:
        m = ENDERECO.search(linha)
        if m and not achou.is_set():
            achou.endereco = m.group()
            achou.set()


class Command(BaseCommand):
    help = "Cria um link temporário para outras pessoas abrirem o site pela internet. Vale enquanto esta janela estiver aberta."

    def add_arguments(self, ap):
        ap.add_argument("--porta", type=int, default=8001)

    def handle(self, porta, **_):
        if settings.NO_SITE:                                    # a segunda metade: já com o endereço do link
            return servir(porta).run()
        programa = shutil.which("cloudflared")
        if not programa:
            sys.exit("Falta o programa cloudflared, da Cloudflare: winget install Cloudflare.cloudflared")
        tunel = subprocess.Popen([programa, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{porta}"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        site = None
        try:
            achou = threading.Event()
            threading.Thread(target=achar_endereco, args=(tunel.stderr, achou), daemon=True).start()
            if not achou.wait(ESPERA):
                sys.exit("A Cloudflare não deu um endereço. Confira a internet e tente de novo.")
            site = subprocess.Popen([sys.executable, str(settings.AQUI / "manage.py"), "link", "--porta", str(porta)],
                                    env={**os.environ, "RALI_ENDERECO": achou.endereco})
            print(f"\nLink para mandar: {achou.endereco}/\n"
                  f"Para convidar alguém, entre por ele e abra {achou.endereco}/convites/\n"
                  "O link vale enquanto esta janela estiver aberta, e muda da próxima vez. Para encerrar: Ctrl+C", flush=True)
            while site.poll() is None:
                try:
                    tunel.wait(1)
                    sys.exit("A ligação com a Cloudflare caiu. Abra de novo para ter outro link.")
                except subprocess.TimeoutExpired:
                    pass
            sys.exit(f"O site do link fechou. A porta {porta} já está em uso?")
        except KeyboardInterrupt:
            pass
        finally:
            from app import parar
            for p in (site, tunel):
                if p and p.poll() is None:
                    parar(p) if os.name == "nt" else p.terminate()
