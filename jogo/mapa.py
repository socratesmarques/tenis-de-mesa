"""O mapa de calor e as situações que mais custam pontos. Cada ponto entra pelo lugar em que quicou a última bola:
nos perdidos, na minha metade da mesa; nos ganhos, na metade do adversário."""
from collections import Counter
from datetime import timedelta
from functools import lru_cache
from math import exp, lgamma, log

from django.db.models import Prefetch
from django.urls import reverse
from django.utils import timezone

from .models import Ponto, Video

FUNDURAS, ALAS = ("curta", "media", "longa"), ("esquerda", "meio", "direita")
MINIMO_PARA_CONCLUIR, MINIMO_DA_SITUACAO = 12, 3
PERIODOS = [("30", "Últimos 30 dias"), ("90", "Últimos 3 meses"), ("365", "Último ano")]
ERRO_NO_SAQUE = "saque"


def frase(p, nome):
    """Como o ponto terminou, do meu ponto de vista."""
    if p.erro_de_saque:
        return f"Erro no saque de {nome}" if p.ganhou else "Erro no seu saque"
    return {True: {"rede": f"A bola de {nome} ficou na rede", "fora": f"A bola de {nome} foi para fora", "nao_alcancou": f"{nome} não alcançou", "winner": "Winner seu"},
            False: {"rede": "Sua bola ficou na rede", "fora": "Sua bola foi para fora", "nao_alcancou": "Você não alcançou", "winner": f"Winner de {nome}"},
            }.get(p.ganhou, {}).get(p.terminou, "Não deu para ver como terminou")


def certeza(p):
    return "" if p.palpite is None else "alta" if p.certeza >= 0.75 else "média"


def com_placar(pontos):
    """[(ponto, meus pontos antes dele, pontos dele antes)], com o placar recomeçando a cada set. `pontos`: os de um vídeo, em ordem."""
    lista, numero, meus, dele = [], None, 0, 0
    for p in pontos:
        if p.do_set != numero:
            meus, dele = (p.video.comeca_meus, p.video.comeca_dele) if numero is None else (0, 0)
            numero = p.do_set
        lista.append((p, meus, dele))
        meus, dele = meus + (p.ganhou is True), dele + (p.ganhou is False)
    return lista


def golpes(p):
    """Quantas vezes a bola foi batida depois do saque. O saque só sai da conta se a imagem o viu: dizer quem sacou não põe um golpe a mais nela."""
    return max(0, len(p.golpes) - p.viu_o_saque)


def por_video(pontos):
    """Os mesmos pontos, uma lista para cada vídeo."""
    videos = {}
    for p in pontos:
        videos.setdefault(p.video_id, []).append(p)
    return list(videos.values())


def zona(lugar):
    """(fundura, ala) de um quique; a ala é a de quem está daquele lado da mesa."""
    return FUNDURAS[min(2, int(lugar["v"] * 3))], ALAS[min(2, int(lugar["u"] * 3))]


def nome_da_ala(ala, mao):
    """Esquerda e direita viram backhand e forehand pela mão. É estimativa: quem gira o corpo bate de forehand na esquerda."""
    if ala == "meio" or not mao:
        return ala
    return "forehand" if (ala == "direita") == (mao == "D") else "backhand"


def buscar(conta, partida=None, contra=None, fase="", do_set=None, dias=None, conferidos=False):
    """Os pontos que passam pelos filtros, só os da conta."""
    pontos = (Ponto.objects.filter(video__partida__dono=conta, vale=True).exclude(meu_lado=None)
              .prefetch_related(Prefetch("video", Video.objects.select_related("partida__adversario__vinculo__para__perfil")))      # uma vez por vídeo, não por ponto
              .order_by("-video__partida__data", "video", "ini"))
    if partida:
        pontos = pontos.filter(video__partida=partida)
    if contra:
        pontos = pontos.filter(video__partida__adversario=contra)
    if do_set:
        pontos = pontos.filter(do_set=do_set)
    if dias:
        pontos = pontos.filter(video__partida__data__gte=timezone.localdate() - timedelta(days=dias))
    if conferidos:
        pontos = pontos.exclude(ganhei=None)
    if fase:
        pontos = [p for p in pontos if p.saquei is (fase == "saque")]
    return list(pontos)


def mao_dele(pontos):
    """A mão dos adversários, se for conhecida e a mesma em todos."""
    maos = {a.perfil.mao if a.perfil else a.mao for a in {p.video.partida.adversario for p in pontos}}
    return maos.pop() if len(maos) == 1 else ""


def titulo(fundura, ala, mao, dele):
    """Ex.: "Bola longa no seu backhand"."""
    ala, bola = nome_da_ala(ala, mao), f"Bola {fundura.replace('media', 'média')}"
    if ala == "meio":
        return f"{bola} no meio"
    artigo, meu = ("na", "sua") if ala in ALAS else ("no", "seu")
    return f"{bola} {artigo} {ala} do adversário" if dele else f"{bola} {artigo} {meu} {ala}"


def por_acaso(n, total):
    """A chance de uma zona qualquer juntar n pontos ou mais se eles caíssem espalhados por igual nas 9 zonas."""
    # em logaritmo: com mais de mil pontos os números não cabem na conta direta
    vezes = lambda k: exp(lgamma(total + 1) - lgamma(k + 1) - lgamma(total - k + 1) + k * log(1 / 9) + (total - k) * log(8 / 9))
    return min(1.0, 9 * sum(map(vezes, range(n, total + 1))))


def mais_que_o_segundo(n, segundo):
    """A chance de o primeiro ficar tão à frente do segundo se os dois fossem iguais. Para o erro de saque, que não é um lugar da mesa e por isso
    não entra na conta das 9 zonas."""
    total = n + segundo
    vezes = lambda k: exp(lgamma(total + 1) - lgamma(k + 1) - lgamma(total - k + 1) - total * log(2))
    return min(1.0, sum(map(vezes, range(n, total + 1))))


def por_bola(pontos, ganhei, mao):
    """De todas as bolas que caíram em cada zona, quantas acabaram o ponto. É outra pergunta: uma zona em que cai muita bola junta mais pontos
    perdidos sem que cada bola ali custe mais. Só entra o que a imagem mediu, em cima e embaixo da conta: o ponto com o lugar marcado à mão fica
    de fora, porque ali só a última bola foi marcada. O primeiro quique do saque também: ele cai do lado de quem sacou."""
    zonas = {}
    for p in pontos:
        if p.ganhou is None or p.meu_lado is None or (p.lugar and not p.lugar_do_outro):
            continue
        lado = 1 - p.meu_lado if ganhei else p.meu_lado
        for n, q in enumerate(p.quiques):
            if q["lado"] != lado or q["u"] is None or (n == 0 and p.viu_o_saque and q["lado"] == p.saca):
                continue
            z = zonas.setdefault("-".join(zona(q)), {"acabaram": 0, "bolas": 0})
            z["bolas"] += 1
            z["acabaram"] += n == len(p.quiques) - 1 and p.ganhou is ganhei
    bolas, acabaram = sum(z["bolas"] for z in zonas.values()), sum(z["acabaram"] for z in zonas.values())
    comparadas = {n: z for n, z in zonas.items() if MINIMO_PARA_CONCLUIR <= z["bolas"] < bolas}
    resto = lambda z: (acabaram - z["acabaram"], bolas - z["bolas"])
    acima = {n: trocou_por_acaso(z["acabaram"], z["bolas"], *resto(z)) for n, z in comparadas.items() if z["acabaram"] / z["bolas"] > resto(z)[0] / resto(z)[1]}
    pior = min(acima, key=acima.get, default="")
    if pior and acima[pior] * len(comparadas) >= 0.05:          # olhar várias zonas sempre acha alguma diferente: por isso a conta é mais exigente
        pior = ""
    fim = "ganho" if ganhei else "perdido"
    if pior:
        z, (a, b) = zonas[pior], resto(zonas[pior])
        texto = (f"{titulo(*pior.split('-'), mao, ganhei)}: das {z['bolas']} bolas que caíram ali, {z['acabaram']} acabaram em ponto {fim} ({round(100 * z['acabaram'] / z['bolas'])}%). "
                 f"No resto da mesa, {a} de {b} ({round(100 * a / b)}%).")
    elif bolas:
        texto = "Por bola que cai em cada lugar, nenhum se destaca: ou a diferença ainda pode ser acaso, ou faltam bolas para comparar."
    else:
        texto = "A imagem ainda não mostrou bolas suficientes para comparar um lugar com o outro."
    return {"zonas": zonas, "bolas": bolas, "zona": pior, "texto": texto + (f" Conta só as {bolas} bolas que a imagem viu." if bolas else "")}


def contar_fins(pontos):
    nomes = {"rede": "na rede", "fora": "para fora", "nao_alcancou": "sem alcançar", "winner": "de winner"}
    fins = Counter(p.terminou for p in pontos if p.terminou)
    return ", ".join(f"{n} {nomes[como]}" for como, n in fins.most_common())


def resumir(pontos, ganhei, mao, com_cartoes=False):
    """Tudo o que a tela mostra de um lado da moeda: os que perdi ou os que ganhei. `com_cartoes`: também o que a lista de vídeos precisa."""
    meus = [p for p in pontos if p.ganhou is ganhei]
    onde = {p.pk: zona(p.caiu) for p in meus if p.caiu}
    lugares = Counter(onde.values())
    saques = [p for p in meus if p.erro_de_saque]
    taxa = por_bola(pontos, ganhei, mao)
    situacoes = [((f, a), n) for (f, a), n in lugares.items()] + ([(ERRO_NO_SAQUE, len(saques))] if saques else [])
    situacoes.sort(key=lambda s: -s[1])
    prontas = []
    for chave, n in situacoes[:3]:
        if n < MINIMO_DA_SITUACAO:
            break
        no_saque = chave == ERRO_NO_SAQUE
        quais = saques if no_saque else [p for p in meus if onde.get(p.pk) == chave]
        recebendo = 0 if no_saque or ganhei else sum(p.saquei is False for p in quais)
        prontas.append({"zona": chave if no_saque else "-".join(chave), "n": n, "pct": round(100 * n / len(meus)), **({"bolas": 0, "acabaram": 0} if no_saque else taxa["zonas"].get("-".join(chave), {"bolas": 0, "acabaram": 0})),
                        "titulo": ("Erro no saque do adversário" if ganhei else "Erro no seu saque") if no_saque else titulo(*chave, mao, ganhei),
                        "detalhe": "; ".join(filter(None, [contar_fins(quais), f"{recebendo} recebendo o saque" if recebendo else ""]))})
    # o que se destaca: um lugar contra as outras 8 zonas, só entre as bolas que caíram na mesa; o saque, contra o que vem logo atrás
    destaca = bool(prontas) and (mais_que_o_segundo(prontas[0]["n"], situacoes[1][1] if len(situacoes) > 1 else 0) < 0.05 if prontas[0]["zona"] == ERRO_NO_SAQUE
                                 else len(onde) >= MINIMO_PARA_CONCLUIR and por_acaso(prontas[0]["n"], len(onde)) < 0.05)
    return {"total": len(meus), "com_lugar": len(onde), "taxa": taxa, "conferidos": sum(p.conferido for p in meus), "sem_lugar": len(meus) - len(onde) - len(saques), "erros_de_saque": len(saques),
            "zonas": {"-".join(z): {"n": n, "pct": round(100 * n / len(meus))} for z, n in lugares.items()},
            "alas": {a: nome_da_ala(a, mao) for a in ALAS},
            "conclui": len(meus) >= MINIMO_PARA_CONCLUIR, "faltam": max(0, MINIMO_PARA_CONCLUIR - len(meus)),
            "destaca": destaca, "situacoes": prontas,
            "pontos": [{**(cartao(p) if com_cartoes else {}), "zona": ERRO_NO_SAQUE if p.erro_de_saque else "-".join(onde[p.pk]) if p.pk in onde else "", "lugar": p.caiu} for p in meus]}


def manchete(lado, ganhei=False, todos=0, sem_palpite=0, por_conferir=0):
    """A frase que abre as telas: o lugar em que mais pontos se perdem (ou se ganham), dita só até onde os números deixam."""
    verbo, feito = ("ganha", "ganhou") if ganhei else ("perde", "perdeu")
    total, conta = lado["total"], f"{lado['total']} ponto{'s' * (lado['total'] != 1)}"
    if not total and sem_palpite:
        return {"titulo": "Falta dizer quem ganhou os pontos", "zona": "",
                "texto": f"Em {sem_palpite} ponto{'s' * (sem_palpite != 1)} a imagem não mostrou quem ganhou. Confira um por um e o mapa aparece."}
    if not total and todos:
        return {"titulo": f"Nenhum ponto {'ganho' if ganhei else 'perdido'} até aqui", "zona": "",
                "texto": f"Pelos palpites, {'o adversário' if ganhei else 'você'} ganhou todos. Confira os pontos para ter certeza." if por_conferir else f"{'O adversário' if ganhei else 'Você'} ganhou todos."}
    if not total:
        return {"titulo": f"Onde você {verbo} pontos?", "texto": "Envie o vídeo de uma partida para começar o mapa.", "zona": ""}
    if not lado["conclui"]:
        n = lado["faltam"]
        return {"titulo": f"O mapa está começando: {conta}", "zona": "",
                "texto": f"Com mais {n} ponto{'s' * (n != 1)} {'ganho' if ganhei else 'perdido'}{'s' * (n != 1)}, dá para dizer onde você {verbo} mais. Antes disso seria chute."}
    palpites = total - lado["conferidos"]
    base = f"{'Contando' if palpites < total else 'Tudo ainda é'} {palpites if palpites < total else ''} palpite{'s' * (1 < palpites < total)}".replace("  ", " ") if palpites else "Todos conferidos por você"
    sem_ver = f"Em {lado['sem_lugar']} deles não deu para ver onde a bola caiu." if lado["sem_lugar"] else ""
    if not lado["destaca"] and lado["sem_lugar"] and lado["com_lugar"] < MINIMO_PARA_CONCLUIR:
        return {"titulo": "Falta ver onde a bola caiu", "zona": "",
                "texto": f"Você {feito} {conta}. {sem_ver} Ao conferir, toque na mesa para marcar o lugar. Antes disso não dá para dizer onde você {verbo} mais."}
    if not lado["destaca"]:
        return {"titulo": f"Você {verbo} pontos pela mesa toda", "texto": f"Em {conta}, nenhum lugar se destaca: a diferença ainda pode ser acaso.", "zona": ""}
    s = lado["situacoes"][0]
    onde = ("com o saque errado do adversário" if ganhei else "errando o próprio saque") if s["zona"] == ERRO_NO_SAQUE else f"em {s['titulo'][0].lower()}{s['titulo'][1:]}"
    # juntar muitos pontos num lugar pode ser só porque cai muita bola ali: com bolas para comparar, diz as duas coisas
    muitas = f"Das {s['bolas']} bolas vistas caindo ali, {s['acabaram']} acabaram em ponto {'ganho' if ganhei else 'perdido'}." if s["bolas"] >= MINIMO_PARA_CONCLUIR else ""
    return {"titulo": f"Você {verbo} mais {onde}", "texto": " ".join(filter(None, [f"{s['n']} dos {conta} que você {feito}. {base}.", muitas, sem_ver])), "zona": s["zona"]}


def miniatura(lado):
    """O que a mesa de olhar precisa: onde as bolas caíram e a zona que a frase cita."""
    return {"lugares": [p["lugar"] for p in lado["pontos"] if p["lugar"]], "zona": lado["manchete"]["zona"]}


@lru_cache(512)
def endereco(nome, pk):
    return reverse(nome, args=[pk])


def do_ponto(nome, pk):
    """O endereço de algo de um ponto. Montar um por um pesa quando são milhares: só o número muda."""
    return endereco(nome, 0).replace("/0/", f"/{pk}/")


def cartao(p):
    """O que aparece na lista de vídeos."""
    nome = p.video.partida.adversario.nome_atual
    return {"id": p.pk, "clipe": do_ponto("clipe_do_ponto", p.pk), "capa": do_ponto("capa_do_ponto", p.pk), "nome": nome, "frase": frase(p, nome),
            "conferido": p.conferido, "certeza": certeza(p), "set": p.do_set, "golpes": golpes(p), "conferir": endereco("conferir_pontos", p.video_id) + f"?ponto={p.pk}",
            "data": f"{p.video.partida.data:%d/%m/%Y}"}


def acerto(conta):
    """Quanto os palpites acertaram, contado nos pontos que a própria pessoa conferiu: {quem: (certos, dados), como: (certos, dados)}."""
    quem, como = [0, 0], [0, 0]
    for p in Ponto.objects.filter(video__partida__dono=conta, vale=True).exclude(ganhei=None).defer("golpes", "quiques", "lugar"):
        if p.palpite is not None:
            quem[0] += p.palpite == p.ganhei
            quem[1] += 1
            if p.como and p.como_visto and p.palpite == p.ganhei:
                como[0] += {p.como, p.como_visto} <= {"nao_alcancou", "winner"} or p.como == p.como_visto      # winner também é bola não alcançada
                como[1] += 1
    return {"quem": quem, "como": como}


def um_lado(pontos, ganhei, mao, com_cartoes=False):
    lado = resumir(pontos, ganhei, mao, com_cartoes)
    return {**lado, "manchete": manchete(lado, ganhei, len(pontos), sum(p.ganhou is None for p in pontos), sum(not p.conferido for p in pontos))}


def so_perdi(conta, mao, **filtros):
    """O lado que as outras telas mostram: a frase e a mesa de olhar, sem a lista de vídeos."""
    return um_lado(buscar(conta, **filtros), False, mao)


def montar(conta, mao, **filtros):
    """A tela do mapa inteira."""
    pontos = buscar(conta, **filtros)
    return {"perdi": um_lado(pontos, False, mao, True), "ganhei": um_lado(pontos, True, mao_dele(pontos), True), "sem_palpite": sum(p.ganhou is None for p in pontos),
            "todos": len(pontos), "por_conferir": sum(not p.conferido for p in pontos), "acerto": acerto(conta)}


def trocou_por_acaso(a, de, b, em):
    """A chance de ver uma diferença destas (a em `de` antes, b em `em` agora) sem nada ter mudado. Teste exato de Fisher."""
    juntos = a + b
    menor, maior = max(0, juntos - em), min(de, juntos)
    meio = min(maior, max(menor, (de + 1) * (juntos + 1) // (de + em + 2)))              # o resultado mais comum: daí para os lados a chance só cai
    # cada chance sai da vizinha. As combinações em si, com milhares de pontos, são números de centenas de algarismos
    chance = {meio: 1.0}
    for x in range(meio, maior):
        chance[x + 1] = chance[x] * (de - x) * (juntos - x) / ((x + 1) * (em - juntos + x + 1))
    for x in range(meio, menor, -1):
        chance[x - 1] = chance[x] * x * (em - juntos + x) / ((de - x + 1) * (juntos - x + 1))
    total = min(1.0, sum(c for c in chance.values() if c <= chance[a] * (1 + 1e-9)) / sum(chance.values()))
    return float(f"{total:.12g}")                          # quem compara duas chances precisa que as iguais saiam iguais, sem a sobra do arredondamento


def antes_e_agora(conta, mao):
    """As partidas com pontos separados em duas partes, as antigas e as novas, com perto da mesma quantidade de pontos perdidos em cada uma.
    Só diz que algo mudou quando a diferença não parece acaso. None: ainda não há pontos para comparar."""
    por_partida = {}
    for p in reversed(buscar(conta)):                       # da mais antiga para a mais nova
        por_partida.setdefault(p.video.partida_id, []).append(p)
    grupos = list(por_partida.values())
    perdidos = [sum(p.ganhou is False for p in g) for g in grupos]
    if len(grupos) < 2:
        return None
    corte = min(range(1, len(grupos)), key=lambda k: abs(sum(perdidos[:k]) - sum(perdidos[k:])))
    if min(sum(perdidos[:corte]), sum(perdidos[corte:])) < MINIMO_PARA_CONCLUIR:
        return None
    partes = []
    for nome, quais in (("antes", grupos[:corte]), ("agora", grupos[corte:])):
        r = resumir([p for g in quais for p in g], False, mao)
        datas = [g[0].video.partida.data for g in quais]
        partes.append({"nome": nome, "de": datas[0], "ate": datas[-1], "partidas": len(quais), "total": r["total"], "resumo": r,
                       "calor": {"lugares": [p["lugar"] for p in r["pontos"] if p["lugar"]], "zona": ""}})
    antes, agora = (p["resumo"] for p in partes)
    quantos = lambda r, z: r["erros_de_saque"] if z == ERRO_NO_SAQUE else r["zonas"].get(z, {"n": 0})["n"]
    lugares = [f"{f}-{a}" for f in FUNDURAS for a in ALAS] + [ERRO_NO_SAQUE]
    chances = {z: trocou_por_acaso(quantos(antes, z), antes["total"], quantos(agora, z), agora["total"]) for z in lugares}
    z = min(chances, key=chances.get)
    if chances[z] * len(lugares) >= 0.05:                   # olhar 10 lugares ao mesmo tempo sempre acha alguma diferença: por isso a conta é 10 vezes mais exigente
        return {"partes": partes, "titulo": "Ainda não dá para dizer que mudou",
                "texto": "A diferença entre as partidas antigas e as novas cabe no acaso. Mais partidas com vídeo deixam isso claro."}
    era, ficou = (round(100 * quantos(r, z) / r["total"]) for r in (antes, agora))
    nome = "Erro no seu saque" if z == ERRO_NO_SAQUE else titulo(*z.split("-"), mao, False)
    for p in partes:
        p["calor"]["zona"] = z
    return {"partes": partes, "titulo": f"{nome}: de {era}% para {ficou}%",
            "texto": f"Era {era}% dos pontos que você perdia e hoje é {ficou}%. " + ("Essa parte das suas perdas diminuiu." if ficou < era else "Essa parte das suas perdas cresceu.")}


# a mesa da página de apresentação: pontos inventados, e a página diz que é um exemplo
EXEMPLO = {"zona": "longa-esquerda", "lugares": [{"u": u, "v": v} for u, v in (
    (.13, .84), (.19, .9), (.24, .79), (.1, .74), (.27, .88), (.17, .8), (.22, .94), (.3, .82), (.14, .91), (.2, .72), (.08, .86),
    (.45, .7), (.55, .84), (.5, .52), (.72, .3), (.8, .24), (.76, .42), (.4, .4), (.62, .6), (.85, .7), (.3, .5), (.9, .5), (.6, .2), (.2, .25))]}
