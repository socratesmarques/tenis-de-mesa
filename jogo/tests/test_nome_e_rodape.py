"""O nome do site e o rodapé, em todas as telas: quem entrou, quem não entrou e página que não existe."""
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.urls import reverse

from .apoio import Caso


class NomeERodape(Caso):
    def ver(self, url, codigo=200):
        r = self.client.get(url)
        self.assertContains(r, "Laboratório de Sistemas e Dados</p>", count=1, status_code=codigo)
        for texto in ("AI Table Tennis", 'href="https://lsd.maranguape.ifce.edu.br/"', "Desenvolvido por", ">Sócrates Marques</a>", reverse("privacidade")):
            self.assertContains(r, texto, status_code=codigo)

    def test_em_todas_as_telas(self):
        for url in ("/", reverse("privacidade"), reverse("account_login")):
            self.ver(url)
        self.ver("/nao-existe/", 404)
        self.entrar(self.conta("ana@teste.com", "Ana"))
        for nome in ("partidas", "mapa", "saque", "treino", "evolucao", "adversarios", "perfil", "raquete"):
            with self.subTest(nome):
                self.ver(reverse(nome))
        self.assertIsNotNone(finders.find("jogo/lsd.svg"))

    def test_o_nome_antigo_nao_sobrou(self):
        pasta = Path(settings.AQUI)
        for f in (*pasta.glob("jogo/templates/**/*.*"), *pasta.glob("*.py"), pasta / "pagina.html"):
            if f.suffix in (".html", ".txt", ".py"):
                self.assertNotIn("Raio-X do Rali", f.read_text(encoding="utf-8"), f.name)
