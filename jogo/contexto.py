from django.conf import settings

from .models import Vinculo


def geral(request):
    """O que todas as telas usam."""
    conta = getattr(request, "user", None)
    dentro = bool(conta and conta.is_authenticated)
    return {
        "pedidos_abertos": Vinculo.objects.filter(email__iexact=conta.email, situacao="pendente").count() if dentro else 0,
        "email_em_arquivo": settings.EMAIL_EM_ARQUIVO,
    }
