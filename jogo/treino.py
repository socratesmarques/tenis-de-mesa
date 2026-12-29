"""O treino da semana: do lugar em que mais pontos meus se perderam a um exercício, e daí à medida do que mudou nas partidas seguintes."""
from collections import Counter
from datetime import timedelta

from django.utils import timezone

from . import mapa
from .models import Treino
from .saque import quantos

DIAS, SESSOES, JANELA = 7, 3, 90          # quanto dura, quantos dias treinar e quantos dias de jogo para trás contam
# O lugar é escolhido por ser o pior, e o pior de hoje costuma parecer melhor amanhã sem ninguém treinar. Medido em 90 mil jogadores inventados que não
# mudaram nada: com 5 vezes mais exigência, "Melhorou" sai à toa em 4% deles no pior caso (seriam 17% sem ela).
EXIGENCIA = 5
MINIMO_JOGADO = 2 * mapa.MINIMO_PARA_CONCLUIR          # pontos jogados de cada lado da comparação
SAQUE = mapa.ERRO_NO_SAQUE
FOCOS = [f"{f}-{a}" for f in mapa.FUNDURAS for a in mapa.ALAS] + [SAQUE]

# Exercícios comuns de treino, escritos para destro e canhoto: (nome, com parceiro, sozinho, meta do dia).
EXERCICIOS = {
    ("curta", "backhand"): ("Entrar na bola curta de backhand",
        ["O parceiro saca curto no seu backhand.", "Entre com o pé do lado da raquete embaixo da mesa e devolva curto: 10 bolas.", "Agora ataque a mesma bola com o punho, por cima dela: 10 bolas. Volte à posição depois de cada uma."],
        ["Sem bola: entre com o pé, faça o gesto e volte. 3 séries de 1 minuto.", "Quique a bola do seu lado, perto da rede, e devolva curto do outro lado: 3 séries de 15."], "14 de 20 na mesa, sem subir"),
    ("curta", "meio"): ("Decidir cedo na bola curta do meio",
        ["O parceiro saca curto no meio.", "Escolha backhand ou forehand antes de a bola quicar e devolva curto: 10 bolas.", "Mais 10, agora atacando as que subirem."],
        ["Sem bola: entre pelo meio, devolva e volte, trocando backhand e forehand. 3 séries de 1 minuto.", "Quique a bola no meio, perto da rede, e devolva curto: 3 séries de 15."], "14 de 20 sem trocar de ideia no caminho"),
    ("curta", "forehand"): ("Entrar e sair na bola curta do forehand",
        ["O parceiro saca curto no seu forehand.", "Entre com o pé do lado da raquete, devolva e volte à posição: 10 bolas.", "Depois ele alterna: uma curta no forehand, uma longa no backhand. 10 pares."],
        ["Sem bola: entre na curta do forehand e volte para a posição do backhand. 3 séries de 1 minuto.", "Quique a bola curta no forehand e devolva em cima da linha da rede: 3 séries de 15."], "8 de 10 pares completos"),
    ("media", "backhand"): ("Abrir de backhand",
        ["O parceiro manda uma bola com efeito para baixo no meio do seu backhand.", "Dobre os joelhos e abra o ponto roçando a bola de baixo para cima: 15 bolas cruzadas.", "Mais 15, escolhendo entre cruzada e reta."],
        ["Sem bola: joelhos, giro e braço, devagar. 3 séries de 1 minuto.", "Quique a bola do seu lado e abra de backhand quando ela começar a cair: 3 séries de 15."], "20 de 30 na mesa"),
    ("media", "meio"): ("Sair da bola no corpo",
        ["O parceiro manda a bola no meio, em cima do cotovelo da raquete.", "Dê um passo para o lado e bata de forehand: 10 bolas.", "Mais 10 com um passo curto para trás, batendo de backhand. Depois misture."],
        ["Sem bola: passo para o lado, gesto e volta. 3 séries de 1 minuto para cada lado.", "Quique a bola no meio e saia dela antes de bater: 3 séries de 15."], "14 de 20 batendo com o braço solto"),
    ("media", "forehand"): ("Abrir de forehand",
        ["O parceiro manda uma bola com efeito para baixo no meio do seu forehand.", "Gire o quadril e abra o ponto roçando a bola para a frente e para cima: 15 cruzadas.", "Mais 15, escolhendo entre cruzada e reta."],
        ["Sem bola: giro do quadril e braço, devagar. 3 séries de 1 minuto.", "Quique a bola do seu lado e abra de forehand quando ela começar a cair: 3 séries de 15."], "20 de 30 na mesa"),
    ("longa", "backhand"): ("Segurar a bola longa no backhand",
        ["O parceiro ataca longo no seu backhand, sem força máxima.", "Bloqueie logo depois do quique, com a raquete um pouco fechada: 15 cruzadas.", "Mais 15 respondendo com um contra-ataque curto. No fim, ele varia o lugar."],
        ["Sem bola: posição baixa, bloqueio e volta. 3 séries de 1 minuto.", "Com metade da mesa levantada ou contra a parede: 3 séries de 30 toques seguidos de backhand."], "10 bloqueios seguidos"),
    ("longa", "meio"): ("Resolver a bola longa no corpo",
        ["O parceiro manda longo no meio, uma bola por vez.", "Saia com um passo e bata de forehand: 10 bolas.", "Mais 10 em que ele alterna meio e backhand sem avisar."],
        ["Sem bola: passo para o lado do backhand, forehand e volta. 3 séries de 1 minuto.", "Alterne um gesto de backhand e um de forehand saindo do meio: 3 séries de 20."], "14 de 20 sem ficar preso"),
    ("longa", "forehand"): ("Chegar na bola longa do forehand",
        ["Comece no canto do backhand. O parceiro manda longo no seu forehand.", "Dê o primeiro passo com o pé de fora, bata e volte ao canto: 10 bolas.", "Depois ele alterna: uma no backhand, uma no forehand. 10 pares."],
        ["Sem bola: de um canto ao outro, com o gesto em cada ponta. 3 séries de 1 minuto.", "Quique a bola aberta no forehand, dê o passo e bata: 3 séries de 15."], "8 de 10 pares completos"),
    SAQUE: ("Saque que entra sempre",
        ["Combine um saque só para o dia. O parceiro deixa passar ou devolve parado.", "Saque 20 vezes mirando uma folha de papel do outro lado.", "Jogue 10 pontos valendo só com esse saque: errou o saque, o ponto é dele."],
        ["Escolha um saque e ponha uma folha de papel do outro lado da mesa.", "Saque 3 séries de 20 e anote quantos entraram e quantos tocaram a folha."], "18 de 20 na mesa"),
}
DICAS = {"rede": "A maioria dessas bolas ficou na rede: dobre mais os joelhos e passe a raquete mais de baixo para cima.",
         "fora": "A maioria dessas bolas foi para fora: feche um pouco a raquete e tire força até a bola parar na mesa.",
         "nao_alcancou": "Na maioria você não chegou na bola: treine primeiro o passo, depois a batida, e volte à posição depois de cada golpe."}


def nome_do(foco, mao):
    return "Seu saque" if foco == SAQUE else mapa.titulo(*foco.split("-"), mao, False)


def no_foco(p, foco):
    return p.erro_de_saque if foco == SAQUE else bool(p.caiu) and "-".join(mapa.zona(p.caiu)) == foco


def perdidos(pontos):
    return [p for p in pontos if p.ganhou is False]


def plano(foco, mao, pontos=()):
    """O exercício para um lugar da mesa. `pontos`: os perdidos ali, para a dica falar do erro que mais se repete."""
    chave = foco
    if foco != SAQUE:
        fundura, ala = foco.split("-")
        chave = fundura, mapa.nome_da_ala(ala, mao)
    titulo, parceiro, sozinho, meta = EXERCICIOS[chave]
    como, vezes = next(iter(Counter({"winner": "nao_alcancou"}.get(p.terminou, p.terminou) for p in pontos if p.terminou).most_common(1)), ("", 0))
    recebendo = foco != SAQUE and sum(p.saquei is False for p in pontos)
    return {"foco": foco, "nome": nome_do(foco, mao), "exercicio": titulo, "parceiro": parceiro, "sozinho": sozinho, "meta": meta,
            "dica": DICAS.get(como, "") if foco != SAQUE and vezes >= mapa.MINIMO_DA_SITUACAO and vezes * 2 > len(pontos) else "",
            "recebendo": recebendo if recebendo and recebendo >= mapa.MINIMO_DA_SITUACAO and recebendo * 2 > len(pontos) else 0}


def recentes(conta):
    """Os pontos jogados nos últimos meses, que é de onde sai a sugestão de agora."""
    return mapa.buscar(conta, dias=JANELA)


def onde_mais_perco(r):
    """(foco ou None, a diferença para os outros lugares já não parece acaso?). É onde se juntam mais perdas, e não prova de fraqueza ali: pode ser só
    que caia mais bola naquele lugar. Quem compara por bola é a taxa do mapa. r: mapa.resumir dos perdidos."""
    return (r["situacoes"][0]["zona"], r["destaca"]) if r["conclui"] and r["situacoes"] else (None, False)


def propor(conta, mao, pedido=""):
    """O treino para começar: o que a pessoa tocou na mesa ou, sem isso, o lugar em que ela mais perde pontos."""
    jogados = recentes(conta)
    pontos, r = perdidos(jogados), mapa.resumir(jogados, False, mao)
    fraco, certo = onde_mais_perco(r)
    foco = pedido or fraco
    outra = r["taxa"]["zona"]
    ali = [p for p in pontos if no_foco(p, foco)] if foco else []
    return {"plano": plano(foco, mao, ali) if foco else None, "n": len(ali), "total": len(pontos), "escolhido": bool(pedido) and pedido != fraco, "certo": certo, "sem_lugar": r["sem_lugar"],
            "taxa": r["taxa"]["zonas"].get(foco) if foco else None, "por_bola": {"foco": outra, "texto": r["taxa"]["texto"]} if outra else None,
            "faltam": max(0, mapa.MINIMO_PARA_CONCLUIR - len(pontos)), "calor": {"lugares": [p.caiu for p in pontos if p.caiu], "zona": foco or ""},
            "por_zona": Counter(f for p in pontos for f in FOCOS if no_foco(p, f))}


def contar(pontos, foco):
    """(perdidos ali, pontos jogados). No treino de saque: (saques errados, saques). Fica de fora o que não dá para saber se foi ali ou não: a perda sem
    lugar visto e o saque que a imagem não pegou. Senão um vídeo pior de ver pareceria melhora."""
    sabe = (lambda p: p.saquei and p.viu_o_saque) if foco == SAQUE else (lambda p: p.ganhou or p.caiu or p.erro_de_saque)
    jogados = [p for p in pontos if p.ganhou is not None and sabe(p)]
    return sum(p.ganhou is False and no_foco(p, foco) for p in jogados), len(jogados)


def resultado(pontos, mao, foco, desde):
    """Quanto a pessoa perdia ali antes do treino e quanto perde depois, em cada 100 pontos jogados. Só diz que mudou quando a diferença não parece acaso.
    Conta sobre os pontos jogados, e não sobre os perdidos: senão perder mais em outro lugar pareceria melhora neste."""
    a, de = contar([p for p in pontos if desde - timedelta(days=JANELA) <= p.video.partida.data <= desde], foco)
    b, em = contar([p for p in pontos if p.video.partida.data > desde], foco)
    pct = lambda n, total: round(100 * n / total) if total >= MINIMO_JOGADO else None
    r = {"foco": foco, "nome": nome_do(foco, mao), "desde": desde, "era": pct(a, de), "ficou": pct(b, em), "antes": (a, de), "depois": (b, em), "situacao": "espera",
         "coisa": "saques" if foco == SAQUE else "pontos", "verbo": "errou" if foco == SAQUE else "perdeu ali"}
    r["escala"] = max(10, 2 * max(r["era"] or 0, r["ficou"] or 0))          # as duas barras na mesma medida, sem ficarem miúdas
    if r["era"] is None:
        return {**r, "titulo": "Sem como comparar", "texto": f"Para comparar, faltam vídeos de antes do treino: só há {de} {r['coisa']}."}
    if r["ficou"] is None:
        return {**r, "titulo": "Esperando as próximas partidas", "texto": f"Com mais {quantos(MINIMO_JOGADO - em, *(('saque seu', 'saques seus') if foco == SAQUE else ('ponto jogado', 'pontos jogados')))} em vídeo, dá para dizer se mudou."}
    if mapa.trocou_por_acaso(a, de, b, em) * EXIGENCIA >= 0.05:
        return {**r, "situacao": "acaso", "titulo": "Ainda não dá para dizer que mudou", "texto": "A diferença cabe no acaso. Mais partidas com vídeo deixam isso claro."}
    melhorou = b / em < a / de
    return {**r, "situacao": "melhorou" if melhorou else "piorou", "titulo": "Melhorou" if melhorou else "Piorou",
            "texto": "A diferença é grande demais para ser só acaso. O adversário também pesa: confira se eram do mesmo nível."}


def atual(conta):
    return Treino.objects.filter(dono=conta, terminou=None).first()


def andamento(t):
    """Como está a semana: os dias treinados, quantos faltam e se ela já acabou."""
    hoje = timezone.localdate()
    restam = (t.comecou + timedelta(days=DIAS) - hoje).days
    return {"feitos": len(t.feitos), "bolas": [n < len(t.feitos) for n in range(max(SESSOES, len(t.feitos)))], "hoje": hoje.isoformat() in t.feitos, "restam": restam, "acabou": restam <= 0, "sessoes": SESSOES}


def resultados(conta, mao):
    """Um por lugar treinado, contado desde a primeira vez. Escolher e não treinar não entra: não muda jogo."""
    desde = {}
    for t in Treino.objects.filter(dono=conta).order_by("comecou", "pk"):
        if t.feitos:
            desde.setdefault(t.foco, t.comecou)
    pontos = mapa.buscar(conta) if desde else []
    return [resultado(pontos, mao, foco, quando) for foco, quando in reversed(desde.items())]


def comecar(conta, foco):
    parar(conta)
    return Treino.objects.create(dono=conta, foco=foco)


def parar(conta):
    Treino.objects.filter(dono=conta, terminou=None).update(terminou=timezone.localdate())


def marcar_hoje(conta, fiz):
    t, hoje = atual(conta), timezone.localdate().isoformat()
    if t:
        t.feitos = sorted({*t.feitos, hoje} if fiz else {*t.feitos} - {hoje})
        t.save(update_fields=["feitos"])
