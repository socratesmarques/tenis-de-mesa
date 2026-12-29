"""O que o navegador (bola.js) pede para seguir a bola na placa de vídeo de quem está usando.
O bola.js roda num Worker e não manda o código do formulário; no lugar dele, todo POST exige o cabeçalho
X-Rali, que outro site não consegue enviar, além da sessão da pessoa."""
import json
import os
import re
import uuid

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.csrf import csrf_exempt

import navegador
from app import conferir_bola, receber_bola

from . import arquivos
from .models import Video
from .trabalho import navegador_pronto, por_na_fila

ARQUIVOS = {"bola_info": ("bola_info.json", "application/json"), "bola_fundo": ("fundo.raw", "application/octet-stream"),
            "bola_video": ("bola.h264", "application/octet-stream")}
PROGRAMAS = ("bola.js", "placa.js")
DO_MODELO = {"modelo": navegador.MODELO, "pesos": navegador.PESOS, "prova": navegador.PROVA}


def pede_bola(video):
    """O navegador já pode (e deve) seguir a bola deste vídeo?"""
    return (video.situacao in ("rodando", "bola") and not video.bola_aqui and not video.parar
            and video.tem("bola.h264") and not video.tem("bola.json"))


def fixo(request, caminho, tipo, gzip=False):
    r = arquivos.enviar(request, settings.AQUI / caminho, tipo)
    r["Cache-Control"] = "no-cache" if caminho in PROGRAMAS else "private, max-age=2592000"
    if gzip:
        r["Content-Encoding"] = "gzip"
    return r


@login_required
def programa(request, nome):
    return fixo(request, nome, "text/javascript; charset=utf-8")


@login_required
def biblioteca(request, nome):
    if nome not in navegador.ORT_ARQUIVOS:
        raise Http404
    return fixo(request, os.path.join("ort", nome + ".gz"), "application/wasm" if nome.endswith("wasm") else "text/javascript", gzip=True)


# O que já foi seguido fica em partes, uma por arquivo, com os quadros no nome: bola_parte_0000300_0000600.json. Antes era um arquivo só, lido e
# escrito inteiro a cada 300 quadros, e numa partida longa cada vez custava mais. Se ele existir (vídeo começado antes), é o começo da corrente.
PARTE = re.compile(r"bola_parte_(\d{7})_(\d{7})\.json")


def ler_json(caminho):
    try:
        return json.loads(caminho.read_text())
    except (OSError, ValueError):
        return None


def partes(video, feito):
    """Os arquivos que continuam um no outro a partir do quadro `feito`: [(até onde, arquivo)]."""
    achadas, corrente = {}, []
    for nome in os.listdir(video.pasta):
        if m := PARTE.fullmatch(nome):
            achadas[int(m[1])] = int(m[2]), video.pasta / nome
    while feito in achadas and achadas[feito][0] > feito:
        corrente.append(achadas.pop(feito))
        feito = corrente[-1][0]
    return corrente


def ler_parcial(video):
    """Tudo o que já foi seguido, sem buraco. Uma parte que não abre (faltou luz no meio) sai, e a bola é seguida de novo dali em diante."""
    tudo = ler_json(video.pasta / "bola_parcial.json") or {"feito": 0, "posicoes": {}}
    tudo.setdefault("candidatas", {})
    corrente = partes(video, tudo["feito"])
    for n, (feito, arquivo) in enumerate(corrente):
        parte = ler_json(arquivo)
        if parte is None:
            for _, resto in corrente[n:]:                  # as de depois também: senão a corrente se emendaria sozinha e a página perderia a conta
                resto.unlink(missing_ok=True)
            break
        tudo["posicoes"].update(parte["posicoes"])
        tudo["candidatas"].update(parte["candidatas"])
        tudo["feito"] = feito
    return tudo


def ate_onde(video):
    """O quadro em que a próxima parte precisa começar, sem ler as partes: o nome delas já diz."""
    velho = video.tem("bola_parcial.json") and ler_json(video.pasta / "bola_parcial.json")
    comeco = velho["feito"] if velho else 0
    corrente = partes(video, comeco)
    return corrente[-1][0] if corrente else comeco


def guardar_parcial(video, corpo):
    """Junta mais um trecho ao que já foi seguido. Só aceita a continuação exata, com números que fazem sentido."""
    try:
        info, novo = json.loads((video.pasta / "bola_info.json").read_text()), json.loads(corpo)
        de, feito = novo["de"], novo["feito"]
        if type(de) is not int or type(feito) is not int or not 0 <= de < feito <= info["quadros"]:
            return False
        posicoes, candidatas = conferir_bola(info, novo, de, feito)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return False
    escrita = video.pasta / f"bola_parte.{uuid.uuid4().hex}.part"
    try:
        escrita.write_text(json.dumps({"posicoes": posicoes, "candidatas": candidatas}))
        with transaction.atomic():                         # duas janelas ao mesmo tempo: só uma acha o lugar vago
            if de != ate_onde(video):
                return False
            escrita.replace(video.pasta / f"bola_parte_{de:07}_{feito:07}.json")
    finally:
        escrita.unlink(missing_ok=True)
    return True


@csrf_exempt
@login_required
def dados(request, rota):
    if request.method == "GET" and rota in DO_MODELO:
        if not navegador_pronto():
            raise Http404
        return fixo(request, DO_MODELO[rota], "application/octet-stream")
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
