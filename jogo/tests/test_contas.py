"""Criar conta só com convite, entrar, recuperar acesso e apagar tudo."""
import io
import re
from datetime import timedelta

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from jogo.models import Adversario, Conta, Convite, Partida, Treino, Video, Vinculo

from .apoio import SENHA, Caso

NOVA = {"nome": "Rita", "email": "rita@teste.com", "password1": SENHA, "mao": "C", "maior": "on", "aceite": "on"}


class Entrada(Caso):
    def test_primeira_conta_e_a_dona_e_a_segunda_precisa_de_convite(self):
        r = self.client.post(reverse("account_signup"), NOVA)
        self.assertRedirects(r, reverse("partidas"))
        dona = Conta.objects.get()
        self.assertTrue(dona.is_staff)
        self.assertFalse(dona.is_superuser)
        self.assertEqual((dona.perfil.nome, dona.perfil.mao), ("Rita", "C"))
        self.assertEqual(set(dona.consentimentos.values_list("texto", flat=True)), {"privacidade", "maior de 18"})
        self.client.logout()
        self.assertContains(self.client.get(reverse("account_signup")), "Só com convite")
        self.client.post(reverse("account_signup"), {**NOVA, "email": "outro@teste.com"})
        self.assertEqual(Conta.objects.count(), 1)

    def convite(self, **outros):
        dona = Conta.objects.filter(is_staff=True).first() or self.conta("dona@teste.com", "Dona", is_staff=True)
        return Convite.objects.create(para="Rita", criado_por=dona, **outros)

    def test_convite_cria_uma_conta_so(self):
        c = self.convite()
        self.assertRedirects(self.client.get(reverse("usar_convite", args=[c.codigo])), reverse("account_signup"))
        self.client.post(reverse("account_signup"), NOVA)
        rita = Conta.objects.get(email="rita@teste.com")
        self.assertFalse(rita.is_staff)
        c.refresh_from_db()
        self.assertEqual(c.usado_por, rita)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("usar_convite", args=[c.codigo])).status_code, 404)
        self.assertContains(self.client.get(reverse("account_signup")), "Só com convite")

    def test_convite_usado_no_mesmo_instante_nao_deixa_conta_pela_metade(self):
        c = self.convite()
        self.client.get(reverse("usar_convite", args=[c.codigo]))
        from unittest import mock
        with mock.patch("jogo.formularios.convite_da_visita", return_value=c):
            Convite.objects.filter(pk=c.pk).update(usado=timezone.now())
            r = self.client.post(reverse("account_signup"), NOVA)
        self.assertFalse(Conta.objects.filter(email="rita@teste.com").exists())
        self.assertNotEqual(r.status_code, 500)

    def test_convite_vencido_ou_inventado(self):
        c = self.convite(expira=timezone.now() - timedelta(minutes=1))
        for codigo in (c.codigo, "inventado"):
            self.assertEqual(self.client.get(reverse("usar_convite", args=[codigo])).status_code, 404)

    def test_idade_consentimento_e_mao_sao_obrigatorios(self):
        for falta in ("maior", "aceite", "nome", "mao"):
            self.client.post(reverse("account_signup"), {k: v for k, v in NOVA.items() if k != falta})
            self.assertFalse(Conta.objects.exists(), falta)

    def test_senha_fraca_e_senha_errada(self):
        self.client.post(reverse("account_signup"), {**NOVA, "password1": "12345678"})
        self.assertFalse(Conta.objects.exists())
        self.conta("ana@teste.com", "Ana")
        r = self.client.post(reverse("account_login"), {"login": "ana@teste.com", "password": "errada-errada"})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_muitas_tentativas_de_entrar_sao_barradas(self):
        self.conta("ana@teste.com", "Ana")
        for _ in range(12):
            self.client.post(reverse("account_login"), {"login": "ana@teste.com", "password": "errada-errada"})
        self.client.post(reverse("account_login"), {"login": "ana@teste.com", "password": SENHA})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_entrar_com_maiusculas_no_email_e_sair(self):
        self.conta("ana@teste.com", "Ana")
        r = self.client.post(reverse("account_login"), {"login": "Ana@Teste.com", "password": SENHA})
        self.assertRedirects(r, reverse("partidas"))
        self.client.post(reverse("account_logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_recuperar_acesso(self):
        self.conta("ana@teste.com", "Ana")
        self.client.post(reverse("account_reset_password"), {"email": "ana@teste.com"})
        link = re.search(r"https?://testserver(\S+)", mail.outbox[0].body)[1]
        r = self.client.get(link, follow=True)
        self.assertContains(r, "Senha nova")
        self.client.post(r.request["PATH_INFO"], {"password1": "outra-senha-boa-7", "password2": "outra-senha-boa-7"})
        self.assertTrue(Conta.objects.get().check_password("outra-senha-boa-7"))
        self.assertContains(self.client.get(link, follow=True), "Este link não vale mais")

    def test_trocar_o_email_so_vale_depois_de_abrir_o_link(self):
        self.client.post(reverse("account_signup"), {**NOVA, "email": "ana@teste.com"})
        self.client.post(reverse("account_reauthenticate"), {"password": SENHA})
        r = self.client.post(reverse("account_email"), {"email": "nova@teste.com", "action_add": ""}, follow=True)
        self.assertContains(r, "Falta confirmar")
        self.assertEqual(Conta.objects.get().email, "ana@teste.com")
        carta = mail.outbox[-1]
        self.assertEqual(carta.to, ["nova@teste.com"])
        link = re.search(r"https?://testserver(\S+)", carta.body)[1]
        self.assertContains(self.client.get(link), "nova@teste.com")
        self.client.post(link)
        self.assertEqual(Conta.objects.get().email, "nova@teste.com")

    def test_desistir_da_troca_de_email_mantem_o_de_antes(self):
        self.client.post(reverse("account_signup"), {**NOVA, "email": "ana@teste.com"})
        self.client.post(reverse("account_reauthenticate"), {"password": SENHA})
        for acao, email in (("action_add", "nova@teste.com"), ("action_remove", "nova@teste.com")):
            self.client.post(reverse("account_email"), {"email": email, acao: ""})
            self.assertEqual(Conta.objects.get().email, "ana@teste.com")

    def test_as_mensagens_sao_nossas(self):
        self.conta("ana@teste.com", "Ana")
        for email in ("ana@teste.com", "ninguem@teste.com"):
            self.client.post(reverse("account_reset_password"), {"email": email})
        for carta in mail.outbox:
            self.assertIn("AI Table Tennis", carta.subject)
            self.assertNotIn("testserver!", carta.body)
        r = self.client.post(reverse("account_login"), {"login": "ana@teste.com", "password": "errada-mesmo"})
        self.assertContains(r, "E-mail ou senha não conferem.")

    def test_todas_as_telas_de_conta_abrem(self):
        for nome in ("account_login", "account_reset_password", "account_reset_password_done", "account_reset_password_from_key_done"):
            self.assertEqual(self.client.get(reverse(nome)).status_code, 200, nome)
        self.entrar(self.conta("ana@teste.com", "Ana"))
        for nome in ("account_logout", "account_change_password", "account_email", "account_reauthenticate"):
            self.assertEqual(self.client.get(reverse(nome), follow=True).status_code, 200, nome)


class Perfil(Caso):
    def test_foto_e_refeita_sem_os_dados_escondidos(self):
        ana = self.conta("ana@teste.com", "Ana")
        self.entrar(ana)
        img, saida = Image.new("RGB", (900, 600), "red"), io.BytesIO()
        exif = img.getexif()
        exif[0x010E] = "minha casa"
        img.save(saida, "JPEG", exif=exif)
        self.client.post(reverse("perfil"), {"nome": "Ana", "mao": "D", "arquivo_foto": SimpleUploadedFile("eu.jpg", saida.getvalue())})
        ana.perfil.refresh_from_db()
        guardada = Image.open(self.pasta / "fotos" / ana.perfil.foto)
        self.assertEqual(guardada.size, (512, 512))
        self.assertFalse(dict(guardada.getexif()))
        self.assertEqual(self.client.get(reverse("foto", args=[ana.pk])).status_code, 200)

    def test_arquivo_que_nao_e_foto(self):
        self.entrar(self.conta("ana@teste.com", "Ana"))
        r = self.client.post(reverse("perfil"), {"nome": "Ana", "mao": "D", "arquivo_foto": SimpleUploadedFile("eu.jpg", b"<script>")})
        self.assertEqual(r.status_code, 200)
        self.assertFalse((self.pasta / "fotos").exists())


class Apagar(Caso):
    def test_apaga_tudo_o_que_e_da_pessoa_e_nada_dos_outros(self):
        ana, beto = self.conta("ana@teste.com", "Ana"), self.conta("beto@teste.com", "Beto")
        filme, outro = self.video(self.partida(ana)), self.video(self.partida(beto, "Ana"))
        (self.pasta / "fotos").mkdir()
        (self.pasta / "fotos" / "a.jpg").write_bytes(b"foto")
        ana.perfil.foto = "a.jpg"
        ana.perfil.save()
        Vinculo.objects.create(adversario=outro.partida.adversario, email=ana.email, para=ana, situacao="aceito")
        Treino.objects.create(dono=ana, foco="saque")
        Treino.objects.create(dono=beto, foco="saque")
        self.client.post(reverse("account_login"), {"login": "ana@teste.com", "password": SENHA})
        # mesmo tendo acabado de entrar, a senha é pedida de novo antes de mostrar o botão
        r = self.client.get(reverse("apagar_conta"))
        r = self.client.post(r["Location"], {"password": SENHA, "next": reverse("apagar_conta")}, follow=True)
        self.assertContains(r, "1 partida, 1 vídeo")
        with self.captureOnCommitCallbacks(execute=True):
            self.assertContains(self.client.post(reverse("apagar_conta")), "Conta apagada")
        self.assertFalse(Conta.objects.filter(email="ana@teste.com").exists())
        self.assertFalse(Partida.objects.filter(dono=ana.pk).exists() or Adversario.objects.filter(dono=ana.pk).exists())
        self.assertEqual([t.dono for t in Treino.objects.all()], [beto])
        self.assertFalse(filme.pasta.exists() or (self.pasta / "fotos" / "a.jpg").exists())
        self.assertEqual(self.client.get(reverse("partidas")).status_code, 302)
        # o Beto continua com a partida dele, só sem o vínculo
        self.assertTrue(outro.pasta.exists() and Video.objects.filter(pk=outro.pk).exists())
        self.assertFalse(Vinculo.objects.exists())

    def test_pede_a_senha_de_novo(self):
        self.entrar(self.conta("ana@teste.com", "Ana"))                # entrou há muito tempo: sem prova recente de senha
        r = self.client.post(reverse("apagar_conta"))
        self.assertIn(reverse("account_reauthenticate"), r["Location"])
        self.assertTrue(Conta.objects.exists())
