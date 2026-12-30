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

from . import arquivos, duvidas, mapa, momentos, saque
from .contagem import recontar
from .models import Adversario, Correcao, Partida, Ponto
from .recortes import comeco, duracao, recortar
from .videos import meu_video, negar


def meu_ponto(request, pk):
    return get_object_or_404(Ponto.objects.select_related("video__partida__adversario__vinculo__para__perfil"), pk=pk, video__partida__dono=request.user)


def listar(video):
    """Os pontos de um vídeo como a tela precisa: o que a imagem mostrou, o que a pessoa disse e o placar antes de cada um."""
    todos = [p for p in video.pontos.all() if p.descarte not in Ponto.TROCADOS]
    for p in todos:
        p.video = video
    motivos = duvidas.motivos(video, todos)
    placar = {p.pk: (meus, dele) for p, meus, dele in mapa.com_placar([p for p in todos if p.vale])}
    return [{**para_a_tela(p), "placar": placar.get(p.pk), "motivos": motivos[p.pk], "suspeito": duvidas.suspeito(p, motivos[p.pk])} for p in todos]


def para_a_tela(p):
    """Um ponto, menos o placar, que depende de todos os que vêm antes."""
    return {**mapa.cartao(p), "vale": p.vale, "vale_dito": p.vale_dito, "unir": reverse("unir_pontos", args=[p.pk]), "dividir": reverse("dividir_ponto", args=[p.pk]), "abre_set": p.abre_set, "ganhei": p.ganhei, "palpite": p.palpite, "ganhou": p.ganhou,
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
    ultimo = sets[-1]["numero"] if sets else None
    for s in sets:
        certo = informado.get(s["numero"])
        if certo and certo != (s["meus"], s["dele"]):
            sobra = sum(certo) - s["meus"] - s["dele"] - s["sem"]
            trocado = s["meus"] > certo[0] or s["dele"] > certo[1]
            s["aviso"] = f"O placar que você informou é {certo[0]} a {certo[1]}" + (
                f": {'falta' if sobra == 1 else 'faltam'} {sobra} ponto{'s' * (sobra > 1)} no vídeo{', ou ele acaba antes do fim do set' * (s['numero'] == ultimo)}." if sobra > 0 else ": há pontos a mais aqui." if sobra < 0
                else ": algum ponto está com o dono trocado." if trocado else ".")
    return sets


@login_required
def conferir(request, pk):
    video = meu_video(request, pk)
    if video.situacao != "pronto" or not video.pontos.exists():
        return redirect("video", pk)
    lista = listar(video)
    return render(request, "jogo/conferir_pontos.html", {"video": video, "partida": video.partida, "pontos": lista, "sets": por_set(video, lista), "fora": fora(lista),
                                                         "corta": video.tem("clip.mp4"), "desfaz": video.correcoes.exists()})


def fora(lista):
    return [p for p in lista if not p["vale"]]


def tudo(video, foco=None):
    """A resposta de quando o placar pode ter mudado: a lista inteira e a fita. `foco`: o ponto que a tela deve mostrar."""
    lista = listar(video)
    return JsonResponse({"pontos": lista, "foco": foco, "desfaz": video.correcoes.exists(),
                         "fita": render_to_string("jogo/fita_de_pontos.html", {"video": video, "sets": por_set(video, lista), "fora": fora(lista)})})


def lembrar(video, antes, criados=()):
    """Guarda como estava, para o Desfazer. `antes`: {id: {campo: valor}}."""
    Correcao.objects.create(video=video, antes=antes, criados=list(criados))
    velhas = list(video.correcoes.values_list("pk", flat=True)[Correcao.GUARDADAS:])
    Correcao.objects.filter(pk__in=velhas).delete()


SO_DELE = {"como", "lugar"}                                # não mexem no placar, no set nem no lado: os outros pontos ficam como estão


@gzip_page
@login_required
@require_POST
def salvar_ponto(request, pk):
    """Um toque: quem ganhou, quem sacou, como terminou, onde a bola caiu, se foi mesmo ponto ou se um set começa ali. Só muda o que veio.
    Devolve só o ponto quando nada mais depende dele, e a lista inteira quando o placar é outro."""
    ponto = meu_ponto(request, pk)
    veio, muda, viradas = request.POST, {}, []
    if ponto.descarte in Ponto.TROCADOS:
        return negar("Este pedaço já faz parte de outro ponto. Recarregue a página.", 409)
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
        muda["vale"], muda["vale_dito"] = veio["vale"] == "1", True
    if "abre_set" in veio:
        marcados = list(ponto.video.pontos.filter(vale=True))
        if not any(p.abre_set for p in marcados):          # a primeira marca à mão: as viradas que já apareciam na tela viram marcas também
            viradas = [b.pk for a, b in zip(marcados, marcados[1:]) if a.do_set != b.do_set and b.pk != pk]
        muda["abre_set"] = veio["abre_set"] == "1"
    if not muda:
        return negar("Nada para mudar.")
    antes = {pk: {campo: getattr(ponto, campo) for campo in muda}}
    for campo, valor in muda.items():
        setattr(ponto, campo, valor)
    if muda.get("lugar"):
        if not ponto.quem_perdeu:
            return negar("Diga antes quem ganhou o ponto: a bola caiu do lado de quem perdeu.")
        muda["lugar"]["de"] = ponto.quem_perdeu
    with transaction.atomic():
        if muda != antes[pk]:
            lembrar(ponto.video, {**antes, **{outro: {"abre_set": False} for outro in viradas}})
        Ponto.objects.filter(pk__in=viradas).update(abre_set=True)
        Ponto.objects.filter(pk=pk).update(**muda)
        if not muda.keys() <= SO_DELE:
            recontar(ponto.video)
    if muda.keys() <= SO_DELE:
        return JsonResponse({"ponto": para_a_tela(ponto)})
    return tudo(ponto.video, pk)


SEM_INTEIRO = "O vídeo inteiro já não está guardado. Não dá para cortar pontos novos."


def trocar_por(video, velhos, novos, motivo):
    """Põe pontos novos no lugar de outros, que ficam guardados com o recorte e tudo o que a pessoa disse. Devolve o erro, se não deu."""
    feitos = []
    for p in novos:                                        # os recortes levam segundos: só depois deles o banco muda
        p.vale = False
        p.descarte = "unido"                               # até ficar pronto, não aparece em lugar nenhum
        p.save()
        feitos.append(p)
        if not recortar(p):
            for f in feitos:
                apagar_ponto(f)
            return negar("Não consegui recortar esse trecho do vídeo.")
    with transaction.atomic():
        lembrar(video, {v.pk: {"vale": v.vale, "vale_dito": v.vale_dito, "descarte": v.descarte} for v in velhos}, [p.pk for p in novos])
        Ponto.objects.filter(pk__in=[v.pk for v in velhos]).update(vale=False, vale_dito=True, descarte=motivo)
        Ponto.objects.filter(pk__in=[p.pk for p in novos]).update(vale=True, descarte="")
        recontar(video)


def apagar_ponto(p):
    clipe, capa = p.clipe, p.capa
    p.delete()
    clipe.unlink(missing_ok=True)
    capa.unlink(missing_ok=True)


@login_required
@require_POST
def unir(request, pk):
    """O rali foi achado em dois pedaços: este e o próximo viram um ponto só. Quem ganhou é o que se sabe do segundo pedaço."""
    a = meu_ponto(request, pk)
    video = a.video
    if video.situacao != "pronto" or not video.tem("clip.mp4"):
        return negar(SEM_INTEIRO, 409)
    b = video.pontos.filter(vale=True, ini__gt=a.ini).first()
    if not a.vale or b is None:
        return negar("Não há outro ponto depois deste para unir.")
    if b.fim - a.ini > 180:
        return negar("Os dois juntos passam de 3 minutos: não podem ser o mesmo ponto.")
    dito = b if b.conferido or not a.conferido else a
    novo = Ponto(video=video, ini=a.ini, fim=max(a.fim, b.fim), a_mao=True, saca=a.saca, golpes=a.golpes + b.golpes, quiques=a.quiques + b.quiques, perdeu=b.perdeu, trocado=a.trocado,
                 como_visto=b.como_visto, certeza=b.certeza, ganhei=dito.ganhei, como=dito.como, lugar=dito.lugar, saque_dito=a.saque_dito, abre_set=a.abre_set, do_set=a.do_set, meu_lado=a.meu_lado)
    return trocar_por(video, [a, b], [novo], "unido") or tudo(video, novo.pk)


@login_required
@require_POST
def dividir(request, pk):
    """Dois pontos vieram num trecho só. O que a pessoa disse de quem ganhou fica no segundo, onde o trecho acaba; quem sacou, no primeiro."""
    p = meu_ponto(request, pk)
    video = p.video
    if video.situacao != "pronto" or not video.tem("clip.mp4"):
        return negar(SEM_INTEIRO, 409)
    try:
        t = round(float(request.POST["t"]), 3)
    except (KeyError, ValueError):
        return negar("Pare o vídeo no fim do primeiro ponto.")
    if not p.vale or not (math.isfinite(t) and p.ini + 0.5 <= t <= p.fim - 0.5):
        return negar("Pare o vídeo entre os dois pontos, longe do começo e do fim.")
    comum = {"video": video, "a_mao": True, "trocado": p.trocado, "do_set": p.do_set, "meu_lado": p.meu_lado}
    um = Ponto(ini=p.ini, fim=t, saca=p.saca, saque_dito=p.saque_dito, abre_set=p.abre_set, golpes=[g for g in p.golpes if g[0] <= t], quiques=[q for q in p.quiques if q["t"] <= t], **comum)
    dois = Ponto(ini=t, fim=p.fim, perdeu=p.perdeu, como_visto=p.como_visto, certeza=p.certeza, ganhei=p.ganhei, como=p.como, lugar=p.lugar,
                 golpes=[g for g in p.golpes if g[0] > t], quiques=[q for q in p.quiques if q["t"] > t], **comum)
    return trocar_por(video, [p], [um, dois], "dividido") or tudo(video, um.pk)


@login_required
@require_POST
def desfazer(request, pk):
    """Volta o último toque da pessoa neste vídeo."""
    video = meu_video(request, pk)
    with transaction.atomic():
        ultima = video.correcoes.first()
        if ultima is None:
            return negar("Não há o que desfazer.", 409)
        for ponto, campos in ultima.antes.items():
            video.pontos.filter(pk=ponto).update(**campos)
        criados = list(video.pontos.filter(pk__in=ultima.criados))
        ultima.delete()
        for p in criados:
            apagar_ponto(p)
        recontar(video)
    foco = next((int(ponto) for ponto in ultima.antes if video.pontos.filter(pk=ponto).exists()), None)
    return tudo(video, foco)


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
    lembrar(video, {}, [ponto.pk])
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
