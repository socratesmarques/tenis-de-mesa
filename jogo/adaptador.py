"""Regras de entrada: só com convite. A primeira conta, num sistema vazio, não precisa e vira a dona."""
from allauth.account.adapter import DefaultAccountAdapter
from django.conf import settings

from .models import Conta, Convite


def convite_da_visita(request):
    codigo = request.session.get("convite")
    convite = Convite.objects.filter(codigo=codigo).first() if codigo else None
    return convite if convite and convite.vale else None


class Adaptador(DefaultAccountAdapter):
    error_messages = {
        **DefaultAccountAdapter.error_messages,
        "email_password_mismatch": "E-mail ou senha não conferem.",
        "enter_current_password": "Essa não é a sua senha de agora.",
        "incorrect_password": "Essa não é a sua senha.",
        "too_many_login_attempts": "Muitas tentativas seguidas. Espere alguns minutos e tente de novo.",
        "email_taken": "Já existe uma conta com esse e-mail.",
        "duplicate_email": "Esse já é o seu e-mail.",
    }

    def is_open_for_signup(self, request):
        return not Conta.objects.exists() or convite_da_visita(request) is not None

    def is_email_verified(self, request, email):
        """Onde não há envio de e-mail, vale o que a pessoa digitou. Sem isto, pedir a troca apagaria o e-mail atual."""
        return settings.EMAIL_EM_ARQUIVO or super().is_email_verified(request, email)
