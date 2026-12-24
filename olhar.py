"""Primeira olhada no vídeo, em segundos: onde está a mesa e quem aparece perto dela, para a pessoa conferir
antes da análise longa. Gera olhar.json, olhar_mesa.jpg (sem jogadores), olhar_jogo.jpg e momento_N.jpg, os
momentos do vídeo inteiro que a pessoa pode percorrer na tela.

    python olhar.py jogo.mp4        (sai com o código 1 se não conseguir ler o vídeo)"""
import sem_wmi  # noqa: F401  (primeiro de todos)
import glob, json, os, sys
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
from achar_mesa import LARG, achar_pontas, cruzar, em_volta, encaixe, linha_na_borda, linhas_brancas, montar, procurar
import ao_vivo
from estabilizar import Cena, em_paralelo, levar, mais_tipico, pequeno
from jogadores import escolher, so_caixas

MOMENTOS = 24
SOBRA = 6             # erro máximo, em pixels, para o desenho ter as medidas de uma mesa de verdade
LINHA = 0.45          # em cada lado, a linha branca precisa aparecer em pelo menos esta parte


def reduzir(q, lado=1920):
    """O mesmo tamanho do clip.mp4 do rastrear.py: no máximo 1920 no lado maior, medidas pares."""
    a, l = q.shape[:2]
    k = min(1.0, lado / max(a, l))
    return cv2.resize(q, (round(l * k / 2) * 2, round(a * k / 2) * 2), interpolation=cv2.INTER_AREA) if k < 1 else q


def pessoas(quadro, modelo):
    r = modelo(quadro, classes=[0], verbose=False)[0]
    return [[round(v) for v in c] for c in r.boxes.xyxy.cpu().numpy().tolist()]


def espalhados(video):
    """Momentos do vídeo inteiro: (segundos, quadro). Também devolve os quadros por segundo e a duração."""
    cap = cv2.VideoCapture(video)
    total, fps = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), cap.get(cv2.CAP_PROP_FPS) or 30
    achados = []
    if total >= 10:
        for i in np.unique(np.linspace(total * 0.01, total * 0.99, MOMENTOS).astype(int)):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
            ok, q = cap.read()
            if ok:
                achados.append((i / fps, reduzir(q)))
                ao_vivo.mostrar(achados[-1][1])
    if not achados:
        sys.exit("Não consegui ler esse arquivo de vídeo.")
    return achados, fps, total / fps


def da_mesma_camera(momentos):
    """Só os momentos da câmera que aparece na maior parte do vídeo, todos vistos da mesma posição. É o mesmo critério
    do estabilizar.py: o que fica de fora aqui também não entra na análise."""
    cena = Cena(momentos[mais_tipico(np.array([pequeno(q) for _, q in momentos]))][1])
    juntos = [(t, levar(q, H)) for (t, q), H in zip(momentos, em_paralelo(cena.alinhar, [q for _, q in momentos])) if H is not None]
    return juntos if len(juntos) >= 3 else momentos


def achar(img, momentos):
    """(nota, cantos) da mesa, ou (0, None) quando é melhor perguntar à pessoa.
    Cada desenho achado é provado em todos os momentos: a linha branca tem de aparecer nos 4 lados (um jogador na frente
    esconde um pedaço num momento, não em todos) e a forma tem de ser a de uma mesa. Procura primeiro na imagem sem
    jogadores e, se não convencer, em momentos soltos."""
    k = min(1.0, LARG / img.shape[1])
    menor = lambda q: cv2.resize(q, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else q
    img, momentos = menor(img), [menor(q) for q in momentos]
    brancos, tam = [linhas_brancas(q) for q in momentos], (img.shape[1], img.shape[0])
    lados = lambda q, alcance: [[linha_na_borda(b, q[i], q[(i + 1) % 4], q.mean(0), alcance) for i in range(4)] for b in brancos]

    def ver(imagem):
        q = procurar(imagem)[1]
        if q is None:
            return 0, None
        q = em_volta(np.float64(q))
        for alcance in (9, 5, 3):                      # encosta cada lado na linha branca vista em todos os momentos
            retas = []
            for vistos in zip(*lados(q, alcance)):
                pontos = [p for p, quanto in vistos if quanto > 0.4]
                if not pontos:
                    return 0, None
                retas.append(cv2.fitLine(np.float32(np.concatenate(pontos)), cv2.DIST_HUBER, 0, 0.01, 0.01).ravel())
            novo = np.array([cruzar(retas[i - 1], retas[i]) for i in range(4)])
            if not np.isfinite(novo).all() or np.abs(novo - q).max() > 60:
                break
            q = novo
        linha = np.percentile([[quanto for _, quanto in vistos] for vistos in lados(q, 3)], 75, axis=0).min()
        return (float(linha), q / k) if linha >= LINHA and encaixe(achar_pontas(q, tam), tam) <= SOBRA else (0, None)

    melhor = ver(img)
    soltos = momentos[1::max(1, len(momentos) // 6)][:6]
    while soltos and melhor[0] < 0.6:
        with ThreadPoolExecutor(3) as grupo:
            melhor = max([melhor, *grupo.map(ver, soltos[:3])], key=lambda r: r[0])
        soltos = soltos[3:]
    return melhor


def ponta_dos_jogadores(cantos, pessoas_por_momento):
    """De que lados da mesa os dois jogam: 0 se for cantos[0]-cantos[1] e o lado oposto, 1 se for a outra dupla, None se não ficar claro.
    Uma câmera de TV com muito zoom, atrás de um jogador, desenha a mesa igual a um celular perto dela, de lado: pelos 4 cantos não dá para
    separar as duas. Quem joga fica do lado de fora de uma ponta, com o outro na ponta oposta."""
    q, votos = np.float64(cantos), [0, 0]
    centro = q.mean(0)

    def fora(p, i):
        a, d = q[i], q[(i + 1) % 4] - q[i]
        lado = lambda x: d[0] * (x[1] - a[1]) - d[1] * (x[0] - a[0])
        return lado(p) * lado(centro) < 0
    largo = np.ptp(q[:, 0])
    for caixas in pessoas_por_momento:
        # o meio do corpo fica perto da altura da mesa: é ele que diz para que lado dela a pessoa está. Juiz e público ficam longe ou são menores
        perto = [c for c in caixas if abs((c[0] + c[2]) / 2 - centro[0]) < 1.6 * largo]
        dois = [((c[0] + c[2]) / 2, (c[1] + c[3]) / 2) for c in sorted(perto, key=lambda c: (c[0] - c[2]) * (c[3] - c[1]))[:2]]
        if len(dois) < 2:
            continue
        opostos = [any(fora(a, i) and fora(b, i + 2) for a, b in (dois, dois[::-1])) for i in (0, 1)]
        if opostos[0] != opostos[1]:
            votos[opostos[1]] += 1
    return None if max(votos) < 3 or max(votos) < 3 * min(votos) else int(votos[1] > votos[0])


def main(video):
    todos, fps, duracao = espalhados(video)
    momentos = da_mesma_camera(todos)
    img = np.median(np.stack([q for _, q in momentos]), axis=0).astype(np.uint8)        # os jogadores somem e a mesa fica
    a, l = img.shape[:2]
    nota, cantos = achar(img, [q for _, q in momentos])
    mesa = montar(cantos, (l, a)) if cantos is not None else None

    modelo, melhor = so_caixas(), None
    vistas = [pessoas(q, modelo) for _, q in momentos[:10]] if mesa else []
    if mesa:
        p = mesa["pontos"]
        em_ordem = [p[0], p[3], p[2], p[1]]            # os 2 primeiros são uma ponta
        if ponta_dos_jogadores(em_ordem, vistas) == 1:
            mesa = montar(em_ordem[1:] + em_ordem[:1], (l, a), True)
    for n, (t, q) in enumerate(momentos[:8]):          # do começo, antes de trocarem de lado, até achar os dois jogadores
        caixas = vistas[n] if mesa else []
        dois = [caixas[k] for k in escolher(caixas, mesa["pontos"], mesa.get("vista") == "fundo").values()] if mesa else []
        if melhor is None or len(dois) > len(melhor[1]):
            melhor = q, dois, t
        if len(dois) == 2 or not mesa:
            break
    for velho in glob.glob("momento_*.jpg"):
        os.remove(velho)
    for n, (_, q) in enumerate(momentos):
        cv2.imwrite(f"momento_{n}.jpg", reduzir(q, 1280), [cv2.IMWRITE_JPEG_QUALITY, 80])
    cv2.imwrite("olhar_mesa.jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])
    cv2.imwrite("olhar_jogo.jpg", melhor[0], [cv2.IMWRITE_JPEG_QUALITY, 88])
    p = mesa["pontos"] if mesa else None
    with open("olhar.json", "w") as f:
        json.dump({"largura": l, "altura": a, "fps": round(fps, 3), "duracao": round(duracao, 1),
                   # em volta da mesa; os 2 primeiros são uma ponta (o lado de 1,525 m)
                   "cantos": [p[0], p[3], p[2], p[1]] if p else None,
                   "confianca": round(float(nota), 3) if p else 0, "jogadores": melhor[1], "jogo_em": round(melhor[2], 1),
                   "momentos": [round(t, 1) for t, _ in momentos], "de_fora": len(todos) - len(momentos)}, f)


if __name__ == "__main__":
    main(sys.argv[1])
