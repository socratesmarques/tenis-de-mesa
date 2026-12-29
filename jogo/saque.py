"""O raio-x do saque: onde os meus saques caem na mesa do adversário e com qual deles eu mais ganho o ponto."""
from . import mapa

SAQUE = {"curta": "curto", "media": "médio", "longa": "longo"}


def caiu(p):
    """Onde o meu saque quicou no lado do adversário, ou None. Precisa ter visto o saque: saber que fui eu não diz onde ele caiu. O quique do meu lado não entra: em vídeo de verdade ele varia demais."""
    q = p.quiques[:2]
    if not p.saquei or not p.viu_o_saque or len(q) < 2 or q[0]["lado"] != p.saca or q[1]["lado"] == p.saca or q[1]["u"] is None:
        return None
    return {"u": q[1]["u"], "v": q[1]["v"]}


def nome(zona, mao):
    """Ex.: "curto no backhand". O lado é o do adversário."""
    fundura, ala = zona.split("-")
    ala = mapa.nome_da_ala(ala, mao)
    return f"{SAQUE[fundura]} {'na' if ala in ('esquerda', 'direita') else 'no'} {ala}"


def quantos(n, um, varios):
    return f"{n} {um if n == 1 else varios}"


def dizer(linhas, ganhos, n, vistos, todos, palpites):
    """A frase que abre a tela, dita só até onde os números deixam."""
    if not todos:
        return "Onde os seus saques caem?", "Envie o vídeo de uma partida. Cada saque seu vira uma marca na mesa do adversário."
    if not n:
        return "Falta saber no que os seus saques deram", (f"Vi {quantos(vistos, 'saque seu', 'saques seus')}, mas a imagem não disse quem ganhou o ponto. Confira os pontos e o raio-x aparece."
                                                          if vistos else "Nestes pontos a imagem não mostrou nenhum saque seu caindo do outro lado.")
    faltam = mapa.MINIMO_PARA_CONCLUIR - n
    if faltam > 0:
        return f"O raio-x está começando: {quantos(n, 'saque', 'saques')}", f"Com mais {quantos(faltam, 'saque', 'saques')}, dá para comparar um com o outro. Antes disso seria chute."
    base = f" {quantos(palpites, 'resultado ainda é palpite', 'resultados ainda são palpite')}." if palpites else ""
    comparadas = [l for l in linhas if l["n"] >= mapa.MINIMO_DA_SITUACAO and l["n"] < n]
    for l in comparadas:
        l["chance"] = mapa.trocou_por_acaso(l["ganhos"], l["n"], ganhos - l["ganhos"], n - l["n"])
    fora = min(comparadas, key=lambda l: l["chance"], default=None)
    if not fora or fora["chance"] * len(comparadas) >= 0.05:        # comparar vários saques sempre acha algum diferente: por isso a conta é mais exigente
        return "Nenhum saque se destaca ainda", f"Você ganhou {ganhos} de {n} pontos sacando. A diferença entre os saques ainda pode ser acaso.{base}"
    fora["destaque"] = "bom" if fora["ganhos"] / fora["n"] > ganhos / n else "ruim"
    do = " do adversário" if fora["nome"].endswith(("esquerda", "direita")) else ""          # sem saber a mão, "direita" sozinha pareceria a minha
    contas = f"Você ganhou {fora['ganhos']} de {fora['n']} pontos com ele e {ganhos - fora['ganhos']} de {n - fora['n']} com os outros.{base}"
    return (f"Seu melhor saque é o {fora['nome']}{do}" if fora["destaque"] == "bom" else f"O saque {fora['nome']}{do} está custando pontos"), contas


def raio_x(conta, **filtros):
    pontos = mapa.buscar(conta, **{**filtros, "fase": ""})
    mao, onde = mapa.mao_dele(pontos), {}
    meus = [p for p in pontos if p.saquei]
    for p in meus:
        if lugar := caiu(p):
            onde[p.pk] = lugar, "-".join(mapa.zona(lugar))
    por_zona = {}
    for p in meus:
        if p.pk in onde and p.ganhou is not None:
            por_zona.setdefault(onde[p.pk][1], []).append(p)
    linhas = []
    for zona, quais in por_zona.items():
        ganhos = [p for p in quais if p.ganhou]
        linhas.append({"zona": zona, "nome": nome(zona, mao), "n": len(quais), "ganhos": len(ganhos), "pct": round(100 * len(ganhos) / len(quais)),
                       "curtos": sum(len(p.golpes) <= 2 for p in ganhos), "destaque": ""})
    n, ganhos = sum(l["n"] for l in linhas), sum(l["ganhos"] for l in linhas)
    # a ordem puxa quem tem poucos saques para a média: 3 de 3 não prova nada
    peso = mapa.MINIMO_PARA_CONCLUIR
    linhas.sort(key=lambda l: (l["ganhos"] + peso * ganhos / n) / (l["n"] + peso), reverse=True)
    titulo, texto = dizer(linhas, ganhos, n, len(onde), len(pontos), sum(not p.conferido for quais in por_zona.values() for p in quais))
    sacando, recebendo = ([p.ganhou for p in pontos if p.saquei is saquei and p.ganhou is not None] for saquei in (True, False))
    return {"titulo": titulo, "texto": texto, "linhas": [l for l in linhas if l["n"] >= mapa.MINIMO_DA_SITUACAO], "poucos": [l for l in linhas if l["n"] < mapa.MINIMO_DA_SITUACAO], "todos": len(pontos),
            "erros": sum(p.erro_de_saque for p in meus), "sem_lugar": sum(p.pk not in onde and not p.erro_de_saque for p in meus), "nao_vi": sum(p.saquei is None for p in pontos),
            "comparar": [{"nome": nome, "n": len(l), "ganhos": sum(l), "pct": round(100 * sum(l) / len(l))} for nome, l in (("Sacando", sacando), ("Recebendo", recebendo)) if l],
            "zonas": {l["zona"]: {"nome": l["nome"], "ganhos": l["ganhos"], "n": l["n"]} for l in linhas},
            "alas": [mapa.nome_da_ala(a, mao) for a in reversed(mapa.ALAS)],
            "pontos": [{**mapa.cartao(p), "zona": onde[p.pk][1], "lugar": onde[p.pk][0], "ganhou": p.ganhou} for p in meus if p.pk in onde]}
