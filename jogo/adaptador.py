"""Regras de entrada: só com convite. A primeira conta, num sistema vazio, não precisa e vira a dona."""
from allauth.account.adapter import DefaultAccountAdapter

from .models import Conta, Convite


def convite_da_visita(request):
    codigo = request.session.get("convite")
    convite = Convite.objects.filter(codigo=codigo).first() if codigo else None
    return convite if convite and convite.vale else None


class Adaptador(DefaultAccountAdapter):
    def is_open_for_signup(self, request):
        return not Conta.objects.exists() or convite_da_visita(request) is not None
