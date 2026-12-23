"""O mapa de calor e as situações que mais custam pontos. Cada ponto entra pelo lugar em que quicou a última bola:
nos perdidos, na minha metade da mesa; nos ganhos, na metade do adversário."""
from collections import Counter
from datetime import timedelta
from math import comb

from django.urls import reverse
from django.utils import timezone

from .models import Ponto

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
              .select_related("video__partida__adversario__vinculo__para__perfil").order_by("-video__partida__data", "video", "ini"))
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
    return min(1.0, 9 * sum(comb(total, k) * (1 / 9) ** k * (8 / 9) ** (total - k) for k in range(n, total + 1)))


def contar_fins(pontos):
    nomes = {"rede": "na rede", "fora": "para fora", "nao_alcancou": "sem alcançar", "winner": "de winner"}
    fins = Counter(p.terminou for p in pontos if p.terminou)
    return ", ".join(f"{n} {nomes[como]}" for como, n in fins.most_common())


def resumir(pontos, ganhei, mao):
    """Tudo o que a tela mostra de um lado da moeda: os que perdi ou os que ganhei."""
    meus = [p for p in pontos if p.ganhou is ganhei]
    onde = {p.pk: zona(p.caiu) for p in meus if p.caiu}
    lugares = Counter(onde.values())
    saques = [p for p in meus if p.erro_de_saque]
    # em quantas bolas a pessoa daquele lado teve de jogar em cada zona, em todos os pontos
    bolas = Counter(zona(q) for p in pontos for q in p.quiques if q["u"] is not None and (q["lado"] == p.meu_lado) is not ganhei)
    situacoes = [((f, a), n) for (f, a), n in lugares.items()] + ([(ERRO_NO_SAQUE, len(saques))] if saques else [])
    situacoes.sort(key=lambda s: -s[1])
    prontas = []
    for chave, n in situacoes[:3]:
        if n < MINIMO_DA_SITUACAO:
            break
        no_saque = chave == ERRO_NO_SAQUE
        quais = saques if no_saque else [p for p in meus if onde.get(p.pk) == chave]
        recebendo = 0 if no_saque or ganhei else sum(p.saquei is False for p in quais)
        prontas.append({"zona": chave if no_saque else "-".join(chave), "n": n, "pct": round(100 * n / len(meus)), "bolas": 0 if no_saque else bolas[chave],
                        "titulo": ("Erro no saque do adversário" if ganhei else "Erro no seu saque") if no_saque else titulo(*chave, mao, ganhei),
                        "detalhe": "; ".join(filter(None, [contar_fins(quais), f"{recebendo} recebendo o saque" if recebendo else ""]))})
    return {"total": len(meus), "conferidos": sum(p.conferido for p in meus), "sem_lugar": len(meus) - len(onde) - len(saques), "erros_de_saque": len(saques),
            "zonas": {"-".join(z): {"n": n, "pct": round(100 * n / len(meus))} for z, n in lugares.items()},
            "alas": {a: nome_da_ala(a, mao) for a in ALAS},
            "conclui": len(meus) >= MINIMO_PARA_CONCLUIR, "faltam": max(0, MINIMO_PARA_CONCLUIR - len(meus)),
            "destaca": bool(prontas) and por_acaso(prontas[0]["n"], len(meus)) < 0.05, "situacoes": prontas,
            "pontos": [{**cartao(p), "zona": ERRO_NO_SAQUE if p.erro_de_saque else "-".join(onde[p.pk]) if p.pk in onde else "", "lugar": p.caiu} for p in meus]}


def cartao(p):
    """O que aparece na lista de vídeos."""
    nome = p.video.partida.adversario.nome_atual
    return {"id": p.pk, "clipe": reverse("clipe_do_ponto", args=[p.pk]), "capa": reverse("capa_do_ponto", args=[p.pk]), "nome": nome, "frase": frase(p, nome),
            "conferido": p.conferido, "certeza": certeza(p), "set": p.do_set, "golpes": len(p.golpes), "conferir": reverse("conferir_pontos", args=[p.video_id]) + f"?ponto={p.pk}",
            "data": f"{p.video.partida.data:%d/%m/%Y}"}


def acerto(conta):
    """Quanto os palpites acertaram, contado nos pontos que a própria pessoa conferiu: {quem: (certos, dados), como: (certos, dados)}."""
    quem, como = [0, 0], [0, 0]
    for p in Ponto.objects.filter(video__partida__dono=conta, vale=True).exclude(ganhei=None):
        if p.palpite is not None:
            quem[0] += p.palpite == p.ganhei
            quem[1] += 1
            if p.como and p.como_visto and p.palpite == p.ganhei:
                como[0] += {p.como, p.como_visto} <= {"nao_alcancou", "winner"} or p.como == p.como_visto      # winner também é bola não alcançada
                como[1] += 1
    return {"quem": quem, "como": como}


def montar(conta, mao, **filtros):
    pontos = buscar(conta, **filtros)
    return {"perdi": resumir(pontos, False, mao), "ganhei": resumir(pontos, True, mao_dele(pontos)),
            "sem_palpite": sum(p.ganhou is None for p in pontos), "todos": len(pontos), "por_conferir": sum(not p.conferido for p in pontos), "acerto": acerto(conta)}
