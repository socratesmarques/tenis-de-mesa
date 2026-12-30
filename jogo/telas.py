"""As telas da conta, do perfil, das partidas e dos adversários.
Regra de todas: a busca sempre começa pelo que é da pessoa (dono=request.user). O que é de outro dá 404."""
from datetime import timedelta

from allauth.account.decorators import reauthentication_required
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Count, F, Max, Prefetch
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.gzip import gzip_page
from django.views.decorators.http import require_POST

from . import arquivos, copia, mapa, raquete, relatorio, treino, vitrine
from .formularios import FormAdversario, FormConvite, FormPartida, FormPerfil, FormVinculo
from .models import Adversario, Conta, Convite, Partida, Ponto, Video, Vinculo
from .telas_pontos import listar, por_set


def apresentacao(request):
    if request.user.is_authenticated:
        return redirect("partidas")
    return render(request, "jogo/apresentacao.html", {"primeira_conta": not Conta.objects.exists(), "com_video": vitrine.versao()})


def privacidade(request):
    return render(request, "jogo/privacidade.html", {"copias": copia.GUARDAR, "dias": settings.DIAS_DO_ORIGINAL})


# convites

def usar_convite(request, codigo):
    if request.user.is_authenticated:
        return redirect("partidas")
    convite = Convite.objects.filter(codigo=codigo).first()
    if not convite or not convite.vale:
        return render(request, "jogo/convite_vencido.html", status=404)
    request.session["convite"] = codigo
    return redirect("account_signup")


@login_required
@user_passes_test(lambda conta: conta.is_staff, login_url="partidas", redirect_field_name=None)
def convites(request):
    form = FormConvite(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.instance.criado_por = request.user
        form.save()
        return redirect("convites")
    meus = [(c, request.build_absolute_uri(f"/convite/{c.codigo}/")) for c in request.user.convites.order_by("-criado")]
    return render(request, "jogo/convites.html", {
        "form": form, "convites": meus, "so_aqui": request.get_host().split(":")[0] in ("127.0.0.1", "localhost")})


# perfil

@login_required
def perfil(request):
    meu = request.user.perfil
    form = FormPerfil(request.POST or None, request.FILES or None, instance=meu)
    if request.method == "POST" and form.is_valid():
        try:
            if form.cleaned_data["arquivo_foto"]:
                arquivos.guardar_foto(meu, form.cleaned_data["arquivo_foto"])
            form.save()
            messages.success(request, "Perfil salvo.")
            return redirect("perfil")
        except ValueError as e:
            form.add_error("arquivo_foto", str(e))
    pedidos = Vinculo.objects.filter(email__iexact=request.user.email, situacao="pendente").select_related("adversario__dono__perfil")
    aceitos = request.user.vinculos.filter(situacao="aceito").select_related("adversario__dono__perfil")
    return render(request, "jogo/perfil.html", {"form": form, "perfil": meu, "pedidos": pedidos, "aceitos": aceitos, "raquete": raquete.por_extenso(meu.raquete)})


@login_required
def foto(request, conta):
    """A própria foto, ou a de quem aceitou ser ligado a um adversário meu."""
    if conta == request.user.pk:
        dono = request.user.perfil
    else:
        v = get_object_or_404(Vinculo.objects.select_related("para__perfil"), adversario__dono=request.user, para=conta, situacao="aceito")
        dono = v.para.perfil
    if not dono.foto:
        raise Http404
    return arquivos.enviar(request, settings.FOTOS / dono.foto, "image/jpeg")


@login_required
@reauthentication_required
def apagar_conta(request):
    """Some com tudo: perfil, partidas, adversários, vídeos em disco, foto e sessão. Pede a senha de novo."""
    if request.method == "POST":
        conta = request.user
        Video.objects.filter(partida__dono=conta).update(parar=True)
        logout(request)
        conta.delete()
        return render(request, "jogo/conta_apagada.html")
    return render(request, "jogo/apagar_conta.html", {
        "partidas": request.user.partidas.count(), "videos": Video.objects.filter(partida__dono=request.user).count()})


# partidas

def minhas_partidas(conta):
    return (Partida.objects.filter(dono=conta).select_related("adversario__vinculo__para__perfil")
            .prefetch_related("sets", "videos"))


def contas_de(partidas):
    """Vitórias, sets e pontos somados de uma lista de partidas."""
    soma = {"partidas": 0, "com_placar": 0, "vitorias": 0, "derrotas": 0, "sets_meus": 0, "sets_dele": 0, "pontos_meus": 0, "pontos_dele": 0}
    for p in partidas:
        meus, dele = p.placar
        soma["partidas"] += 1
        soma["vitorias"] += p.resultado == "vitoria"
        soma["derrotas"] += p.resultado == "derrota"
        soma["sets_meus"] += meus
        soma["sets_dele"] += dele
        soma["pontos_meus"] += sum(s.meus for s in p.sets.all())
        soma["pontos_dele"] += sum(s.dele for s in p.sets.all())
        soma["com_placar"] += bool(p.sets.all())
    soma["decididas"] = soma["vitorias"] + soma["derrotas"]            # partida parada no meio tem placar, mas ninguém ganhou ainda
    soma["aproveitamento"] = f"{100 * soma['vitorias'] / soma['decididas']:.1f}".replace(".", ",").removesuffix(",0") if soma["decididas"] else None
    return soma


def faixa_do_treino(conta):
    t = treino.atual(conta)
    if not t:
        return None
    semana = treino.andamento(t)
    return {"nome": treino.nome_do(t.foco, conta.perfil.mao), **semana, "faltam": max(0, semana["sessoes"] - semana["feitos"]), "pct": min(100, 100 * semana["feitos"] // semana["sessoes"])}


@login_required
def partidas(request):
    """A lista e o resumo do período escolhido. Os avisos de vídeo valem para a conta toda: não somem por causa do período."""
    todas = list(minhas_partidas(request.user))
    dias = int(request.GET["dias"]) if request.GET.get("dias") in dict(mapa.PERIODOS) else None
    lista = [p for p in todas if not dias or p.data >= timezone.localdate() - timedelta(days=dias)]
    # o que foi cancelado já foi decidido: continua na partida, mas não vira aviso
    pendentes = [v for p in todas for v in p.videos.all() if v.situacao not in ("pronto", "cancelado") and not v.aviso_fechado]
    perdi = mapa.so_perdi(request.user, request.user.perfil.mao, dias=dias)
    return render(request, "jogo/partidas.html", {
        "tem_partidas": bool(todas), "dias": dias, "periodos": mapa.PERIODOS, "quantos": perdi["situacoes"][0]["n"] if perdi["manchete"]["zona"] else 0,
        "partidas": lista, "contas": contas_de(lista), "pendentes": pendentes, "frente": perdi["manchete"], "calor": mapa.miniatura(perdi), "treino": faixa_do_treino(request.user),
        "com_video": any(v.situacao == "pronto" for p in lista for v in p.videos.all())})


@login_required
def editar_partida(request, pk=None):
    atual = get_object_or_404(Partida, pk=pk, dono=request.user) if pk else None
    form = FormPartida(request.POST or None, instance=atual, dono=request.user,
                       initial={} if atual else {"adversario_nome": request.GET.get("contra", "")[:40]})
    if request.method == "POST" and form.is_valid():
        return redirect("partida", form.save().pk)
    return render(request, "jogo/editar_partida.html", {
        "form": form, "partida": atual,
        "conhecidos": Adversario.objects.filter(dono=request.user).select_related("vinculo__para__perfil").annotate(ultima=Max("partidas__data")).order_by(F("ultima").desc(nulls_last=True), "nome")})


@login_required
def partida(request, pk):
    p = get_object_or_404(minhas_partidas(request.user), pk=pk)
    mais = {}
    if Ponto.objects.filter(video__partida=p, vale=True).exists():
        perdi = mapa.so_perdi(request.user, request.user.perfil.mao, partida=p)
        prontos = [v for v in p.videos.all() if v.situacao == "pronto"]
        mais = {"com_dono": any(q.ganhou is not None for q in mapa.buscar(request.user, partida=p)), "perdi": perdi, "calor": mapa.miniatura(perdi), "fitas": [(v, por_set(v, listar(v))) for v in prontos]}
    return render(request, "jogo/partida.html", {
        "partida": p, "filtro": f"partida={p.pk}", **mais, "limite": settings.LIMITE_VIDEO, "pedaco": settings.PEDACO, "formatos": Video.FORMATOS})


@gzip_page
@login_required
def ver_relatorio(request, pk):
    p = get_object_or_404(minhas_partidas(request.user), pk=pk)
    dados = relatorio.da_partida(request.user, p, request.user.perfil.mao)
    return render(request, "jogo/relatorio.html", {"partida": p, "dados": dados}) if dados else redirect("partida", pk)


@login_required
def apagar_partida(request, pk):
    p = get_object_or_404(Partida, pk=pk, dono=request.user)
    if request.method == "POST":
        p.videos.update(parar=True)
        p.delete()
        messages.success(request, "Partida apagada.")
        return redirect("partidas")
    return render(request, "jogo/confirmar.html", {
        "titulo": "Apagar esta partida?", "volta": "partida", "volta_pk": p.pk, "botao": "Apagar partida",
        "texto": f"O placar contra {p.adversario} e os vídeos dela somem de vez. Não dá para desfazer."})


@login_required
def evolucao(request):
    lista = [p for p in reversed(minhas_partidas(request.user)) if p.sets.all()]
    linha = []
    for p in lista:
        meus, dele = p.placar
        linha.append({"partida": p, "meus": meus, "dele": dele, "lista_meus": range(meus), "lista_dele": range(dele)})
    return render(request, "jogo/evolucao.html", {
        "linha": linha[-24:], "todas": len(lista), "contas": contas_de(lista), "mudanca": mapa.antes_e_agora(request.user, request.user.perfil.mao),
        "minimo": mapa.MINIMO_PARA_CONCLUIR})


@login_required
def ver_treino(request):
    conta, mao = request.user, request.user.perfil.mao
    if request.method == "POST":
        fazer, foco = request.POST.get("fazer"), request.POST.get("foco")
        if fazer == "comecar" and foco in treino.FOCOS:
            treino.comecar(conta, foco)
        elif fazer in ("fiz", "nao_fiz"):
            treino.marcar_hoje(conta, fazer == "fiz")
        elif fazer == "parar":
            treino.parar(conta)
        return redirect("treino")
    atual, pedido = treino.atual(conta), request.GET.get("foco", "")
    pedido = pedido if pedido in treino.FOCOS else ""
    vendo = atual if atual and not pedido else None
    proposta = treino.propor(conta, mao, vendo.foco if vendo else pedido)
    semana = vendo and treino.andamento(vendo)
    return render(request, "jogo/treino.html", {
        "atual": atual, "vendo": vendo, "semana": semana, "proposta": proposta, "plano": proposta["plano"], "calor": proposta["calor"], "dias": treino.JANELA,
        "novo": treino.propor(conta, mao) if semana and semana["acabou"] else None, "resultados": treino.resultados(conta, mao),
        "zonas": [(f"{f}-{a}", treino.nome_do(f"{f}-{a}", mao), proposta["por_zona"][f"{f}-{a}"]) for f in mapa.FUNDURAS for a in mapa.ALAS],
        "alas": [mapa.nome_da_ala(a, mao) for a in mapa.ALAS], "erros_de_saque": proposta["por_zona"][treino.SAQUE]})


# adversários

@login_required
def adversarios(request):
    com_partidas = Prefetch("partidas", Partida.objects.prefetch_related("sets"))
    lista = (Adversario.objects.filter(dono=request.user).select_related("vinculo__para__perfil")
             .prefetch_related(com_partidas).annotate(vezes=Count("partidas")).order_by("-vezes", "nome"))
    return render(request, "jogo/adversarios.html", {"adversarios": [(a, contas_de(a.partidas.all())) for a in lista]})


def meu_adversario(request, pk):
    return get_object_or_404(Adversario.objects.select_related("vinculo__para__perfil"), pk=pk, dono=request.user)


@login_required
def adversario(request, pk):
    a = meu_adversario(request, pk)
    form = FormAdversario(request.POST or None, instance=a)
    if request.method == "POST":
        if "apagar" in request.POST:
            if a.partidas.exists():
                messages.error(request, "Apague antes as partidas contra essa pessoa.")
                return redirect("adversario", pk)
            a.delete()
            return redirect("adversarios")
        if form.is_valid():
            form.save()
            messages.success(request, "Adversário salvo.")
            return redirect("adversario", pk)
        a.refresh_from_db()
    lista = list(minhas_partidas(request.user).filter(adversario=a))
    perdi = mapa.so_perdi(request.user, request.user.perfil.mao, contra=a)
    dito = perdi["manchete"]["titulo"]
    perdi["manchete"]["titulo"] = f"Contra {a}, {dito[0].lower()}{dito[1:]}"
    return render(request, "jogo/adversario.html", {
        "perdi": perdi, "calor": mapa.miniatura(perdi), "filtro": f"contra={a.pk}", "plano": relatorio.plano(request.user, request.user.perfil.mao, contra=a),
        "adversario": a, "vinculo": getattr(a, "vinculo", None), "form": form, "form_vinculo": FormVinculo(),
        "partidas": lista, "contas": contas_de(lista)})


@login_required
@require_POST
def pedir_vinculo(request, pk):
    a = meu_adversario(request, pk)
    antigo = getattr(a, "vinculo", None)
    if "desfazer" in request.POST:
        if antigo and antigo.situacao != "recusado":       # o "não" dele continua valendo
            antigo.delete()
        return redirect("adversario", pk)
    form = FormVinculo(request.POST)
    if antigo:
        messages.error(request, "Já existe um pedido para esse adversário.")
    elif not form.is_valid():
        messages.error(request, "Digite um e-mail válido.")
    elif form.cleaned_data["email"].lower() == request.user.email.lower():
        messages.error(request, "Esse é o seu e-mail.")
    else:
        form.instance.adversario = a
        form.save()
        messages.success(request, "Pedido feito. Se essa pessoa tiver conta, ele aparece no perfil dela.")
    return redirect("adversario", pk)


@login_required
@require_POST
def responder_vinculo(request, pk):
    """Quem recebeu o pedido aceita, recusa ou, mais tarde, desfaz."""
    v = get_object_or_404(Vinculo.objects.exclude(situacao="recusado"), pk=pk, email__iexact=request.user.email)
    v.para = request.user
    v.situacao = "aceito" if request.POST.get("resposta") == "aceitar" else "recusado"
    v.save(update_fields=["para", "situacao"])
    return redirect("perfil")


def nao_achei(request, exception=None):
    return render(request, "jogo/erro.html", {"titulo": "Essa bola saiu da mesa",
                                              "texto": "A página não existe ou não é sua."}, status=404)


def quebrou(request):
    return render(request, "jogo/erro.html", {"titulo": "Algo quebrou do nosso lado",
                                              "texto": "Tente de novo em alguns minutos. O que você já enviou está guardado."}, status=500)
