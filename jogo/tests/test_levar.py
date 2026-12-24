"""Baixar os meus dados: vem tudo o que é meu, nada do que é dos outros, e as planilhas abrem sem susto."""
import csv
import io
import json
import zipfile

from django.conf import settings
from django.urls import reverse

from jogo.models import Adversario, Convite, Ponto, Treino, Vinculo

from .test_mapa import ComMapa


class Levar(ComMapa):
    def baixar(self, conta):
        self.entrar(conta)
        r = self.client.get(reverse("baixar_dados"))
        self.assertEqual((r["Content-Type"], r["Cache-Control"]), ("application/zip", "private, no-store"))
        self.assertIn("attachment", r["Content-Disposition"])
        return zipfile.ZipFile(io.BytesIO(r.content))

    def planilha(self, z, nome):
        return list(csv.DictReader(io.StringIO(z.read(nome).decode("utf-8-sig")), delimiter=";"))

    def test_vem_tudo_o_que_e_meu(self):
        self.criar(2)
        Ponto.objects.filter(pk=self.criar(1, ganhou=True)[0].pk).update(ganhei=True, como="winner", vale=False)
        Treino.objects.create(dono=self.ana, foco="saque", feitos=["2026-12-20"])
        self.ana.perfil.foto = "a.jpg"
        self.ana.perfil.save()
        settings.FOTOS.mkdir()
        (settings.FOTOS / "a.jpg").write_bytes(b"foto")
        z = self.baixar(self.ana)
        self.assertEqual(sorted(z.namelist()), ["LEIA-ME.txt", "dados.json", "foto.jpg", "partidas.csv", "pontos.csv"])
        d = json.loads(z.read("dados.json"))
        self.assertEqual((d["conta"]["email"], d["perfil"]["nome"], d["treinos"][0]["feitos"]), (self.ana.email, "Ana", ["2026-12-20"]))
        jogo = next(p for p in d["partidas"] if p["videos"])
        self.assertEqual((jogo["adversario"], jogo["resultado"], len(jogo["sets"])), (self.jogo.adversario.nome, self.jogo.resultado, self.jogo.sets.count()))
        pontos = jogo["videos"][0]["pontos"]
        self.assertEqual((len(pontos), sorted(p["vale"] for p in pontos)), (3, [False, True, True]))         # até o que a pessoa disse que não foi ponto
        linhas = self.planilha(z, "pontos.csv")
        self.assertEqual([(l["eu ganhei"], l["como terminou"], l["onde caiu"], l["lado em que caiu"], l["pontos dele antes"]) for l in linhas],
                         [("não", "Fora", "longa", "esquerda", "0"), ("não", "Fora", "longa", "esquerda", "1")])

    def test_nada_dos_outros_vai_junto(self):
        beto = self.conta("beto@teste.com", "Beto Segredo", )
        self.partida(beto, "Rival do Beto")
        Vinculo.objects.create(adversario=self.jogo.adversario, email=beto.email, para=beto, situacao="aceito")
        Convite.objects.create(para="Caio", criado_por=self.ana, codigo="codigo-que-abre-conta")
        z = self.baixar(self.ana)
        tudo = b"".join(z.read(n) for n in z.namelist()).decode("utf-8")
        for nao_pode in ("Beto Segredo", "Rival do Beto", "codigo-que-abre-conta", self.ana.password):
            self.assertNotIn(nao_pode, tudo)
        self.assertIn("Caio", tudo)
        self.assertNotIn(self.ana.email, self.baixar(beto).read("dados.json").decode())

    def test_conta_nova_tambem_baixa(self):
        z = self.baixar(self.conta("nova@teste.com", "Nova"))
        self.assertEqual((json.loads(z.read("dados.json"))["partidas"], self.planilha(z, "partidas.csv")), ([], []))

    def test_nome_que_parece_formula_vai_como_texto(self):
        Adversario.objects.filter(pk=self.jogo.adversario_id).update(nome="=1+1")
        self.assertIn("'=1+1", [l["adversário"] for l in self.planilha(self.baixar(self.ana), "partidas.csv")])
