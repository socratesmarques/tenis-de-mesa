"""O link temporário: o endereço sai do que o cloudflared escreve, e o site do link só aceita https e o próprio endereço."""
import http.client
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time

from django.conf import settings
from django.test import SimpleTestCase

from jogo.management.commands.link import achar_endereco

SITE = "mesa-de-teste.trycloudflare.com"


class Endereco(SimpleTestCase):
    def test_pega_o_endereco_e_nao_o_do_servico(self):
        achou = threading.Event()
        achar_endereco(["INF Requesting new quick Tunnel on trycloudflare.com...", "erro em https://api.trycloudflare.com/tunnel",
                        f"INF |  https://{SITE}   |", "INF |  https://outro.trycloudflare.com  |"], achou)
        self.assertEqual(achou.endereco, f"https://{SITE}")

    def test_sem_endereco(self):
        achou = threading.Event()
        achar_endereco(["ERR failed to request quick Tunnel"], achou)
        self.assertFalse(achou.is_set())


class SiteDoLink(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            cls.porta = s.getsockname()[1]
        cls.pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(cls.pasta.cleanup)
        ambiente = {**os.environ, "RALI_DADOS": cls.pasta.name, "RALI_ENDERECO": f"https://{SITE}"}
        manage = str(settings.AQUI / "manage.py")
        subprocess.run([sys.executable, manage, "migrate", "-v0"], env=ambiente, check=True)
        cls.site = subprocess.Popen([sys.executable, manage, "link", "--porta", str(cls.porta)], env=ambiente,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.addClassCleanup(cls.fechar)
        for _ in range(150):
            try:
                socket.create_connection(("127.0.0.1", cls.porta), 1).close()
                return
            except OSError:
                time.sleep(.2)
        raise AssertionError("o site do link não abriu")

    @classmethod
    def fechar(cls):
        from app import parar
        parar(cls.site) if os.name == "nt" else cls.site.kill()
        cls.site.wait(10)

    def pedir(self, caminho, host=SITE, jeito="https"):
        c = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=20)
        c.request("GET", caminho, headers={"Host": host, "X-Forwarded-Proto": jeito, "X-Forwarded-For": "203.0.113.7"})
        r = c.getresponse()
        r.read()
        c.close()
        return r

    def test_abre_por_https_sem_ficar_dando_voltas(self):
        self.assertEqual(self.pedir("/").status, 200)

    def test_http_vira_https(self):
        r = self.pedir("/", jeito="http")
        self.assertEqual((r.status, r.headers["Location"]), (301, f"https://{SITE}/"))

    def test_outro_endereco_nao_entra(self):
        self.assertEqual(self.pedir("/", host="outro.example").status, 400)

    def test_o_que_e_de_cada_um_pede_para_entrar(self):
        for caminho in ("/partidas/", "/mapa/", "/convites/", "/perfil/dados/"):
            r = self.pedir(caminho)
            self.assertEqual(r.status, 302, caminho)
            self.assertIn("/login/", r.headers["Location"])

    def test_o_cookie_so_anda_por_https(self):
        entrar = self.pedir("/partidas/").headers["Location"]
        self.assertIn("Secure", self.pedir(entrar).headers["Set-Cookie"])
