"""Quando eu ganho: em ponto curto ou longo, no começo ou na reta final do set. A mesma cautela do mapa e do saque: só diz que um momento
se destaca quando a diferença para os outros não cabe no acaso."""
from . import mapa
from .saque import quantos

COLUNAS = 10                                              # de 0 a 9 golpes, uma coluna para cada; a última junta 9 ou mais
# (código, nome, o que é, até quantos golpes depois do saque)
TAMANHOS = [("no_saque", "Decididos no saque", "O saque ou a devolução acabou com o ponto", 1),
            ("curto", "Pontos curtos", "De 2 a 4 golpes depois do saque", 4),
            ("longo", "Pontos longos", "5 golpes ou mais depois do saque", None)]
# (código, nome, o que é, até quantos pontos tem quem está na frente)
ALTURAS = [("comeco", "Começo do set", "Quem está na frente tem até 4 pontos", 4),
           ("meio", "Meio do set", "Quem está na frente tem de 5 a 8", 8),
           ("fim", "Reta final", "Alguém já tem 9 ou mais", None)]
FRASES = {"no_saque": "nos pontos decididos no saque", "curto": "nos pontos curtos", "longo": "nos pontos longos",
          "comeco": "no começo do set", "meio": "no meio do set", "fim": "na reta final do set"}


def faixa(faixas, n):
    return next(codigo for codigo, _, _, ate in faixas if ate is None or n <= ate)


def separar(conta, fase="", do_set=None, conferidos=False, **filtros):
    """[(ponto, tamanho ou "", altura do set)] do que passa pelos filtros. O placar precisa de todos os pontos do vídeo, então ele é contado
    antes de filtrar por set, saque ou conferidos."""
    achados = []
    for pontos in mapa.por_video(mapa.buscar(conta, **filtros)):
        for p, meus, dele in mapa.com_placar(pontos):
            if (do_set and p.do_set != do_set) or (fase and p.saquei is not (fase == "saque")) or (conferidos and not p.conferido):
                continue
            # sem ver o saque não se sabe quantos golpes houve antes da primeira bola vista
            achados.append((p, "" if not p.viu_o_saque else faixa(TAMANHOS, mapa.golpes(p)), faixa(ALTURAS, max(meus, dele))))
    return achados


def somar(faixas, quais):
    """Uma linha por faixa, na ordem em que o ponto ou o set acontece."""
    linhas = []
    for codigo, nome, o_que, _ in faixas:
        aqui = [p for p, qual in quais if qual == codigo]
        n, ganhos = len(aqui), sum(p.ganhou for p in aqui)
        linhas.append({"codigo": codigo, "nome": nome, "o_que": o_que, "n": n, "ganhos": ganhos, "pct": round(100 * ganhos / n) if n else 0, "destaque": ""})
    return linhas


def dizer(grupos, todos, sabidos, palpites):
    """A frase que abre a tela, dita só até onde os números deixam."""
    if not todos:
        return "Em que hora você ganha mais?", "Envie o vídeo de uma partida. Cada ponto entra pelo tamanho e pela altura do set em que aconteceu."
    if not sabidos:
        return "Falta saber quem ganhou os pontos", "A imagem não disse quem ganhou nenhum deles. Confira os pontos e a conta aparece."
    faltam = mapa.MINIMO_PARA_CONCLUIR - sabidos
    if faltam > 0:
        return f"A conta está começando: {quantos(sabidos, 'ponto', 'pontos')}", f"Com mais {quantos(faltam, 'ponto', 'pontos')}, dá para comparar um momento com o outro. Antes disso seria chute."
    base = f" {quantos(palpites, 'resultado ainda é palpite', 'resultados ainda são palpite')}." if palpites else ""
    comparados = []
    for linhas in grupos:
        n, ganhos = sum(l["n"] for l in linhas), sum(l["ganhos"] for l in linhas)
        for l in linhas:
            if mapa.MINIMO_DA_SITUACAO <= l["n"] < n:
                comparados.append((mapa.trocou_por_acaso(l["ganhos"], l["n"], ganhos - l["ganhos"], n - l["n"]), l, ganhos, n))
    chance, l, ganhos, n = min(comparados, key=lambda c: c[0], default=(1, None, 0, 0))
    if chance * len(comparados) >= 0.05 or not l:              # comparar vários momentos sempre acha algum diferente: por isso a conta é mais exigente
        return "Nenhum momento se destaca ainda", f"A diferença entre os momentos ainda pode ser acaso.{base}"
    l["destaque"] = "bom" if l["ganhos"] / l["n"] > ganhos / n else "ruim"
    return (f"Você {'ganha' if l['destaque'] == 'bom' else 'perde'} mais {FRASES[l['codigo']]}",
            f"Você ganhou {l['ganhos']} de {l['n']} ali e {ganhos - l['ganhos']} de {n - l['n']} nos outros.{base}")


def quando(conta, **filtros):
    """A tela inteira."""
    todos = separar(conta, **filtros)
    sabidos = [(p, t, a) for p, t, a in todos if p.ganhou is not None]
    tamanhos, alturas = somar(TAMANHOS, [(p, t) for p, t, _ in sabidos]), somar(ALTURAS, [(p, a) for p, _, a in sabidos])
    titulo, texto = dizer((tamanhos, alturas), len(todos), len(sabidos), sum(not p.conferido for p, *_ in sabidos))
    colunas = [{"golpes": n, "nome": f"{n} ou mais" if n == COLUNAS - 1 else str(n), "ganhos": 0, "perdidos": 0} for n in range(COLUNAS)]
    for p, t, _ in sabidos:
        if t:
            colunas[min(COLUNAS - 1, mapa.golpes(p))]["ganhos" if p.ganhou else "perdidos"] += 1
    topo = max(1, *(max(c["ganhos"], c["perdidos"]) for c in colunas))
    for c in colunas:
        c.update(cima=round(100 * c["ganhos"] / topo, 1), baixo=round(100 * c["perdidos"] / topo, 1), n=c["ganhos"] + c["perdidos"])
    return {"titulo": titulo, "texto": texto, "todos": len(todos), "sabidos": len(sabidos), "sem_dono": len(todos) - len(sabidos), "sem_saque": sum(not t for _, t, _ in sabidos),
            "tamanhos": tamanhos, "alturas": alturas, "colunas": colunas, "tem_colunas": any(c["n"] for c in colunas),
            "pontos": [{**mapa.cartao(p), "ganhou": p.ganhou, "tamanho": t, "altura": a} for p, t, a in sabidos]}
