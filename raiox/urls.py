from django.urls import include, path

urlpatterns = [
    path("conta/", include("allauth.account.urls")),      # entrar, sair, criar conta, recuperar acesso
    path("", include("jogo.urls")),
]

handler404 = "jogo.telas.nao_achei"
handler500 = "jogo.telas.quebrou"
