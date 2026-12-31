"""Do pontos.json ao banco: guarda cada ponto sem perder o que a pessoa já conferiu, e descobre o set e o lado em que ela estava."""
import json

from django.db import transaction

from . import lados
from .models import Ponto


DA_ANALISE = ["saca", "perdeu", "como_visto", "certeza", "trocado", "golpes", "quiques"]


def guardar(video):
    """Traz os pontos que a análise achou. Se ela rodou de novo, o ponto do mesmo momento mantém o que a pessoa disse."""
    try:
        achado = json.loads((video.pasta / "pontos.json").read_text())
    except (OSError, ValueError):                      # análise feita sem as manchas da bola: não há pontos separados
        return recontar(video)
    fps, livres = achado["fps"], [p for p in video.pontos.all() if p.descarte not in Ponto.TROCADOS]
    s = lambda quadro: round(quadro / fps, 3)
    with transaction.atomic():
        trechos = sorted([*achado["pontos"], *achado.get("descartados", [])], key=lambda a: a["ini"])
        marcados = [p for p in livres if p.a_mao]          # a pessoa disse onde começam e acabam: a análise só os preenche
        for p in marcados:
            livres.remove(p)
            preencher(p, trechos, s)
        for a in trechos:
            ini, fim = s(a["ini"]), s(a["fim"])
            junto = lambda p: (min(fim, p.fim) - max(ini, p.ini)) / max(0.1, min(fim - ini, p.fim - p.ini))
            p = max(livres, key=junto, default=None)
            if p and junto(p) > 0.5:
                livres.remove(p)
            elif any(junto(m) > 0.5 for m in marcados):    # já faz parte de um ponto que a pessoa marcou, uniu ou dividiu
                continue
            else:
                p = Ponto(video=video)
            if p.pk and abs(p.ini - ini) + abs(p.fim - fim) > 0.2:             # o recorte antigo já não serve
                p.clipe.unlink(missing_ok=True)
            p.ini, p.fim = ini, fim
            p.descarte = a.get("descarte", "")
            campos = [*DA_ANALISE, "ini", "fim", "descarte"]
            if not p.mexido:
                p.vale = not p.descarte
                campos.append("vale")
            p.saca, p.perdeu, p.como_visto, p.certeza, p.trocado = a["saca"], a["perdeu"], a["como"] or "", a["certeza"], a.get("trocado")
            p.golpes = [[s(f), lado] for f, lado in a["batidas"]]
            p.quiques = [{"t": s(q["quadro"]), "lado": q["lado"], "u": q["u"], "v": q["v"], "visto": q["visto"]} for q in a["quiques"]]
            p.save(update_fields=campos if p.pk else None)     # só o que é da análise: a pessoa pode estar respondendo neste instante
        for p in livres:                               # sumiu na análise nova: só fica se a pessoa mexeu nele
            if not p.mexido:
                p.clipe.unlink(missing_ok=True)
                p.capa.unlink(missing_ok=True)
                p.delete()
    recontar(video)


def preencher(p, trechos, s):
    """Um ponto marcado, unido ou dividido pela pessoa recebe o que a análise viu dentro dele: o saque do trecho que começa ali, o fim do que
    acaba ali. O começo, o fim e o que ela disse não mudam."""
    dentro = [a for a in trechos if min(p.fim, s(a["fim"])) - max(p.ini, s(a["ini"])) > 0]
    cabe = lambda t: p.ini - 0.5 <= t <= p.fim + 0.5
    p.golpes = [[s(f), lado] for a in dentro for f, lado in a["batidas"] if cabe(s(f))]
    p.quiques = [{"t": s(q["quadro"]), "lado": q["lado"], "u": q["u"], "v": q["v"], "visto": q["visto"]} for a in dentro for q in a["quiques"] if cabe(s(q["quadro"]))]
    comeca, acaba = [a for a in dentro if abs(s(a["ini"]) - p.ini) <= 1.5], [a for a in dentro if abs(s(a["fim"]) - p.fim) <= 1.5]
    p.saca = comeca[0]["saca"] if comeca else None
    p.trocado = next((a["trocado"] for a in dentro if a.get("trocado") is not None), None)
    p.perdeu, p.como_visto, p.certeza = (acaba[-1]["perdeu"], acaba[-1]["como"] or "", acaba[-1]["certeza"]) if acaba else (None, "", 0)
    p.save(update_fields=DA_ANALISE)


def acabou_o_set(numero, meus, dele, jogados):
    """Pelo placar que a pessoa informou; sem ele, pela regra dos 11 com 2 de vantagem."""
    if numero in jogados:
        return meus + dele >= jogados[numero]
    return max(meus, dele) >= 11 and abs(meus - dele) >= 2


def recontar(video):
    """Em que set foi cada ponto e de que lado da mesa a pessoa estava. Roda de novo a cada conferência."""
    if not video.meu_lado:
        return
    partida, pontos = video.partida, list(video.pontos.filter(vale=True))
    antes = [(p.do_set, p.meu_lado) for p in pontos]
    ultimo = max(partida.melhor_de, video.ate_set)     # se o vídeo diz ter um set que a partida não tem, avisa (sobra_de_sets) mas não mistura os sets
    jogados = {j.numero: j.meus + j.dele for j in partida.sets.all() if j.meus + j.dele}
    a_mao = any(p.abre_set for p in pontos)            # se a pessoa marcou algum começo de set, valem só as marcas dela
    comeco = (video.do_set, video.comeca_meus, video.comeca_dele)
    numero, meus, dele, sets = *comeco, [[]]
    vistas = trocas_vistas(pontos)
    for n, p in enumerate(pontos):
        if p.abre_set if a_mao else numero < video.ate_set and (n and vistas[n] != vistas[n - 1] if vistas else acabou_o_set(numero, meus, dele, jogados)):
            numero, meus, dele = numero + 1, 0, 0
            sets.append([])
        p.do_set, p.meu_lado = min(numero, ultimo), lados.meu_lado(video.meu_lado, comeco, (numero, meus, dele), partida.melhor_de) - 1
        if vistas:                                     # de que lado cada um está a imagem mostrou: não depende do placar
            p.meu_lado = (video.meu_lado - 1) ^ vistas[n]
        sets[-1].append((p, meus, dele))
        meus, dele = meus + (p.ganhou is True), dele + (p.ganhou is False)
    if numero == partida.melhor_de and not vistas:
        troca_do_ultimo_set(sets[-1])
    if mudaram := [p for p, a in zip(pontos, antes) if (p.do_set, p.meu_lado) != a]:
        Ponto.objects.bulk_update(mudaram, ["do_set", "meu_lado"])


def trocas_vistas(pontos):
    """[0, 0, 1, ...]: os dois já trocaram de lado em cada ponto? Um ponto marcado à mão fica como o anterior. None se a imagem não mostrou."""
    if not any(p.trocado is not None for p in pontos) or any(p.trocado is None and not p.a_mao for p in pontos):
        return None
    vistas, agora = [], int(next(p.trocado for p in pontos if p.trocado is not None))
    for p in pontos:
        agora = agora if p.trocado is None else int(p.trocado)
        vistas.append(agora)
    return vistas


def recontar_partida(partida):
    """O placar ou o número de sets mudou: conta de novo todos os vídeos dela."""
    for video in partida.videos.all():
        video.partida = partida
        recontar(video)


def vez(n):
    """0 se o ponto n do set (a partir de 0) é de quem abriu sacando; 1 se é do outro."""
    return (n // 2 if n < 20 else n) % 2


def combina(p, lado0, sacador, trocou):
    """Quem sacou neste ponto é quem se esperava? `sacador`: o lado em que ele estava antes da troca. O que a pessoa disse não depende do lado."""
    if p.saque_dito:
        return p.saquei is not None and (lado0 if p.saquei else 1 - lado0) == sacador
    return p.saca is not None and p.saca == (sacador + trocou) % 2


def troca_do_ultimo_set(jogados):
    """No set decisivo troca-se de lado quando alguém faz 5 pontos. Enquanto há pontos sem conferir o placar é incerto, mas
    a ordem do saque denuncia a troca: dali em diante quem saca aparece do lado contrário ao esperado."""
    if not jogados or all(p.conferido for p, *_ in jogados):
        return
    n0 = jogados[0][1] + jogados[0][2]
    if max(jogados[0][1:]) >= 5:                       # o vídeo já começa depois da troca
        return
    lado0, pelo_placar = jogados[0][0].meu_lado, next((i for i, (_, m, d) in enumerate(jogados) if max(m, d) >= 5), len(jogados))
    melhor = None
    for troca in range(max(0, 5 - n0), min(len(jogados), 9 - n0) + 1):
        for abriu in (0, 1):
            certos = sum(combina(p, lado0, (abriu + vez(n0 + i)) % 2, i >= troca) for i, (p, *_) in enumerate(jogados))
            nota = (certos, -abs(troca - pelo_placar))
            if melhor is None or nota > melhor[0]:
                melhor = nota, troca
    if melhor:
        for i, (p, *_) in enumerate(jogados):
            p.meu_lado = lado0 if i < melhor[1] else 1 - lado0
