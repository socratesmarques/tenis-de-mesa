"""O que ainda merece o olho da pessoa, e por quê. Cada dúvida nasce de algo que se viu: a ordem dos saques, o placar informado, a troca de lado, a
certeza do palpite. Nada aqui muda um ponto: as sugestões só valem quando a pessoa toca nelas."""
import json

import regras

from . import mapa
from .contagem import trocas_vistas

INSEGURO = 0.5                                             # palpite com certeza abaixo disso é "baixa confiança"
COLADOS, PARADA = 1.2, 2.5                                 # segundos: entre dois trechos do mesmo rali; sem toque nenhum no meio de um trecho
SUSPEITO = 2                                               # soma dos pesos a partir da qual o ponto entra na revisão
FORA = {"devolvida": "Parece só a bola devolvida a quem ia sacar.", "quicada": "Parece a bola quicada na mão, antes do saque.",
        "repetido": "É o mesmo rali do trecho seguinte: o vídeo mostra duas vezes."}


def decidido(p):
    """A pessoa já disse, de algum jeito, que isto foi um ponto?"""
    return p.vale_dito or p.a_mao or p.saque_dito in ("eu", "ele")


def ordem(video, pontos):
    """A leitura de cada ponto pelas regras do saque (regras.py), ou None se a ordem não bate o bastante para servir de prova."""
    vistas = trocas_vistas(pontos) or [None] * len(pontos)
    como_visto = [{"saca": p.sacou, "trocado": t, "batidas": p.golpes, "quiques": p.quiques, "certo": p.conferido or decidido(p), "saque_certo": p.saque_dito in ("eu", "ele")}
                  for p, t in zip(pontos, vistas)]
    leitura = regras.ler(como_visto, video.comeca_meus + video.comeca_dele)
    parte, quantos = regras.confianca(como_visto, leitura)
    if parte < regras.CONFIAVEL or quantos < regras.MINIMO:
        return None
    return [{**l, "fui_eu": None if p.meu_lado is None else (l["esperado"] ^ bool(t)) == p.meu_lado, "poucos": regras.poucos_toques(c)} for p, t, c, l in zip(pontos, vistas, como_visto, leitura)]


def parada(p):
    """O maior tempo, dentro do trecho, sem a bola ser batida nem quicar: (segundos, quando ele começa)."""
    toques = sorted([t for t, _ in p.golpes] + [q["t"] for q in p.quiques])
    return max(((b - a, a) for a, b in zip(toques, toques[1:])), default=(0, 0))


def motivos(video, todos):
    """{id: [{"tipo": "confianca", "deteccao" ou "placar", "texto", "peso", "sugestao"}]}, do que pesa mais ao que pesa menos. `todos`: os pontos do
    vídeo, em ordem. No que a pessoa já conferiu só ficam as divergências com o placar, que podem vir de outro ponto."""
    nome, saida = video.partida.adversario.nome_atual, {p.pk: [] for p in todos}
    pontos, melhor_de = [p for p in todos if p.vale], video.partida.melhor_de
    informado = {s.numero: (s.meus, s.dele) for s in video.partida.sets.all() if s.meus + s.dele}
    leitura, vistas = ordem(video, pontos), trocas_vistas(pontos)

    def pesa(p, tipo, peso, texto, rotulo="", **sugestao):
        if tipo == "placar" or not p.conferido:
            saida[p.pk].append({"tipo": tipo, "peso": peso, "texto": texto, "sugestao": {"rotulo": rotulo, **sugestao} if rotulo else None})

    for p in todos:
        if not p.vale and not p.vale_dito and p.descarte in FORA:
            pesa(p, "deteccao", 1, FORA[p.descarte], "Não foi ponto mesmo", campos={"vale": 0})
    acabou, com_placar = False, mapa.com_placar(pontos)
    for n, (p, meus, dele) in enumerate(com_placar):
        antes = pontos[n - 1] if n else None
        if p.palpite is None:
            pesa(p, "confianca", 3, "A imagem não deixou ver quem ganhou.")
        elif p.certeza < INSEGURO:
            pesa(p, "confianca", 2, "O palpite de quem ganhou é fraco.")
        if p.saquei is None and not p.saque_dito:
            pesa(p, "confianca", 1, "A imagem não mostrou quem sacou.")
        if antes and p.ini - antes.fim < COLADOS and not (p.a_mao and antes.a_mao):
            pesa(p, "deteccao", 5, "Começa logo depois do anterior: pode ser o mesmo rali.", "Unir com o anterior", acao="unir", de=antes.pk)
        dura, de = parada(p)
        if dura > PARADA and not p.a_mao:
            pesa(p, "deteccao", 3, f"A bola some por {dura:.0f} segundos no meio: podem ser dois pontos.", "Dividir na parada", acao="dividir", t=round(de + dura / 2, 2))
        if leitura:
            l = leitura[n]
            quem = "você" if l["fui_eu"] else nome
            if not l["ponto"] and not decidido(p):
                pesa(p, "deteccao", 6, "Pela ordem dos saques, sobra um ponto aqui.", "Não foi ponto", campos={"vale": 0})
            elif l["poucos"] and l["folga"] < 1 and not decidido(p):
                pesa(p, "deteccao", 4, "Teve poucos toques: pode ser só a bola devolvida a quem ia sacar.", "Não foi ponto", campos={"vale": 0})
            if l["ponto"] and l["fui_eu"] is not None and p.saquei is not None and p.saquei != l["fui_eu"]:
                pesa(p, "placar", 3, f"Pela ordem dos saques, era a vez de {quem} sacar.", *([] if p.saque_dito else [f"Foi {quem} quem sacou"]), campos={"saque_dito": "eu" if l["fui_eu"] else "ele"})
            if l["ponto"] and l["faltaram"]:
                pesa(p, "placar", 3, "Pela ordem dos saques, " + ("falta um ponto" if l["faltaram"] == 1 else f"faltam {l['faltaram']} pontos") + " antes deste.")
        certo, virou = informado.get(p.do_set), antes is not None and antes.do_set != p.do_set
        if virou or n == 0:
            acabou = False
        if not certo and not acabou and max(meus, dele) >= 11 and abs(meus - dele) >= 2:
            acabou = True
            pesa(p, "placar", 4, f"O set já teria acabado em {meus} a {dele}.", *([] if p.abre_set else ["Um set novo começa aqui"]), campos={"abre_set": 1})
        if vistas and antes:
            trocou = vistas[n] != vistas[n - 1]
            if virou and not trocou:
                pesa(p, "placar", 3, "Um set começa aqui, mas a imagem não mostrou a troca de lado.")
            elif trocou and not virou and p.do_set < melhor_de:
                pesa(p, "placar", 4, "Vocês trocaram de lado aqui, mas o set continua o mesmo.", "Um set novo começa aqui", campos={"abre_set": 1})
            elif trocou and not virou and max(meus, dele) != 5:
                pesa(p, "placar", 3, f"Vocês trocaram de lado com {meus} a {dele}. No último set a troca é aos 5: pode {'faltar' if max(meus, dele) < 5 else 'sobrar'} ponto antes.")
    for numero, certo in informado.items():                # um vídeo parcial tem pontos a menos, nunca a mais: o que passa do placar é erro em algum lugar
        for ganhou, limite, ja in zip((True, False), certo, (video.comeca_meus, video.comeca_dele)):
            deste = [p for p in pontos if p.do_set == numero and p.ganhou is ganhou]
            sobra = len(deste) + ja * (numero == video.do_set) - limite
            if sobra > 0:
                a_mais = f"{sobra} ponto{'s' * (sobra > 1)} {'seu' if ganhou else 'de ' + nome}{'s' * (sobra > 1 and ganhou)} a mais"
                for p in sorted((p for p in deste if not p.conferido), key=lambda p: p.certeza)[:2 * sobra]:
                    pesa(p, "placar", 3, f"O set {numero} tem {a_mais} do que o placar informado, e este é um dos menos certos.")
    return {pk: sorted(lista, key=lambda m: -m["peso"]) for pk, lista in saida.items()}


def suspeito(p, lista):
    """Entra na fila da revisão? Depois que a pessoa responde, sai: o que ela disse não é mais dúvida."""
    return not (p.conferido if p.vale else p.vale_dito) and sum(m["peso"] for m in lista) >= SUSPEITO


def cobertura(video):
    """Em que parte dos quadros dos pontos a bola tem lugar, de 0 a 1. Fica guardada em medidas: o pontos.json é grande demais para abrir toda vez."""
    if "cobertura" not in video.medidas:
        try:
            achado = json.loads((video.pasta / "pontos.json").read_text())
            quadros = [k for p in achado["pontos"] for k in range(p["ini"], p["fim"] + 1)]
            parte = round(sum(str(k) in achado["posicoes"] for k in quadros) / len(quadros), 3) if quadros else None
        except (OSError, ValueError, KeyError, TypeError):
            return None
        video.medidas = {**video.medidas, "cobertura": parte}
        type(video).objects.filter(pk=video.pk).update(medidas=video.medidas)
    return video.medidas["cobertura"]


def por_extenso(segundos):
    m, s = divmod(round(segundos), 60)
    h, m = divmod(m, 60)
    return f"{h} h {m} min" if h else f"{m} min {s} s" if m else f"{s} s"


def movimento(video):
    """O que o movimento.py mediu, com a pessoa primeiro. None se não há, ou se eles podem ter trocado de lado sem a imagem mostrar."""
    try:
        achado = json.loads((video.pasta / "movimento.json").read_text())
        dois = [{**dict.fromkeys(("distancia", "lateral", "saiu", "voltou", "tempo_de_volta")), **j, "presenca": round(100 * j["presenca"])} for j in achado["jogadores"]]
        um_lado_so = achado["trocas_vistas"] or video.do_set == video.ate_set < video.partida.melhor_de
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not video.meu_lado or not um_lado_so or not any(j["distancia"] for j in dois):
        return None
    for j, postura in zip(dois, achado.get("postura") or (None, None)):
        j["postura"] = postura
    eu = video.meu_lado - 1
    dois[eu]["nome"], dois[1 - eu]["nome"] = "Você", video.partida.adversario.nome_atual
    return [dois[eu], dois[1 - eu]]


def qualidade(video, lista, sets):
    """Os números do painel. O que é estimativa da análise vem separado do que a pessoa conferiu: só o segundo prova acerto. `lista`: telas_pontos.listar."""
    todos = [p for p in video.pontos.all() if p.descarte not in p.TROCADOS]
    for p in todos:
        p.video = video
    valem = [p for p in todos if p.vale]
    achados = [p for p in todos if not p.a_mao]
    conta = lambda pares: {"certos": sum(a == b for a, b in pares), "total": len(pares)}
    decididos = [p for p in achados if p.conferido or p.vale_dito]
    acertos = [{"nome": nome, **c, "parte": round(100 * c["certos"] / c["total"])} for nome, c in (
        ("Quem ganhou o ponto", conta([(p.ganhei, p.palpite) for p in valem if p.conferido and p.palpite is not None])),
        ("Quem sacou", conta([(p.saque_dito == "eu", p.saca == p.meu_lado) for p in valem if p.saque_dito in ("eu", "ele") and p.saca is not None and p.meu_lado is not None])),
        ("Se foi ponto ou não", conta([(p.vale, not p.descarte) for p in decididos]))) if c["total"]]
    etapas = [{"nome": nome, "tempo": por_extenso(s), "s": s} for nome, s in video.medidas.items() if nome not in ("disco_mb", "cobertura") and isinstance(s, (int, float)) and s >= 1]
    maior, parte = max((e["s"] for e in etapas), default=1), cobertura(video)
    for e in etapas:
        e["parte"] = max(1, round(100 * e["s"] / maior))
    return {"detectados": sum(not p.a_mao for p in valem), "a_mao": sum(p.a_mao for p in valem), "conferidos": sum(p.conferido for p in valem), "valem": len(valem),
            "suspeitos": sum(p["suspeito"] for p in lista), "sem_vencedor": sum(p.ganhou is None for p in valem), "fora": sum(not p.vale and not p.vale_dito for p in todos),
            "divergencias": sum(bool(s["aviso"]) for s in sets), "pelas_regras": sum(any(m["tipo"] == "placar" for m in p["motivos"]) for p in lista),
            "cobertura": None if parte is None else round(100 * parte), "acertos": acertos, "etapas": etapas, "total": por_extenso(sum(e["s"] for e in etapas)) if etapas else "",
            "certeza": {"alta": sum(mapa.certeza(p) == "alta" for p in valem), "media": sum(mapa.certeza(p) == "média" for p in valem), "nenhuma": sum(p.palpite is None for p in valem)}}
