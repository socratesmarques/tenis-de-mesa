from django.urls import path

from . import analise, telas, telas_pontos, videos, vitrine

urlpatterns = [
    path("", telas.apresentacao, name="apresentacao"),
    path("vitrine/<str:nome>", vitrine.servir, name="vitrine"),
    path("privacidade/", telas.privacidade, name="privacidade"),
    path("convite/<str:codigo>/", telas.usar_convite, name="usar_convite"),
    path("convites/", telas.convites, name="convites"),
    path("perfil/", telas.perfil, name="perfil"),
    path("perfil/foto/<int:conta>/", telas.foto, name="foto"),
    path("perfil/apagar/", telas.apagar_conta, name="apagar_conta"),
    path("partidas/", telas.partidas, name="partidas"),
    path("partidas/nova/", telas.editar_partida, name="nova_partida"),
    path("partidas/<int:pk>/", telas.partida, name="partida"),
    path("partidas/<int:pk>/editar/", telas.editar_partida, name="editar_partida"),
    path("partidas/<int:pk>/apagar/", telas.apagar_partida, name="apagar_partida"),
    path("evolucao/", telas.evolucao, name="evolucao"),
    path("treino/", telas.ver_treino, name="treino"),
    path("adversarios/", telas.adversarios, name="adversarios"),
    path("adversarios/<int:pk>/", telas.adversario, name="adversario"),
    path("adversarios/<int:pk>/vinculo/", telas.pedir_vinculo, name="pedir_vinculo"),
    path("vinculos/<int:pk>/", telas.responder_vinculo, name="responder_vinculo"),
    # vídeos
    path("partidas/<int:pk>/videos/", videos.criar, name="criar_video"),
    path("videos/<uuid:pk>/", videos.tela, name="video"),
    path("videos/<uuid:pk>/parte/", videos.receber_parte, name="receber_parte"),
    path("videos/<uuid:pk>/estado/", videos.estado, name="estado_video"),
    path("videos/<uuid:pk>/mesa/", videos.confirmar_mesa, name="confirmar_mesa"),
    path("videos/<uuid:pk>/acao/", videos.acao, name="acao_video"),
    path("videos/<uuid:pk>/apagar/", videos.apagar, name="apagar_video"),
    path("videos/<uuid:pk>/arquivo/<str:nome>/", videos.arquivo, name="arquivo_video"),
    # pontos e mapa de calor
    path("videos/<uuid:pk>/conferir/", telas_pontos.conferir, name="conferir_pontos"),
    path("videos/<uuid:pk>/pontos/novo/", telas_pontos.novo_ponto, name="novo_ponto"),
    path("pontos/<int:pk>/", telas_pontos.salvar_ponto, name="salvar_ponto"),
    path("pontos/<int:pk>/clipe/", telas_pontos.clipe_do_ponto, name="clipe_do_ponto"),
    path("pontos/<int:pk>/capa/", telas_pontos.capa_do_ponto, name="capa_do_ponto"),
    path("mapa/", telas_pontos.ver_mapa, name="mapa"),
    path("mapa/dados/", telas_pontos.dados_do_mapa, name="dados_do_mapa"),
    path("saque/", telas_pontos.ver_saque, name="saque"),
    # o que o bola.js pede: os caminhos são os mesmos do app.py
    path("analise/bola.js", analise.programa, {"nome": "bola.js"}, name="bola_js"),
    path("analise/placa.js", analise.programa, {"nome": "placa.js"}, name="placa_js"),
    path("analise/ort/<str:nome>", analise.biblioteca),
    path("analise/<str:rota>", analise.dados),
]
