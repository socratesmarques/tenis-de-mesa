"""O relatório de uma partida e o "como jogar contra" de um adversário. Aqui só se junta: quem diz o que se destaca são o mapa, o saque e os
momentos, com a cautela de cada um. O que é próprio daqui (a conta dos dois, as sequências e a história dos sets) é contagem, não conclusão."""
from django.urls import reverse

from . import mapa, momentos, saque
from .contagem import acabou_o_set
from .saque import quantos

SEQUENCIA_MINIMA, VIRADA_MINIMA, RALI_LONGO, RALIS = 3, 3, 5, 3


def plano(conta, mao, **filtro):
    """O que se destaca nestes pontos e o que ainda não dá para dizer. `filtro`: partida=... ou contra=..."""
    pontos = mapa.buscar(conta, **filtro)
    if not pontos:
        return None
    (nome, qual), = filtro.items()
    busca = f"?{nome}={qual.pk}"
    ganhei, perdi = mapa.um_lado(pontos, True, mapa.mao_dele(pontos))["manchete"], mapa.um_lado(pontos, False, mao)["manchete"]
    s, m = saque.raio_x(conta, **filtro), momentos.quando(conta, **filtro)
    partes = [("Onde jogar a bola", ganhei, bool(ganhei["zona"]), reverse("mapa") + busca + f"&lado=ganhei&zona={ganhei['zona']}"),
              ("O que proteger", perdi, bool(perdi["zona"]), reverse("mapa") + busca + f"&zona={perdi['zona']}"),
              ("O saque", s, any(l["destaque"] for l in s["linhas"]), reverse("saque") + busca),
              ("A hora do jogo", m, any(l["destaque"] for l in m["tamanhos"] + m["alturas"]), reverse("momentos") + busca)]
    return {"firmes": [{"assunto": assunto, "titulo": d["titulo"], "texto": d["texto"], "url": url} for assunto, d, firme, url in partes if firme],
            "abertos": [assunto.lower() for assunto, _, firme, _ in partes if not firme],
            "todos": len(pontos), "por_conferir": sum(not p.conferido for p in pontos)}


def em_ordem(pontos):
    """[(ponto, meus antes, dele antes)] da partida inteira, na ordem em que foi jogada, uma lista por vídeo."""
    videos = sorted(mapa.por_video(pontos), key=lambda v: (v[0].video.do_set, v[0].video.criado))
    return [mapa.com_placar(v) for v in videos]


def maior_sequencia(videos, minha):
    """Os pontos seguidos que um dos dois ganhou, sem passar de um set para o outro. Ponto sem dono interrompe: não se sabe de quem foi."""
    melhor = []
    for jogados in videos:
        atual, numero = [], None
        for p, *_ in jogados:
            if p.do_set != numero or p.ganhou is not minha:
                atual, numero = [], p.do_set
            if p.ganhou is minha:
                atual.append(p)
            if len(atual) > len(melhor):
                melhor = list(atual)
    return melhor


def historia(numero, jogados, informado, nome):
    """O que aconteceu num set, em uma frase. None se falta ponto no meio: com placar furado qualquer virada seria inventada."""
    meus = dele = 0
    placares = [(0, 0)]
    for p, m, d in jogados:
        if (m, d) != (meus, dele) or p.ganhou is None:
            return None
        meus, dele = meus + p.ganhou, dele + (not p.ganhou)
        placares.append((meus, dele))
    if (meus, dele) != informado if informado else not acabou_o_set(numero, meus, dele, {}):
        return None
    venci = meus > dele
    m, d = max(placares, key=lambda s: s[1] - s[0] if venci else s[0] - s[1])          # quando quem perdeu esteve mais na frente
    frente = d - m if venci else m - d
    if frente >= VIRADA_MINIMA:
        return f"Você virou: perdia de {m} a {d}." if venci else f"{nome} virou: você ganhava de {m} a {d}."
    if abs(meus - dele) == 2:
        return "Decidido nos últimos pontos."
    if not frente:
        return "Você nunca esteve atrás." if venci else "Você nunca esteve na frente."
    return f"{nome if venci else 'Você'} chegou a ficar {quantos(frente, 'ponto', 'pontos')} na frente, no {m} a {d}."


def contar_sets(partida, videos, nome):
    informado, por_set = {s.numero: (s.meus, s.dele) for s in partida.sets.all()}, {}
    for jogados in videos:
        for linha in jogados:
            por_set.setdefault(linha[0].do_set, []).append(linha)
    sets = []
    for numero, jogados in sorted(por_set.items()):
        p, m, d = jogados[-1]
        placar = informado.get(numero) or (m + (p.ganhou is True), d + (p.ganhou is False))
        sets.append({"numero": numero, "meus": placar[0], "dele": placar[1], "historia": historia(numero, jogados, informado.get(numero), nome),
                     "palpites": sum(not p.conferido for p, *_ in jogados)})
    return sets


def os_dois(pontos, minha, outra):
    """As linhas da tabela: [(o quê, eu, o adversário)]."""
    sabidos = [p for p in pontos if p.ganhou is not None]
    meu, dele = [p.ganhou for p in sabidos if p.saquei], [not p.ganhou for p in sabidos if p.saquei is False]
    de = lambda l: f"{sum(l)} de {len(l)}" if l else "sem dado"
    perdeu = lambda ganhei, *como: sum(p.ganhou is ganhei and not p.erro_de_saque and p.terminou in como for p in sabidos)
    return [("Pontos ganhos", sum(p.ganhou for p in sabidos), sum(not p.ganhou for p in sabidos)),
            ("Ganhos no próprio saque", de(meu), de(dele)),
            ("Bolas na rede", perdeu(False, "rede"), perdeu(True, "rede")),
            ("Bolas para fora", perdeu(False, "fora"), perdeu(True, "fora")),
            ("Erros de saque", sum(p.erro_de_saque and not p.ganhou for p in sabidos), sum(p.erro_de_saque and p.ganhou for p in sabidos)),
            ("Maior sequência", len(minha), len(outra))]


def para_rever(pontos, videos, minha, outra, nome):
    """As listas de vídeos que valem a pena rever, só as que têm ponto."""
    longos = sorted((p for p in pontos if p.saca is not None and mapa.golpes(p) >= RALI_LONGO), key=lambda p: -mapa.golpes(p))[:RALIS]
    fim = [p for jogados in videos for p, m, d in jogados if p.ganhou is False and momentos.faixa(momentos.ALTURAS, max(m, d)) == "fim"]
    listas = [("Sua maior sequência", "Os pontos seguidos que você ganhou", minha if len(minha) >= SEQUENCIA_MINIMA else []),
              (f"A maior sequência de {nome}", "Os pontos seguidos que você perdeu", outra if len(outra) >= SEQUENCIA_MINIMA else []),
              ("Perdidos na reta final", "Quando alguém já tinha 9 ou mais", fim),
              ("Os ralis mais longos", f"{RALI_LONGO} golpes ou mais depois do saque", longos),
              ("Erros no seu saque", "A bola não chegou ao outro lado", [p for p in pontos if p.erro_de_saque and p.ganhou is False])]
    return [{"nome": n, "o_que": o_que, "n": len(quais), "ids": [p.pk for p in quais]} for n, o_que, quais in listas if quais], \
        [mapa.cartao(p) for p in {p.pk: p for _, _, quais in listas for p in quais}.values()]


def da_partida(conta, partida, mao):
    """A tela inteira, ou None se a partida ainda não tem pontos separados."""
    pontos = mapa.buscar(conta, partida=partida)
    if not pontos:
        return None
    nome, videos = partida.adversario.nome_atual, em_ordem(pontos)
    minha, outra = maior_sequencia(videos, True), maior_sequencia(videos, False)
    listas, cartoes = para_rever(pontos, videos, minha, outra, nome)
    return {"todos": len(pontos), "sem_dono": sum(p.ganhou is None for p in pontos), "por_conferir": sum(not p.conferido for p in pontos),
            "conferir": reverse("conferir_pontos", args=[next((p.video_id for p in pontos if not p.conferido), pontos[0].video_id)]),
            "linhas": os_dois(pontos, minha, outra), "sets": contar_sets(partida, videos, nome), "plano": plano(conta, mao, partida=partida),
            "listas": listas, "pontos": cartoes}
