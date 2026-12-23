"""O montador dentro do site: cada pessoa guarda e vê só a sua raquete, e só entra o que o montador conhece."""
import json
from unittest import mock

from django.contrib.staticfiles import finders
from django.test import Client
from django.urls import reverse

from jogo import raquete
from jogo.models import Perfil, Vinculo

from .apoio import Caso

BOA = {"montagem": {"madeira": "butterfly-viscaria", "fh": {"borracha": "butterfly-dignics-09c", "esponja": 1}, "bh": {"borracha": "yasaka-rakza-7", "esponja": 0}}, "cor": "#1f63c4"}


class ComRaquete(Caso):
    def setUp(self):
        super().setUp()
        self.ana, self.beto = self.conta("ana@teste.com", "Ana"), self.conta("beto@teste.com", "Beto")
        self.entrar(self.ana)

    def guardar(self, dados, **cabecalhos):
        return self.client.post(reverse("guardar_raquete"), dados if isinstance(dados, str) else json.dumps(dados), content_type="application/json", **cabecalhos)

    def da(self, conta):
        return Perfil.objects.get(conta=conta).raquete

    def com(self, **trocas):
        return {**BOA, "montagem": {**BOA["montagem"], **trocas}}


class Guardar(ComRaquete):
    def test_guarda_e_devolve_na_pagina_e_no_perfil(self):
        self.assertEqual(self.guardar(BOA).json(), {"guardada": True})
        self.assertEqual(self.da(self.ana), BOA)
        self.assertEqual(self.client.get(reverse("raquete")).context["dados"]["guardada"], BOA)
        r = self.client.get(reverse("perfil"))
        for texto in ("Viscaria", "Dignics 09C, 2,1 mm", "Rakza 7, 1,8 mm", "Abrir no montador"):
            self.assertContains(r, texto)

    def test_recusa_o_que_nao_conhece_e_nao_estraga_a_que_ja_havia(self):
        self.guardar(BOA)
        lado = lambda b="yasaka-rakza-7", e=0: {"borracha": b, "esponja": e}
        for ruim in ("", "{", "[]", "null", "5", {}, {"montagem": None, "cor": "#1f63c4"}, {**BOA, "cor": "red"}, {**BOA, "cor": "#1f63c4;x"}, {**BOA, "cor": None}, self.com(madeira="xis"), self.com(madeira=None), self.com(madeira=["a"]),
                     self.com(fh=None), self.com(fh=lado("<script>")), self.com(fh=lado(e=99)), self.com(fh=lado(e=-1)), self.com(fh=lado(e=True)), self.com(fh=lado(e="0")), self.com(fh=lado(e=1.0)), self.com(bh={"borracha": "yasaka-rakza-7"})):
            with self.subTest(ruim):
                self.assertEqual(self.guardar(ruim).status_code, 400)
        self.assertEqual(self.da(self.ana), BOA)

    def test_nao_guarda_nada_alem_do_combinado(self):
        self.guardar({**BOA, "nota": "x" * 9999, "montagem": {**BOA["montagem"], "extra": 1, "fh": {**BOA["montagem"]["fh"], "mais": 2}}})
        self.assertEqual(self.da(self.ana), BOA)

    def test_salvar_o_perfil_nao_apaga_a_raquete(self):
        self.guardar(BOA)
        self.client.post(reverse("perfil"), {"nome": "Ana", "mao": "C", "estilo": "ataque"})
        self.assertEqual((Perfil.objects.get(conta=self.ana).mao, self.da(self.ana)), ("C", BOA))

    def test_peca_que_saiu_do_catalogo_nao_quebra_as_telas(self):
        self.guardar(BOA)
        madeiras, borrachas = raquete.catalogo()
        with mock.patch.object(raquete, "catalogo", lambda: ({}, borrachas)):
            self.assertContains(self.client.get(reverse("perfil")), "Montar a minha raquete")
            self.assertIsNone(self.client.get(reverse("raquete")).context["dados"]["guardada"])

    def test_so_aceita_post_com_o_codigo_de_seguranca(self):
        self.assertEqual(self.client.get(reverse("guardar_raquete")).status_code, 405)
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.ana)
        self.assertEqual(c.post(reverse("guardar_raquete"), json.dumps(BOA), content_type="application/json").status_code, 403)
        self.assertIsNone(self.da(self.ana))


class SoMinha(ComRaquete):
    def test_cada_pessoa_so_ve_e_so_muda_a_sua(self):
        self.guardar(BOA)
        self.entrar(self.beto)
        self.assertIsNone(self.client.get(reverse("raquete")).context["dados"]["guardada"])
        self.assertNotContains(self.client.get(reverse("perfil")), "Viscaria")
        self.guardar({**self.com(madeira="yasaka-sweden-extra"), "conta": self.ana.pk, "dono": self.ana.pk})
        self.assertEqual((self.da(self.ana), self.da(self.beto)["montagem"]["madeira"]), (BOA, "yasaka-sweden-extra"))

    def test_o_adversario_ligado_nao_ve_a_raquete(self):
        rival = self.partida(self.beto, "Ana").adversario
        Vinculo.objects.create(adversario=rival, email=self.ana.email, para=self.ana, situacao="aceito")
        self.guardar(BOA)
        self.entrar(self.beto)
        r = self.client.get(reverse("adversario", args=[rival.pk]))
        self.assertContains(r, "Ligado à conta de Ana")
        self.assertNotContains(r, "Viscaria")


class Pagina(ComRaquete):
    def test_abre_pelo_estilo_do_perfil(self):
        Perfil.objects.filter(conta=self.ana).update(estilo="defesa", nivel="avancado", empunhadura="caneta")
        self.assertEqual(self.client.get(reverse("raquete")).context["dados"], {"guardada": None, "estilo": "defesa", "nivel": "avancado", "caneta": True})

    def test_a_entrada_esta_no_menu_e_no_perfil(self):
        self.assertContains(self.client.get(reverse("partidas")), f'<a href="{reverse("raquete")}">Raquete</a>', count=2)      # na barra do computador e na gaveta do celular
        self.assertContains(self.client.get(reverse("perfil")), "Montar a minha raquete")

    def test_o_programa_vem_do_proprio_site_e_e_do_catalogo_de_agora(self):
        r = self.client.get(reverse("raquete"))
        madeiras, borrachas = raquete.catalogo()
        self.assertGreaterEqual(len(madeiras), 20)
        for nome in ("raquete.js", "raquete-busca.js"):
            self.assertContains(r, f"/static/jogo/{nome}")
            with open(finders.find(f"jogo/{nome}"), encoding="utf-8") as f:
                programa = f.read()
            faltam = [i for i in (*madeiras, *borrachas) if i not in programa]
            self.assertEqual(faltam, [], f"{nome} é de outro catálogo: rode npm run pronto na pasta montador")
        self.assertNotIn("unsafe-eval'", r["Content-Security-Policy"].replace("wasm-unsafe-eval'", ""))
