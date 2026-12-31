"""Envio em pedaços, conferência da mesa e andamento de um vídeo."""
import hashlib
import json
import math
import os
import re
import secrets
import shutil
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from app import EXTENSOES

from . import arquivos, contagem, duvidas
from .models import Partida, Video
from .trabalho import ficou_velho, por_na_fila

TIPOS = {"pronto": ("vertical.mp4", "video/mp4"), "mesa": ("olhar_mesa.jpg", "image/jpeg"),
         "jogo": ("olhar_jogo.jpg", "image/jpeg"), "inteiro": ("fonte.mp4", "video/mp4"), "planilha": ("estatisticas.csv", "text/csv; charset=utf-8"),
         "resumo": ("resumo.png", "image/png"), "capa": ("previa.png", "image/png"),
         "agora": ("agora.jpg", "image/jpeg")}         # o que a análise está olhando neste momento; some quando ela acaba


def meu_video(request, pk):
    return get_object_or_404(Video.objects.select_related("partida__adversario__vinculo__para__perfil"), pk=pk, partida__dono=request.user)


def negar(texto, status=400):
    return JsonResponse({"erro": texto}, status=status)


def prova_do_comeco(caminho, ate):
    """O resumo dos primeiros `ate` bytes, lidos aos poucos: um resumo por bloco e o resumo de todos eles. O resumo.js faz a mesma conta no
    arquivo da pessoa. None se o arquivo guardado tem menos do que isso."""
    blocos = []
    try:
        with open(caminho, "rb") as f:
            while ate > 0:
                conta, falta = hashlib.sha256(), min(ate, settings.PEDACO)
                ate -= falta
                while falta:
                    lido = f.read(min(falta, 1 << 20))
                    if not lido:
                        return None
                    conta.update(lido)
                    falta -= len(lido)
                blocos.append(conta.hexdigest())
    except OSError:
        return None
    return hashlib.sha256("".join(blocos).encode()).hexdigest()


def ler_provas(texto):
    """{id: (até onde, prova)} do que a página mandou; o que não fizer sentido fica de fora."""
    try:
        return {p["id"]: (p["ate"], p["prova"]) for p in json.loads(texto) if isinstance(p["id"], str) and type(p["ate"]) is int and isinstance(p["prova"], str)}
    except (ValueError, TypeError, KeyError, RecursionError):
        return {}


def assumir(video):
    """Este envio passa a ser da janela que pediu agora; a que estava antes para. None se ele andou enquanto isso."""
    chave = secrets.token_hex(16)
    with transaction.atomic():
        if not Video.objects.filter(pk=video.pk, situacao="enviando", recebido=video.recebido).update(chave_envio=chave):
            return None
        if video.recebido == video.tamanho:                # já tinha chegado inteiro e faltou só ir para a fila
            por_na_fila(video, situacao="olhar")
    return JsonResponse({"id": str(video.pk), "recebido": video.recebido, "chave": chave})


@login_required
@require_POST
def criar(request, pk):
    """Reserva o lugar do vídeo. Nome e tamanho iguais não bastam para continuar um envio parado: a página precisa provar que o começo do
    arquivo é o que já está aqui. Se não for, começa outro envio e o parado fica como estava."""
    partida = get_object_or_404(Partida, pk=pk, dono=request.user)
    nome, ext = os.path.splitext(os.path.basename(request.POST.get("nome", "")))
    ext = ext.lower()
    try:
        tamanho = int(request.POST.get("tamanho", ""))
    except ValueError:
        return negar("Pedido inválido.")
    if ext not in EXTENSOES:
        return negar("Esse arquivo não é um vídeo que eu conheço. Use MP4 ou MOV.")
    if not 0 < tamanho <= settings.LIMITE_VIDEO:
        return negar(f"O vídeo precisa ter até {settings.LIMITE_VIDEO >> 30} GB.", 413)
    parados, provas = list(partida.videos.filter(situacao="enviando", nome=(nome + ext)[-120:], tamanho=tamanho)), ler_provas(request.POST.get("provas", "[]"))
    perguntar = JsonResponse({"incompletos": [{"id": str(v.pk), "recebido": v.recebido} for v in parados if v.recebido], "bloco": settings.PEDACO})
    for v in parados:
        if not v.recebido:                                 # nada chegou: não há o que misturar
            continue
        ate, prova = provas.get(str(v.pk), (None, ""))
        if ate != v.recebido:                              # falta a prova, ou o envio andou desde que ela foi feita
            return perguntar
        if prova == prova_do_comeco(v.original, ate):
            return assumir(v) or perguntar
    vazio = next((v for v in parados if not v.recebido), None)
    if vazio and (r := assumir(vazio)):
        return r
    settings.VIDEOS.mkdir(parents=True, exist_ok=True)
    # a análise ainda gera arquivos perto do tamanho do original
    if shutil.disk_usage(settings.VIDEOS).free < 2 * tamanho + settings.FOLGA_DISCO:
        return negar("Não há espaço em disco para esse vídeo e a análise dele. Apague algum vídeo antigo e tente de novo.", 507)
    video = Video.objects.create(partida=partida, nome=(nome + ext)[-120:], extensao=ext, tamanho=tamanho)
    video.pasta.mkdir()
    return assumir(video)


OUTRA_JANELA = "Este vídeo está sendo enviado em outra janela. Continue por lá ou recarregue a página e escolha o mesmo arquivo."


@login_required
@require_POST
def receber_parte(request, pk):
    """Grava o pedaço que começa em ?de=. Ele só toca no arquivo depois de chegar inteiro e de se confirmar que é a vez dele: o que já foi
    aceito nunca muda."""
    video, chave = meu_video(request, pk), request.headers.get("X-Envio", "")
    de = request.GET.get("de", "")
    if video.situacao != "enviando":
        return negar("Este vídeo já foi enviado.", 409)
    if not chave or chave != video.chave_envio:
        return negar(OUTRA_JANELA, 409)
    if de != str(video.recebido):                     # pedaço repetido ou fora de ordem: diz de onde continuar
        return JsonResponse({"recebido": video.recebido}, status=409)
    try:
        chegando = int(request.headers.get("Content-Length") or 0)
    except ValueError:
        chegando = 0
    if not 0 < chegando <= min(settings.PEDACO, video.tamanho - video.recebido):
        return negar("Pedaço inválido.")
    pedaco = bytearray()                                   # no máximo settings.PEDACO
    while len(pedaco) < chegando and (bloco := request.read(min(chegando - len(pedaco), 1 << 20))):
        pedaco += bloco
    if len(pedaco) != chegando:
        return negar("O envio foi interrompido.")
    novo = video.recebido + chegando
    with transaction.atomic():                             # um de cada vez: quem perder a vez sai daqui sem ter gravado nada
        agora = Video.objects.select_for_update().filter(pk=video.pk, situacao="enviando", chave_envio=chave).values_list("recebido", flat=True).first()
        if agora is None:
            return negar(OUTRA_JANELA, 409)
        if agora != video.recebido:
            return JsonResponse({"recebido": agora}, status=409)
        video.original.touch()
        with open(video.original, "r+b") as f:
            f.seek(agora)
            f.write(pedaco)
        Video.objects.filter(pk=video.pk).update(recebido=novo)
        if novo == video.tamanho:
            por_na_fila(video, situacao="olhar")
    return JsonResponse({"recebido": novo})


def tempo_da_bola(video):
    """Horas que o servidor levaria para seguir a bola no lugar do navegador (perto de 1,5 s por quadro)."""
    try:
        info = json.loads((video.pasta / "bola_info.json").read_text())
        return math.ceil(info["quadros"] * 1.5 / 3600)
    except (OSError, ValueError, KeyError):
        return None


@login_required
def tela(request, pk):
    """Uma tela só, que muda conforme a situação do vídeo."""
    from .telas_pontos import listar, por_set
    video = meu_video(request, pk)
    if video.situacao == "enviando":
        return redirect("partida", video.partida_id)
    conferir = video.situacao == "mesa" or ("mesa" in request.GET and video.situacao in ("pronto", "erro", "cancelado") and not video.original_apagado)
    olhar = {}
    if conferir and video.tem("olhar.json"):
        olhar = json.loads((video.pasta / "olhar.json").read_text())
        if video.cantos:
            olhar["cantos"] = video.cantos
        olhar["meu_lado"] = video.meu_lado
        olhar["momentos"] = [{"t": t, "url": reverse("arquivo_video", args=[pk, f"momento-{n}"])} for n, t in enumerate(olhar.get("momentos", []))]
        olhar["jogos"] = [{**j, "url": reverse("arquivo_video", args=[pk, f"jogo-{n}" if n else "jogo"])} for n, j in enumerate(olhar.get("jogos", []))]
    lista = listar(video) if video.situacao == "pronto" and not olhar else []
    sets = por_set(video, lista)
    jogados = video.partida.sets.count()
    return render(request, "jogo/conferir_mesa.html" if olhar else "jogo/video.html", {
        "total_de_momentos": len(olhar.get("momentos", [])) + olhar.get("de_fora", 0), "jogo_em": "{}:{:02}".format(*divmod(int(olhar.get("jogo_em", 0)), 60)),
        "video": video, "partida": video.partida, "imagem": video.tem("resumo.png"), "capa": video.tem("previa.png"), "olhar": olhar, "jogados": jogados, "pontos": lista, "por_set": sets, "fora": [p for p in lista if not p["vale"] and not p["vale_dito"]], "qualidade": duvidas.qualidade(video, lista, sets) if lista else None, "movimento": duvidas.movimento(video) if lista else None,
        "faltam": sum(p["vale"] and not p["conferido"] for p in lista), "valem": any(p["vale"] for p in lista), "velho": video.situacao == "pronto" and bool(video.formato) and ficou_velho(video), "sets_vistos": sets_vistos(video), "antiga": not video.tem("pontos.json"), "inteiro": video.tem("fonte.mp4") and video.tem("clip.mp4"),
        "sai_em": video.criado + timedelta(days=settings.DIAS_DO_ORIGINAL) if lista and not video.original_apagado else None,
        "sets": range(1, video.partida.melhor_de + 1), "sets_do_video": range(1, max(video.partida.melhor_de, video.ate_set) + 1), "formatos": Video.FORMATOS, "ate_sugerido": video.ate_set if video.cantos else max(jogados, 1)})


@login_required
def estado(request, pk):
    from .analise import pede_bola
    v = meu_video(request, pk)
    frente = 0
    if v.situacao in ("fila", "olhar") and v.na_fila_desde:
        frente = Video.objects.filter(Q(situacao="rodando") | Q(situacao=v.situacao, na_fila_desde__lt=v.na_fila_desde)).count()
    try:
        agora = int((v.pasta / "agora.jpg").stat().st_mtime * 1000)
    except OSError:
        agora = None
    return JsonResponse({"situacao": v.situacao, "etapa": v.etapa, "feito": v.feito, "total": v.total, "agora": agora,
                         "aviso": v.aviso, "na_frente": frente, "pede_bola": pede_bola(v), "horas_da_bola": tempo_da_bola(v)})


def quatro_cantos(texto, largura, altura):
    """Confere o que veio da página: 4 pontos dentro da imagem (com folga) formando um quadrilátero sem cruzar."""
    try:
        cantos = [[round(float(x), 1), round(float(y), 1)] for x, y in json.loads(texto)]
    except (ValueError, TypeError):
        return None
    if len(cantos) != 4 or not all(math.isfinite(v) for c in cantos for v in c):
        return None
    if not all(-0.2 * largura <= x <= 1.2 * largura and -0.2 * altura <= y <= 1.2 * altura for x, y in cantos):
        return None
    giros = []
    for i in range(4):
        (ax, ay), (bx, by), (cx, cy) = cantos[i], cantos[(i + 1) % 4], cantos[(i + 2) % 4]
        giros.append((bx - ax) * (cy - by) - (by - ay) * (cx - bx))
    minimo = largura * altura * 1e-4
    return cantos if all(g > minimo for g in giros) or all(g < -minimo for g in giros) else None


def sets_vistos(video):
    """Até que set o vídeo parece ir, quando a imagem mostra mais trocas de lado do que os sets que a pessoa disse. Se ela marcou os sets à mão, vale a marca."""
    if video.situacao != "pronto" or not video.meu_lado or video.pontos.filter(vale=True, abre_set=True).exists():
        return None
    vistos = video.sets_pelas_trocas()
    return vistos if vistos and vistos > video.ate_set else None


def ler_sets(dados, partida):
    """Quais sets o vídeo mostra e o placar em que ele começa, como campos do vídeo. None se não fizer sentido."""
    try:
        do_set, ate_set = int(dados.get("do_set", 1)), int(dados.get("ate_set", 1))
        meus, dele = int(dados.get("comeca_meus") or 0), int(dados.get("comeca_dele") or 0)
    except ValueError:
        return None
    if not (1 <= do_set <= ate_set <= partida.melhor_de and 0 <= meus <= 99 and 0 <= dele <= 99):
        return None
    return {"do_set": do_set, "ate_set": ate_set, "comeca_meus": meus, "comeca_dele": dele}


@login_required
@require_POST
def confirmar_mesa(request, pk):
    """A pessoa conferiu a mesa e a rede e disse quem é ela. Só então começa a análise longa."""
    from achar_mesa import montar
    video = meu_video(request, pk)
    if video.situacao not in ("mesa", "pronto", "erro", "cancelado") or not video.tem("olhar.json") or video.original_apagado:
        return negar("Este vídeo não está esperando a mesa.", 409)
    info = json.loads((video.pasta / "olhar.json").read_text())
    cantos = quatro_cantos(request.POST.get("cantos", ""), info["largura"], info["altura"])
    if not cantos:
        return negar("Os 4 cantos precisam formar a mesa, sem cruzar as linhas.")
    ponta, formato = request.POST.get("ponta"), request.POST.get("formato", video.formato)
    if ponta not in ("0", "1"):
        return negar("Toque em quem é você no vídeo.")
    sets = ler_sets(request.POST, video.partida)
    if not sets or formato and formato not in dict(Video.FORMATOS):
        return negar("Confira os sets do vídeo.")
    # a ponta 0 é cantos[0]-cantos[1]; o lado 1 do rastrear.py é o que ele chama de perto ou esquerda
    p = montar(cantos, em_ordem=True)["pontos"]
    minha = cantos[:2] if ponta == "0" else cantos[2:]
    meio = lambda a, b: ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    lado = 1 if math.dist(meio(*minha), meio(p[0], p[3])) < math.dist(meio(*minha), meio(p[1], p[2])) else 2
    with transaction.atomic():                             # quem monta o vídeo só pode ver os pontos já contados com os sets e o lado novos
        por_na_fila(video, cantos=cantos, mesa_nova=cantos != video.cantos or video.mesa_nova, meu_lado=lado, formato=formato, **sets)
        contagem.recontar(meu_video(request, pk))
    return JsonResponse({"ok": True})


@login_required
@require_POST
def acao(request, pk):
    video, qual = meu_video(request, pk), request.POST.get("qual")
    if qual == "sets":                                     # só a conta muda: não precisa do vídeo nem de análise nova
        sets = ler_sets(request.POST, video.partida)
        if video.situacao != "pronto" or not sets:
            return negar("Confira os sets do vídeo." if video.situacao == "pronto" else "Isso não dá para fazer agora.", 400 if video.situacao == "pronto" else 409)
        with transaction.atomic():
            Video.objects.filter(pk=pk).update(**sets)
            contagem.recontar(meu_video(request, pk))
        return JsonResponse({"ok": True})
    if video.original_apagado:
        return negar("O vídeo inteiro já não está guardado: ficaram os pontos e os números.", 409)
    if video.sumiu and qual != "fechar_aviso":
        return negar("Os arquivos deste vídeo não estão mais no computador. Envie a gravação de novo.", 409)
    if qual == "cancelar" and video.situacao in ("fila", "bola", "olhar"):
        Video.objects.filter(pk=pk).update(situacao="cancelado", parar=video.situacao == "olhar")
    elif qual == "cancelar" and video.situacao == "rodando":
        Video.objects.filter(pk=pk).update(parar=True)
    elif qual == "fechar_aviso" and video.situacao in Video.ESPERAM_A_PESSOA:
        Video.objects.filter(pk=pk).update(aviso_fechado=True)
    elif qual == "continuar" and video.situacao in ("cancelado", "erro"):
        por_na_fila(video, situacao="fila" if video.cantos else "olhar")
    elif qual == "formato" and video.situacao == "pronto" and request.POST.get("formato") in dict(Video.FORMATOS):
        por_na_fila(video, formato=request.POST["formato"])
    elif qual == "refazer" and video.situacao == "pronto" and not video.tem("pontos.json"):
        for nome in ("bola.json", "bola_parcial.json", "bola.h264"):          # análise antiga: segue a bola de novo para separar os pontos
            (video.pasta / nome).unlink(missing_ok=True)
        for parte in video.pasta.glob("bola_parte_*.json"):
            parte.unlink(missing_ok=True)
        por_na_fila(video, bola_aqui=False)
    elif qual == "bola_aqui" and video.situacao in ("bola", "rodando") and not video.tem("bola.json"):
        Video.objects.filter(pk=pk).update(bola_aqui=True)
        if video.situacao == "bola":
            por_na_fila(video)
    else:
        return negar("Isso não dá para fazer agora.", 409)
    return JsonResponse({"ok": True})


@login_required
def apagar(request, pk):
    video = meu_video(request, pk)
    if request.method == "POST":
        partida = video.partida_id
        Video.objects.filter(pk=pk).update(parar=True)
        video.delete()
        return redirect("partida", partida)
    return render(request, "jogo/confirmar.html", {
        "titulo": "Apagar este vídeo?", "volta": "partida", "volta_pk": video.partida_id, "botao": "Apagar vídeo",
        "texto": f"O arquivo {video.nome} e tudo o que saiu dele somem de vez. O placar da partida fica."})


@login_required
def arquivo(request, pk, nome):
    video = meu_video(request, pk)
    momento = re.fullmatch(r"(momento|jogo)-(\d{1,2})", nome, re.ASCII)
    if momento:
        guardado, tipo = f"{momento[1]}_{int(momento[2])}.jpg", "image/jpeg"
    elif nome in TIPOS:
        guardado, tipo = TIPOS[nome]
    else:
        raise Http404
    baixar = {"pronto": "ai-table-tennis.mp4", "planilha": "estatisticas.csv", "resumo": "ai-table-tennis.png"}.get(nome) if "baixar" in request.GET else None
    return arquivos.enviar(request, video.pasta / guardado, tipo, baixar)
