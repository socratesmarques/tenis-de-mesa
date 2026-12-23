"""O que o navegador (bola.js) pede para seguir a bola na placa de vídeo de quem está usando.
O bola.js roda num Worker e não manda o código do formulário; no lugar dele, todo POST exige o cabeçalho
X-Rali, que outro site não consegue enviar, além da sessão da pessoa."""
import json
import os
import re

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt

import navegador
from app import receber_bola

from . import arquivos
from .models import Video
from .trabalho import navegador_pronto, por_na_fila

ARQUIVOS = {"bola_info": ("bola_info.json", "application/json"), "bola_fundo": ("fundo.raw", "application/octet-stream"),
            "bola_video": ("bola.h264", "application/octet-stream")}


def pede_bola(video):
    """O navegador já pode (e deve) seguir a bola deste vídeo?"""
    return (video.situacao in ("rodando", "bola") and not video.bola_aqui and not video.parar
            and video.tem("bola.h264") and not video.tem("bola.json"))


def fixo(request, caminho, tipo, gzip=False):
    r = arquivos.enviar(request, settings.AQUI / caminho, tipo)
    r["Cache-Control"] = "no-cache" if str(caminho).endswith("bola.js") else "private, max-age=2592000"
    if gzip:
        r["Content-Encoding"] = "gzip"
    return r


@login_required
def programa(request):
    return fixo(request, "bola.js", "text/javascript; charset=utf-8")


@login_required
def biblioteca(request, nome):
    if nome not in navegador.ORT_ARQUIVOS:
        raise Http404
    return fixo(request, os.path.join("ort", nome + ".gz"), "application/wasm" if nome.endswith("wasm") else "text/javascript", gzip=True)


def ler_parcial(video):
    try:
        return json.loads((video.pasta / "bola_parcial.json").read_text())
    except (OSError, ValueError):
        return {"feito": 0, "posicoes": {}}


def guardar_parcial(video, corpo):
    """Junta mais um trecho ao que já foi seguido. Só aceita a continuação exata, com números que fazem sentido."""
    antes = ler_parcial(video)
    try:
        info, novo = json.loads((video.pasta / "bola_info.json").read_text()), json.loads(corpo)
        de, feito = novo["de"], novo["feito"]
        if type(de) is not int or type(feito) is not int or de != antes["feito"] or not de < feito <= info["quadros"]:
            return False
        for quadro, (x, y) in novo["posicoes"].items():
            x, y = float(x), float(y)
            if not (re.fullmatch(r"\d{1,7}", quadro) and de <= int(quadro) < feito and 0 <= x <= info["largura"] and 0 <= y <= info["altura"]):
                return False
            antes["posicoes"][quadro] = [x, y]
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return False
    parte = video.pasta / "bola_parcial.part"
    parte.write_text(json.dumps({"feito": feito, "posicoes": antes["posicoes"]}))
    parte.replace(video.pasta / "bola_parcial.json")
    return True


@csrf_exempt
@login_required
def dados(request, rota):
    if request.method == "GET" and rota in ("modelo", "prova"):
        if not navegador_pronto():
            raise Http404
        return fixo(request, navegador.MODELO if rota == "modelo" else navegador.PROVA, "application/octet-stream")
    try:
        video = get_object_or_404(Video, pk=request.GET.get("id", ""), partida__dono=request.user)
    except (ValueError, ValidationError):
        raise Http404 from None
    if request.method == "GET":
        if rota == "bola_parcial":
            return JsonResponse(ler_parcial(video))
        if rota in ARQUIVOS:
            return arquivos.enviar(request, video.pasta / ARQUIVOS[rota][0], ARQUIVOS[rota][1])
        raise Http404
    if request.method != "POST" or rota not in ("bola", "bola_parcial"):
        raise Http404
    if request.headers.get("X-Rali") != "1":
        return JsonResponse({"erro": "Acesso negado."}, status=403)
    if not pede_bola(video):
        return JsonResponse({"erro": "A bola deste vídeo já foi seguida."}, status=409)
    tamanho = int(request.headers.get("Content-Length") or 0)
    if not 0 < tamanho <= 64 << 20:
        return JsonResponse({"erro": "Posições inválidas."}, status=400)
    corpo = request.read(tamanho)
    if rota == "bola_parcial":
        ok = guardar_parcial(video, corpo)
        return JsonResponse({"ok": ok}, status=200 if ok else 409)
    if not receber_bola({"pasta": str(video.pasta)}, corpo):
        return JsonResponse({"erro": "Posições inválidas."}, status=400)
    if Video.objects.filter(pk=video.pk, situacao="bola").exists():
        por_na_fila(video)
    return JsonResponse({"ok": True})
