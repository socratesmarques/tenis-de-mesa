"""Conferir os pontos, marcar o que faltou e ver o mapa de calor. Tudo começa pelo que é da pessoa: o resto dá 404."""
import math

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.gzip import gzip_page
from django.views.decorators.http import require_POST

from . import arquivos, mapa, momentos, saque
from .contagem import recontar
from .models import Adversario, Partida, Ponto
from .recortes import comeco, duracao, recortar
from .videos import meu_video, negar


def meu_ponto(request, pk):
    return get_object_or_404(Ponto.objects.select_related("video__partida__adversario__vinculo__para__perfil"), pk=pk, video__partida__dono=request.user)


def listar(video):
    """Os pontos de um vídeo como a tela precisa: o que a imagem mostrou, o que a pessoa disse e o placar antes de cada um."""
    todos = list(video.pontos.all())
    for p in todos:
        p.video = video
    placar = {p.pk: (meus, dele) for p, meus, dele in mapa.com_placar([p for p in todos if p.vale])}
    return [{**para_a_tela(p), "placar": placar.get(p.pk)} for p in todos]


def para_a_tela(p):
    """Um ponto, menos o placar, que depende de todos os que vêm antes."""
    return {**mapa.cartao(p), "vale": p.vale, "abre_set": p.abre_set, "ganhei": p.ganhei, "palpite": p.palpite, "ganhou": p.ganhou,
            "como": p.como, "terminou": p.terminou, "como_visto": p.como_visto, "caiu": p.caiu, "lugar_meu": bool(p.lugar) and not p.lugar_do_outro, "lugar_do_outro": p.lugar_do_outro,
            "saquei": p.saquei, "saque_dito": p.saque_dito, "salvar": reverse("salvar_ponto", args=[p.pk]),
            "tem_clipe": p.clipe.is_file(), "ini": p.ini, "fim": p.fim, "comeco": round(comeco(p), 3),
            "quiques": [{"u": q["u"], "v": q["v"], "meu": q["lado"] == p.meu_lado, "t": q["t"]} for q in p.quiques if q["u"] is not None]}


def por_set(video, lista):
    """A mesma lista separada por set, com a contagem ao lado do placar que a pessoa informou."""
    sets, informado = [], {s.numero: (s.meus, s.dele) for s in video.partida.sets.all()}
    for n, p in enumerate([p for p in lista if p["vale"]], 1):
        if not sets or sets[-1]["numero"] != p["set"]:
            sets.append({"numero": p["set"], "pontos": [], "meus": p["placar"][0], "dele": p["placar"][1], "sem": 0, "aviso": ""})
        s = sets[-1]
        s["pontos"].append({**p, "numero": n})
        s["meus"], s["dele"], s["sem"] = s["meus"] + (p["ganhou"] is True), s["dele"] + (p["ganhou"] is False), s["sem"] + (p["ganhou"] is None)
    for s in sets:
        certo = informado.get(s["numero"])
        if certo and certo != (s["meus"], s["dele"]):
            sobra = sum(certo) - s["meus"] - s["dele"] - s["sem"]
            trocado = s["meus"] > certo[0] or s["dele"] > certo[1]
            s["aviso"] = f"O placar que você informou é {certo[0]} a {certo[1]}" + (
                f": {'falta' if sobra == 1 else 'faltam'} {sobra} ponto{'s' * (sobra > 1)} no vídeo." if sobra > 0 else ": há pontos a mais aqui." if sobra < 0
                else ": algum ponto está com o dono trocado." if trocado else ".")
    return sets


@login_required
def conferir(request, pk):
    video = meu_video(request, pk)
    if video.situacao != "pronto" or not video.pontos.exists():
        return redirect("video", pk)
    lista = listar(video)
    return render(request, "jogo/conferir_pontos.html", {"video": video, "partida": video.partida, "pontos": lista, "sets": por_set(video, lista)})


SO_DELE = {"como", "lugar"}                                # não mexem no placar, no set nem no lado: os outros pontos ficam como estão


@gzip_page
@login_required
@require_POST
def salvar_ponto(request, pk):
    """Um toque: quem ganhou, quem sacou, como terminou, onde a bola caiu, se foi mesmo ponto ou se um set começa ali. Só muda o que veio.
    Devolve só o ponto quando nada mais depende dele, e a lista inteira quando o placar é outro."""
    ponto = meu_ponto(request, pk)
    veio, muda = request.POST, {}
    if "ganhei" in veio:
        if veio["ganhei"] not in ("1", "0", ""):
            return negar("Diga quem ganhou o ponto.")
        muda["ganhei"] = {"1": True, "0": False, "": None}[veio["ganhei"]]
    if "como" in veio:
        if veio["como"] and veio["como"] not in dict(Ponto.COMO):
            return negar("Escolha como o ponto terminou.")
        muda["como"] = veio["como"]
    if "saque_dito" in veio:
        if veio["saque_dito"] and veio["saque_dito"] not in dict(Ponto.SACOU):
            return negar("Diga quem sacou.")
        muda["saque_dito"] = veio["saque_dito"]
    if "u" in veio or "v" in veio:
        try:
            lugar = {"u": round(float(veio["u"]), 3), "v": round(float(veio["v"]), 3)}
        except (KeyError, ValueError):
            return negar("Toque na mesa para dizer onde a bola caiu.")
        if not all(math.isfinite(x) and 0 <= x <= 1 for x in lugar.values()):
            return negar("Toque dentro da mesa.")
        muda["lugar"] = lugar
    if "sem_lugar" in veio:
        muda["lugar"] = None
    if "vale" in veio:
        muda["vale"] = veio["vale"] == "1"
    if "abre_set" in veio:
        marcados = list(ponto.video.pontos.filter(vale=True))
        if not any(p.abre_set for p in marcados):          # a primeira marca à mão: as viradas que já apareciam na tela viram marcas também
            viradas = [b.pk for a, b in zip(marcados, marcados[1:]) if a.do_set != b.do_set]
            Ponto.objects.filter(pk__in=viradas).update(abre_set=True)
        muda["abre_set"] = veio["abre_set"] == "1"
    if not muda:
        return negar("Nada para mudar.")
    for campo, valor in muda.items():
        setattr(ponto, campo, valor)
    if muda.get("lugar"):
        if not ponto.quem_perdeu:
            return negar("Diga antes quem ganhou o ponto: a bola caiu do lado de quem perdeu.")
        muda["lugar"]["de"] = ponto.quem_perdeu
    with transaction.atomic():
        Ponto.objects.filter(pk=pk).update(**muda)
        if not muda.keys() <= SO_DELE:
            recontar(ponto.video)
    if muda.keys() <= SO_DELE:
        return JsonResponse({"ponto": para_a_tela(ponto)})
    lista = listar(ponto.video)
    return JsonResponse({"pontos": lista, "fita": render_to_string("jogo/fita_de_pontos.html", {"video": ponto.video, "sets": por_set(ponto.video, lista)})})


@login_required
@require_POST
def novo_ponto(request, pk):
    """A pessoa marcou no vídeo um ponto que a análise não achou."""
    video = meu_video(request, pk)
    if video.situacao != "pronto" or not video.tem("clip.mp4"):
        return negar("O vídeo inteiro já não está guardado. Não dá para marcar pontos novos.", 409)
    try:
        ini, fim = round(float(request.POST["ini"]), 3), round(float(request.POST["fim"]), 3)
    except (KeyError, ValueError):
        return negar("Marque o começo e o fim do ponto.")
    if not (math.isfinite(ini) and math.isfinite(fim) and 0 <= ini and 0.5 <= fim - ini <= 180):
        return negar("O fim precisa vir depois do começo, com no máximo 3 minutos.")
    dura = duracao(video)
    if dura and fim > dura + 0.05:
        return negar("Esse trecho passa do fim do vídeo.")
    if any(min(fim, p.fim) - max(ini, p.ini) > 0.5 * min(fim - ini, p.fim - p.ini) for p in video.pontos.filter(vale=True)):
        return negar("Já existe um ponto nesse momento do vídeo.", 409)
    ponto = Ponto.objects.create(video=video, ini=ini, fim=fim, a_mao=True)
    if not recortar(ponto):
        ponto.delete()
        return negar("Não consegui recortar esse trecho do vídeo.")
    recontar(video)
    return JsonResponse({"ir": reverse("conferir_pontos", args=[pk]) + f"?ponto={ponto.pk}"})


@login_required
def clipe_do_ponto(request, pk):
    return arquivos.enviar(request, meu_ponto(request, pk).clipe, "video/mp4")


@login_required
def capa_do_ponto(request, pk):
    return arquivos.enviar(request, meu_ponto(request, pk).capa, "image/jpeg")


# mapa de calor

def filtros(request):
    """O que veio na URL, conferido. Partida ou adversário que não é da pessoa dá 404."""
    g, numero = request.GET, lambda nome: int(request.GET[nome]) if request.GET.get(nome, "").isdecimal() and len(request.GET[nome]) < 10 else None
    f = {"partida": numero("partida"), "contra": numero("contra"), "do_set": numero("set"), "dias": numero("dias"),
         "fase": g.get("fase") if g.get("fase") in ("saque", "recepcao") else "", "conferidos": g.get("conferidos") == "1"}
    if f["partida"]:
        f["partida"] = get_object_or_404(Partida.objects.select_related("adversario__vinculo__para__perfil"), pk=f["partida"], dono=request.user)
    if f["contra"]:
        f["contra"] = get_object_or_404(Adversario, pk=f["contra"], dono=request.user)
    return f


def para_filtrar(request, f):
    """O que os campos de filtro mostram."""
    return {"partida": f["partida"], "contra": f["contra"], "filtros": f, "periodos": mapa.PERIODOS, "sets": range(1, (f["partida"].melhor_de if f["partida"] else 7) + 1),
            "adversarios": Adversario.objects.filter(dono=request.user, partidas__videos__pontos__vale=True).distinct()}


@gzip_page
@login_required
def ver_mapa(request):
    f, mao = filtros(request), request.user.perfil.mao
    return render(request, "jogo/mapa.html", {"dados": mapa.montar(request.user, mao, **f), "mao": request.user.perfil.get_mao_display().lower(), **para_filtrar(request, f)})


@gzip_page
@login_required
def dados_do_mapa(request):
    return JsonResponse(mapa.montar(request.user, request.user.perfil.mao, **filtros(request)))


@gzip_page
@login_required
def ver_saque(request):
    f = filtros(request)
    return render(request, "jogo/saque.html", {"dados": saque.raio_x(request.user, **f), **para_filtrar(request, f)})


@gzip_page
@login_required
def ver_momentos(request):
    f = filtros(request)
    return render(request, "jogo/momentos.html", {"dados": momentos.quando(request.user, **f), "filtrando": any(f.values()), **para_filtrar(request, f)})
