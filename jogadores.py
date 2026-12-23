"""Acha os dois jogadores (ESQUERDA/DIREITA). Salva jogadores.json."""
import sem_wmi  # noqa: F401  (primeiro de todos)
import json, os, sys, threading
import cv2
import numpy as np
import ao_vivo
from estabilizar import em_paralelo


def candidatos(caixas, pontos_mesa, fundo=False):
    """Quem pode ser o jogador de cada lado: as pessoas perto da ponta da mesa. {lado: [número da caixa]}, da maior para a menor.
    Câmera atrás (`fundo`): separa em PERTO/LONGE pela altura dos pés em relação à rede."""
    xs = [p[0] for p in pontos_mesa[:4]]
    esq, dir_ = min(xs), max(xs)
    larg, folga = dir_ - esq, 1.6 if fundo else 0.8
    lados = {}
    for i, (x1, y1, x2, y2) in enumerate(caixas):
        cx = (x1 + x2) / 2
        if not esq - folga * larg <= cx <= dir_ + folga * larg:
            continue                                   # fundo da imagem, reflexos e árbitros nas laterais
        if fundo:
            lado = "PERTO" if y2 > (pontos_mesa[4][1] + pontos_mesa[5][1]) / 2 + 0.3 * larg else "LONGE"
        else:
            lado = "ESQUERDA" if cx < (esq + dir_) / 2 else "DIREITA"
        lados.setdefault(lado, []).append(i)
    return {lado: sorted(quais, key=lambda i: -tamanho(caixas[i])) for lado, quais in lados.items()}


def tamanho(caixa):
    return (caixa[2] - caixa[0]) * (caixa[3] - caixa[1])


def escolher(caixas, pontos_mesa, fundo=False):
    """Numa imagem só, sem saber o que veio antes: a maior pessoa de cada lado."""
    return {lado: quais[0] for lado, quais in candidatos(caixas, pontos_mesa, fundo).items()}


def seguir(quadros, larg):
    """A mesma pessoa do começo ao fim. `quadros`: por busca, as caixas que podem ser o jogador. Devolve a caixa escolhida em
    cada uma, ou None. Ganha o caminho de pessoas grandes com menos pulos: um espectador que aparece maior por um instante
    não leva o nome, e quando o jogador sai da imagem é melhor ninguém do que o juiz sentado."""
    maiores = [max(map(tamanho, q)) for q in quadros if q]
    if not maiores:
        return [None] * len(quadros)
    comum, VAZIO, PULO, SAIR = float(np.median(maiores)), -0.9, 5.0, 1.5
    nota, voltar = [0.0], []                           # a última posição de cada lista é "ninguém"
    antes = []
    for q in quadros:
        aqui, de_onde = [], []
        for c in q:
            passos = [n - min(PULO, 12 * max(0, abs(c[0] + c[2] - a[0] - a[2]) / 2 / larg - 0.12)) for n, a in zip(nota, antes)] + [nota[-1] - SAIR]
            k = int(np.argmax(passos))
            aqui.append(passos[k] + min(0.4, float(np.log(max(1.0, tamanho(c)) / comum))))
            de_onde.append(k if k < len(antes) else -1)
        passos = [n - SAIR for n in nota[:-1]] + [nota[-1]]
        k = int(np.argmax(passos))
        aqui.append(passos[k] + VAZIO)
        de_onde.append(k if k < len(antes) else -1)
        voltar.append(de_onde)
        nota, antes = aqui, q
    k, escolhidas = int(np.argmax(nota)), []
    if k == len(antes):
        k = -1
    for q, de_onde in zip(reversed(quadros), reversed(voltar)):
        escolhidas.append(q[k] if k >= 0 else None)
        k = de_onde[k]
    return escolhidas[::-1]


def suavizar(saida):
    """Preenche os quadros entre duas buscas, para o nome andar junto com o jogador."""
    vistos = sorted(saida)
    for a, b in zip(vistos, vistos[1:]):
        for n in range(a + 1, b):
            t = (n - a) / (b - a)
            saida[n] = {lado: {"caixa": [u + (v - u) * t for u, v in zip(p["caixa"], saida[b].get(lado, p)["caixa"])]}
                        for lado, p in saida[a].items()}
    return dict(sorted(saida.items()))


def so_caixas():
    """O modelo que acha as pessoas, sem a parte que desenha a silhueta: é quase metade da conta, e aqui só a caixa interessa."""
    from ultralytics import YOLO
    from ultralytics.nn.modules.head import Detect
    m = YOLO(os.path.join(os.path.dirname(os.path.abspath(__file__)), "yolo11n-seg.pt"))
    m.model.model[-1].__class__ = Detect               # a silhueta é feita por cima das caixas: sem ela, as caixas saem iguais
    m.task = m.model.task = "detect"
    return m


def procurar(quadros):
    """(n, quadro) em (n, quadro, caixas das pessoas), na ordem. No processador, uma pessoa por núcleo olhando um quadro cada
    termina na metade do tempo de seis olhando o mesmo, com as mesmas caixas."""
    import torch
    cada, so_um = threading.local(), torch.cuda.is_available()

    def olhar(par):
        n, quadro = par
        if not hasattr(cada, "modelo"):
            cada.modelo = so_caixas()
            cada.modelo(quadro, classes=[0], verbose=False)    # a primeira vez prepara tudo, e liga todos os núcleos de novo
        if not so_um:
            torch.set_num_threads(1)
        return n, quadro, cada.modelo(quadro, classes=[0], verbose=False)[0].boxes.xyxy.cpu().numpy().tolist()

    return map(olhar, quadros) if so_um else em_paralelo(olhar, quadros)


def main(video, quieto=False):
    with open("mesa.json") as f:
        mesa = json.load(f)
    cap = cv2.VideoCapture(video)
    total, fundo, vistos = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), mesa.get("vista") == "fundo", {}
    passo = max(2, round((cap.get(cv2.CAP_PROP_FPS) or 30) / 10))      # 10 vezes por segundo

    def alguns():
        n = 0
        while cap.grab():
            if n % passo == 0:                         # só abre as imagens que vai olhar
                ok, quadro = cap.retrieve()
                if not ok:
                    return
                yield n, quadro
            n += 1

    for n, quadro, caixas in procurar(alguns()):
        vistos[n] = {lado: [caixas[i] for i in quais[:5]] for lado, quais in candidatos(caixas, mesa["pontos"], fundo).items()}
        ao_vivo.mostrar(quadro, caixas=[lado[0] for lado in vistos[n].values() if lado])
        if len(vistos) % 10 == 0 and not quieto:
            print(f"progresso {n}/{total}", flush=True)
    xs, saida = [p[0] for p in mesa["pontos"][:4]], {n: {} for n in vistos}
    for lado in ("PERTO", "LONGE") if fundo else ("ESQUERDA", "DIREITA"):
        for n, caixa in zip(vistos, seguir([v.get(lado, []) for v in vistos.values()], max(xs) - min(xs))):
            if caixa:
                saida[n][lado] = {"caixa": caixa}
    with open("jogadores.json", "w") as f:
        json.dump(suavizar(saida), f)
    print("Salvo em jogadores.json")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "clip.mp4", "--quieto" in sys.argv)
