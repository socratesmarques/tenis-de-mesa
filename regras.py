"""Lê a partida pelas regras do saque: dois saques para cada um, um a um depois do 10 a 10, e em cada set começa o outro. Quem sacou é das coisas
que a imagem mostra melhor, então a ordem dos saques denuncia o trecho que não foi ponto, o ponto que faltou e o saque mal visto.
Não inventa nada: só diz qual é a explicação mais simples para o que foi visto, e quanto a mais custaria a explicação contrária."""
from functools import lru_cache
import numpy as np

# quanto custa supor cada coisa: saque mal visto, ponto que faltou, rali que não valeu, trecho de um ou dois toques que não valeu, vídeo que começa no
# meio do set. Bola lenta com o saque do outro logo depois (`devolvida`) é o contrário: o que custa é supor que valeu
ERROU, FALTOU, NAO_VALEU, POUCOS, DEVOLVIDA, NO_MEIO, PERDEU_A_CONTA = 2.5, 2.5, 5.0, 1.0, -0.5, 1.5, 6.0
CERTO = 30.0                                               # contrariar o que a pessoa disse: só se nada mais explicar
DE_QUEM_SACA = 2.5                                         # a bola é devolvida por quem não vai sacar: vinda de quem ia sacar, foi ele sacando
CONFIAVEL, MINIMO = 0.85, 10                               # em que parte dos saques a ordem precisa bater, e em quantos, para ela poder desmentir um trecho
PONTOS = 40                                                # num set: daí em diante a ordem é a mesma


def vez(n):
    """0 se o ponto n do set (a partir de 0) é de quem abriu sacando; 1 se é do outro."""
    return (n // 2 if n < 20 else n) % 2


def quem_sacou(p):
    """O jogador que sacou: 0 é quem começou o vídeo na ponta 0, esteja onde estiver agora. None se não se viu."""
    return None if p.get("saca") is None else p["saca"] ^ bool(p.get("trocado"))


def poucos_toques(p):
    """O que sobra na imagem quando alguém só devolve a bola a quem vai sacar."""
    vistos = [q["lado"] for q in p.get("quiques", ()) if q.get("visto", True)]
    return len(p.get("batidas", ())) <= 2 or sum(a != b for a, b in zip(vistos, vistos[1:])) <= 1


@lru_cache(None)
def passagem(vira, visto):
    """Custo de ir de um estado a outro entre dois trechos. Estado: 2 * pontos já jogados no set + quem abriu sacando. `vira`: os dois trocaram de
    lado aqui; `visto`: dá para ver as trocas de lado neste vídeo (senão, um set novo pode começar sem aviso)."""
    m = np.full((2 * PONTOS, 2 * PONTOS), PERDEU_A_CONTA)
    for n in range(PONTOS):
        for abriu in (0, 1):
            de = 2 * n + abriu
            if not vira or n == 0 or 5 <= n <= 9:          # o mesmo set continua. Com troca de lado, só no decisivo, aos 5 pontos
                for k in range(min(3, PONTOS - n)):
                    m[de, 2 * (n + k) + abriu] = min(m[de, 2 * (n + k) + abriu], FALTOU * k)
            if vira or not visto and n >= 11:              # começa outro set. Sem ver a troca, `abriu` é um lado da mesa: muda a pessoa e muda o lado
                outro = 1 - abriu if visto else abriu
                for k in range(3):
                    m[de, 2 * k + outro] = min(m[de, 2 * k + outro], FALTOU * (k + min(2, max(0, 11 - n))) + (0 if vira else 0.5))
            if not visto and 5 <= n <= 9:                  # no set decisivo, quem saca passa a aparecer do outro lado
                m[de, 2 * n + 1 - abriu] = min(m[de, 2 * n + 1 - abriu], 2.0)
    return m


def ler(pontos, comeco=0):
    """Para cada trecho: {"esperado": quem devia sacar (0 ou 1), "ponto": ele cabe na conta?, "folga": quanto a explicação contrária custaria a mais,
    "faltaram": pontos que parecem faltar antes dele, "no_set": quantos já houve no set}. "certo" e "saque_certo" num trecho: a pessoa disse que
    foi ponto, ou quem sacou. `comeco`: pontos já jogados no set quando o vídeo começa, se se souber."""
    if not pontos:
        return []
    visto = any(p.get("trocado") is not None for p in pontos)
    saques, S = [quem_sacou(p) for p in pontos], 2 * PONTOS
    de_quem = np.array([abriu ^ vez(n) for n in range(PONTOS) for abriu in (0, 1)])
    depois = np.array([2 * min(n + 1, PONTOS - 2 + (n + 1) % 2) + abriu for n in range(PONTOS) for abriu in (0, 1)])       # o último par se repete
    errado = [(CERTO if p.get("saque_certo") else ERROU) * (de_quem != s) if s is not None else np.zeros(S) for p, s in zip(pontos, saques)]
    sobra = [CERTO if p.get("certo") else DEVOLVIDA if p.get("devolvida") else POUCOS if poucos_toques(p) else NAO_VALEU for p in pontos]
    sobra = [c + (DE_QUEM_SACA * (de_quem == s) if s is not None else 0.0) for c, s in zip(sobra, saques)]
    passar = [passagem(bool(a.get("trocado")) != bool(b.get("trocado")), visto) for a, b in zip(pontos, pontos[1:])]
    vem_de = np.where(depois == np.arange(S)[:, None], 0.0, np.inf)        # quem leva a cada estado contando um ponto
    antes, volta = [np.array([0.0 if n == comeco else NO_MEIO for n in range(PONTOS) for _ in (0, 1)])], []
    for i in range(len(pontos)):
        como_nada, chegando = antes[i] + sobra[i], antes[i] + errado[i] + vem_de
        melhor = chegando.argmin(axis=1)
        como_ponto = chegando[np.arange(S), melhor]
        ponto = como_ponto < como_nada
        fim = np.where(ponto, como_ponto, como_nada)
        volta.append((np.where(ponto, melhor, np.arange(S)), ponto, fim))
        if i < len(passar):
            antes.append((fim[:, None] + passar[i]).min(axis=0))
    dali = [np.zeros(S)]                                   # o menor custo do que ainda vem, de trás para a frente
    for i in range(len(pontos) - 1, 0, -1):
        aqui = np.minimum(dali[0][depois] + errado[i], dali[0] + sobra[i])
        dali.insert(0, (passar[i - 1] + aqui[None]).min(axis=1))
    saida, s = [None] * len(pontos), None
    for i in range(len(pontos) - 1, -1, -1):
        veio, foi_ponto, fim = volta[i]
        s = int(np.argmin(fim)) if s is None else s
        de, ponto = int(veio[s]), bool(foi_ponto[s])
        como_ponto, como_nada = (antes[i] + errado[i] + dali[i][depois]).min(), (antes[i] + sobra[i] + dali[i]).min()
        saida[i] = {"esperado": int(de_quem[de]), "ponto": ponto, "folga": round(float(abs(como_ponto - como_nada)), 2), "faltaram": 0, "no_set": de // 2}
        if i:
            custos = volta[i - 1][2] + passar[i - 1][:, de]
            s = int(np.argmin(custos))
            mesmo_set = de // 2 >= s // 2
            saida[i]["faltaram"] = max(0, de // 2 - s // 2) if mesmo_set else de // 2
        else:
            saida[i]["faltaram"] = 0
    return saida


def confianca(pontos, leitura):
    """(em que parte dos saques vistos a ordem bate, quantos são). Só entram os trechos que a leitura conta como ponto."""
    vistos = [quem_sacou(p) == l["esperado"] for p, l in zip(pontos, leitura) if l["ponto"] and quem_sacou(p) is not None]
    return (sum(vistos) / len(vistos) if vistos else 0.0), len(vistos)
