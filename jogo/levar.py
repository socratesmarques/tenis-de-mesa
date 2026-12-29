"""Baixar os meus dados: tudo o que a pessoa escreveu ou que a análise tirou dos vídeos dela, num arquivo .zip que ela pode guardar ou levar
para outro lugar. Os vídeos ficam de fora, porque são grandes demais: cada um já se baixa na página dele."""
import csv
import io
import json
import zipfile

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.serializers.json import DjangoJSONEncoder
from django.http import HttpResponse
from django.utils import timezone

from . import mapa, raquete
from .models import Partida, Ponto, Treino, Video

SIM_OU_NAO = {True: "sim", False: "não", None: ""}
LEIA = """Os seus dados no AI Table Tennis, em {quando}

dados.json      tudo, para programas lerem: conta, perfil, adversários, partidas, vídeos, pontos e treinos
partidas.csv    uma linha por partida, abre no Excel
pontos.csv      uma linha por ponto, abre no Excel
foto.jpg        a sua foto, se você pôs uma

Os vídeos não vêm aqui porque são grandes. Baixe cada um na página dele.
Do adversário ligado à conta dele só vem o que você escreveu: o perfil é dele.
"""


def campos(objeto, *fora):
    """O que o banco guarda deste registro, sem o que só serve por dentro."""
    return {c.name: getattr(objeto, c.attname) for c in objeto._meta.concrete_fields if c.name not in fora}


def juntar(conta):
    """Tudo o que é da pessoa, em listas e dicionários."""
    partidas, videos = [], {}
    for v in Video.objects.filter(partida__dono=conta):
        videos.setdefault(v.partida_id, []).append({**campos(v, "partida", "parar", "aviso_fechado", "mesa_nova", "bola_aqui", "chave_envio", "na_fila_desde", "etapa", "feito", "total"), "pontos": []})
    por_video = {v["id"]: v for lista in videos.values() for v in lista}
    for p in Ponto.objects.filter(video__partida__dono=conta):
        por_video[p.video_id]["pontos"].append(campos(p, "id", "video"))
    for p in Partida.objects.filter(dono=conta).select_related("adversario").prefetch_related("sets"):
        partidas.append({**campos(p, "id", "dono", "adversario"), "adversario": p.adversario.nome, "resultado": p.resultado,
                         "sets": [{"numero": s.numero, "meus": s.meus, "dele": s.dele} for s in p.sets.all()], "videos": videos.get(p.pk, [])})
    adversarios = [{**campos(a, "id", "dono"), "vinculo": campos(a.vinculo, "id", "adversario", "para") if hasattr(a, "vinculo") else None}
                   for a in conta.adversarios.select_related("vinculo")]
    return {"baixado_em": timezone.now(), "conta": {"email": conta.email, "criada": conta.date_joined},
            "consentimentos": [campos(c, "id", "conta") for c in conta.consentimentos.order_by("quando")],
            "perfil": {**campos(conta.perfil, "id", "conta", "foto"), "raquete_por_extenso": dict(raquete.por_extenso(conta.perfil.raquete))},
            "convites": [campos(c, "id", "codigo", "criado_por", "usado_por") for c in conta.convites.order_by("criado")],
            "adversarios": adversarios, "partidas": partidas, "treinos": [campos(t, "id", "dono") for t in Treino.objects.filter(dono=conta)]}


def planilha(cabecalho, linhas):
    """No formato que o Excel em português abre com dois cliques. Nome que começa como fórmula vai como texto: a planilha não pode executá-lo."""
    texto = io.StringIO()
    w = csv.writer(texto, delimiter=";")
    w.writerow(cabecalho)
    w.writerows([f"'{x}" if isinstance(x, str) and x[:1] in ("=", "+", "-", "@") else "" if x is None else x for x in linha] for linha in linhas)
    return "\ufeff" + texto.getvalue()


def das_partidas(conta):
    for p in Partida.objects.filter(dono=conta).select_related("adversario").prefetch_related("sets").order_by("data", "criada"):
        meus, dele = p.placar
        yield [f"{p.data:%d/%m/%Y}", p.adversario.nome, p.local, p.melhor_de, {"vitoria": "vitória"}.get(p.resultado, p.resultado), meus, dele, " ".join(f"{s.meus}/{s.dele}" for s in p.sets.all())]


def dos_pontos(conta):
    como = dict(Ponto.COMO)
    for pontos in reversed(mapa.por_video(mapa.buscar(conta))):          # dos mais antigos para os mais novos, como nas partidas
        for p, meus, dele in mapa.com_placar(pontos):
            lugar, jogo = p.caiu, p.video.partida
            fundura, ala = mapa.zona(lugar) if lugar else ("", "")
            yield [f"{jogo.data:%d/%m/%Y}", jogo.adversario.nome, p.do_set, meus, dele, SIM_OU_NAO[p.saquei], SIM_OU_NAO[p.ganhou], como.get(p.terminou, ""), SIM_OU_NAO[p.conferido],
                   mapa.golpes(p), fundura.replace("media", "média"), ala, SIM_OU_NAO[bool(p.saque_dito)]]


@login_required
def baixar(request):
    conta, saida, agora = request.user, io.BytesIO(), timezone.localtime()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("LEIA-ME.txt", LEIA.format(quando=f"{agora:%d/%m/%Y, %H:%M}"))
        z.writestr("dados.json", json.dumps(juntar(conta), cls=DjangoJSONEncoder, ensure_ascii=False, indent=1))
        z.writestr("partidas.csv", planilha(["data", "adversário", "local", "melhor de", "resultado", "meus sets", "sets dele", "parciais"], das_partidas(conta)))
        z.writestr("pontos.csv", planilha(["data", "adversário", "set", "meus pontos antes", "pontos dele antes", "eu saquei", "eu ganhei", "como terminou", "conferido por mim",
                                           "golpes depois do saque", "onde caiu", "lado em que caiu", "saque corrigido por mim"], dos_pontos(conta)))
        foto = settings.FOTOS / conta.perfil.foto if conta.perfil.foto else None
        if foto and foto.is_file():
            z.write(foto, "foto.jpg")
    r = HttpResponse(saida.getvalue(), content_type="application/zip")
    r["Content-Disposition"] = f'attachment; filename="ai-table-tennis-{agora:%Y-%m-%d}.zip"'
    r["Cache-Control"] = "private, no-store"
    return r
