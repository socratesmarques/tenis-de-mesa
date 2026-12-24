"""Em que hora do jogo eu ganho: pelo tamanho do ponto e pela altura do set, e só o que não cabe no acaso vira frase."""
from django.contrib.staticfiles import finders
from django.urls import reverse

from jogo import momentos
from jogo.models import Ponto, Video

from .test_mapa import ComMapa


class Momentos(ComMapa):
    def trocar(self, n, golpes, ganhou=True, **outros):
        """n pontos com `golpes` batidas depois do saque."""
        return self.criar(n, ganhou, golpes=[[k, k % 2] for k in range(golpes + 1)], ganhei=ganhou, **outros)

    def ver(self, **filtros):
        return momentos.quando(self.ana, **filtros)

    def contas(self, linhas):
        return {l["codigo"]: (l["ganhos"], l["n"]) for l in linhas}

    def test_separa_pelo_numero_de_golpes_depois_do_saque(self):
        for golpes in (0, 1, 2, 4, 5, 12):
            self.trocar(1, golpes, ganhou=golpes != 4)
        r = self.ver()
        self.assertEqual(self.contas(r["tamanhos"]), {"no_saque": (2, 2), "curto": (1, 2), "longo": (2, 2)})
        self.assertEqual([(c["ganhos"], c["perdidos"]) for c in r["colunas"]], [(1, 0), (1, 0), (1, 0), (0, 0), (0, 1), (1, 0), (0, 0), (0, 0), (0, 0), (1, 0)])
        self.assertEqual((r["colunas"][-1]["nome"], r["colunas"][0]["cima"], r["colunas"][4]["baixo"]), ("9 ou mais", 100.0, 100.0))

    def test_sem_ver_o_saque_o_tamanho_nao_se_sabe(self):
        self.trocar(3, 4, saca=None)
        r = self.ver()
        self.assertEqual((r["sem_saque"], r["tem_colunas"], self.contas(r["tamanhos"])["curto"]), (3, False, (0, 0)))
        self.assertEqual(self.contas(r["alturas"])["comeco"], (3, 3))               # o placar não depende do saque

    def test_a_altura_do_set_vem_do_placar_antes_do_ponto(self):
        self.trocar(11, 3)                                                        # de 0 a 0 até 10 a 0
        self.assertEqual(self.contas(self.ver()["alturas"]), {"comeco": (5, 5), "meio": (4, 4), "fim": (2, 2)})
        Video.objects.update(comeca_meus=8, comeca_dele=2)                       # o vídeo já começou com o set andando
        self.assertEqual(self.contas(self.ver()["alturas"]), {"comeco": (0, 0), "meio": (1, 1), "fim": (10, 10)})

    def test_filtrar_por_set_ou_por_saque_nao_muda_o_placar(self):
        Video.objects.update(comeca_meus=4)
        self.trocar(6, 3)
        for p in self.trocar(6, 3):
            Ponto.objects.filter(pk=p.pk).update(ini=50 + p.ini, do_set=2)
        self.assertEqual(self.contas(self.ver(do_set=2)["alturas"]), {"comeco": (5, 5), "meio": (1, 1), "fim": (0, 0)})      # o set 2 começa do zero
        self.assertEqual(self.contas(self.ver(do_set=1)["alturas"]), {"comeco": (1, 1), "meio": (4, 4), "fim": (1, 1)})
        Ponto.objects.filter(do_set=1, ini__lt=5).update(saca=0)
        self.assertEqual(self.contas(self.ver(do_set=1, fase="recepcao")["alturas"]), {"comeco": (0, 0), "meio": (0, 0), "fim": (1, 1)})

    def test_so_fala_do_que_nao_cabe_no_acaso(self):
        self.trocar(5, 3), self.trocar(4, 8, ganhou=False)
        self.assertIn("mais 3 pontos,", self.ver()["texto"])
        self.trocar(5, 8)
        self.assertEqual(self.ver()["titulo"], "Nenhum momento se destaca ainda")
        for filme in (self.video(self.partida(self.ana), "pronto") for _ in range(4)):
            self.trocar(5, 3, filme=filme), self.trocar(5, 8, ganhou=False, filme=filme)
        r = self.ver()
        self.assertEqual(r["titulo"], "Você ganha mais nos pontos curtos")
        self.assertIn("ganhou 25 de 25 ali e 5 de 29 nos outros", r["texto"])
        self.assertEqual([l["codigo"] for l in r["tamanhos"] + r["alturas"] if l["destaque"]], ["curto"])

    def test_ponto_sem_dono_nao_entra_na_conta(self):
        self.criar(4, certeza=0.1)
        r = self.ver()
        self.assertEqual((r["todos"], r["sabidos"], r["titulo"]), (4, 0, "Falta saber quem ganhou os pontos"))

    def test_a_tela(self):
        self.entrar(self.ana)
        self.assertContains(self.client.get(reverse("momentos")), "Em que hora você ganha mais?")
        self.trocar(3, 4)
        r = self.client.get(reverse("momentos"))
        self.assertContains(r, 'aria-label="4 golpes: ganhei 3 e perdi 0. Ver os vídeos"')
        self.assertContains(r, 'style="height:100.0%"')                             # com vírgula o navegador não entenderia
        self.assertContains(r, "3 de 3, 100%", count=2)
        self.assertContains(self.client.get(reverse("momentos"), {"set": 4}), "Nenhum ponto com esses filtros")
        for nome in ("rever.js", "filtros.js", "momentos.js"):
            self.assertIsNotNone(finders.find(f"jogo/{nome}"))
            self.assertContains(r, nome)
