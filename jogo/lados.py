"""De que lado da mesa eu estou em cada momento. Lado 1: perto da câmera ou esquerda; lado 2: fundo ou direita.
Troca-se de lado a cada set e, no último set possível, quando alguém chega a 5 pontos."""


def trocas(numero, meus, dele, melhor_de):
    """Quantas trocas de lado já houve desde o começo da partida."""
    return numero - 1 + (numero == melhor_de and max(meus, dele) >= 5)


def meu_lado(no_comeco, comeco, agora, melhor_de):
    """comeco e agora: (set, meus pontos, pontos dele). no_comeco: meu lado quando o vídeo começa."""
    mudou = trocas(*agora, melhor_de) - trocas(*comeco, melhor_de)
    return no_comeco if mudou % 2 == 0 else 3 - no_comeco
