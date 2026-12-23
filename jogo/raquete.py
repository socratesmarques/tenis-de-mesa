"""A raquete de cada pessoa: a página do montador dentro do site e o que ela guarda. O programa em si fica em montador/; aqui só entram os nomes
do catálogo, para conferir o que chega e mostrar no perfil."""
import json
import re
from functools import lru_cache
from pathlib import Path

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from .models import Perfil

DADOS = Path(__file__).resolve().parent.parent / "montador" / "src" / "dados"


@lru_cache(1)
def catalogo():
    """({código: nome da madeira}, {código: (nome da borracha, os nomes das espessuras)})"""
    ler = lambda nome: json.loads((DADOS / f"{nome}.json").read_text(encoding="utf-8"))
    madeiras = {m["id"]: m["nome"] for m in ler("madeiras")} | {m["id"]: f"Madeira {m['nome']}" for m in ler("classes")}
    return madeiras, {b["id"]: (b["nome"], [e["rotulo"] for e in b["espessuras"]["valor"]]) for b in ler("borrachas")}


def limpar(dados):
    """Só o que o montador entende, ou None: peças que existem no catálogo, as duas borrachas com a esponja e a cor."""
    madeiras, borrachas = catalogo()
    try:
        m, cor = dados["montagem"], dados["cor"]
        lados = {lado: {"borracha": m[lado]["borracha"], "esponja": m[lado]["esponja"]} for lado in ("fh", "bh")}
        certo = m["madeira"] in madeiras and re.fullmatch(r"#[0-9a-f]{6}", cor) and all(
            type(x["esponja"]) is int and 0 <= x["esponja"] < len(borrachas[x["borracha"]][1]) for x in lados.values())
    except (KeyError, TypeError):
        return None
    return {"montagem": {"madeira": m["madeira"], **lados}, "cor": cor} if certo else None


def por_extenso(guardada):
    """[(peça, nome)] para o perfil, ou [] se não há raquete guardada ou se uma peça dela saiu do catálogo."""
    guardada = limpar(guardada)
    if not guardada:
        return []
    madeiras, borrachas = catalogo()
    m = guardada["montagem"]
    borracha = lambda x: f"{borrachas[x['borracha']][0]}, {borrachas[x['borracha']][1][x['esponja']].lower()}"
    return [("Madeira", madeiras[m["madeira"]]), ("Forehand", borracha(m["fh"])), ("Backhand", borracha(m["bh"]))]


@login_required
def ver(request):
    p = request.user.perfil
    return render(request, "jogo/raquete.html", {"dados": {"guardada": limpar(p.raquete), "estilo": p.estilo, "nivel": p.nivel, "caneta": p.empunhadura == "caneta"}})


@login_required
@require_POST
def guardar(request):
    try:
        nova = limpar(json.loads(request.body))
    except ValueError:
        nova = None
    if not nova:
        return JsonResponse({"erro": "Raquete que o montador não conhece."}, status=400)
    Perfil.objects.filter(conta=request.user).update(raquete=nova)          # só este campo: o resto do perfil pode estar aberto em outra aba
    return JsonResponse({"guardada": True})
