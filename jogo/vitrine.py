"""O vídeo de fundo da página inicial, com a análise por cima. Só aparece o que quem cuida do sistema escolheu com `manage.py vitrine`.
O vídeo fica em dados/vitrine, fora do código: nele aparecem pessoas, e cada instalação escolhe o seu."""
import json
import shutil
from collections import deque
from functools import lru_cache

from django.conf import settings
from django.http import Http404

from . import arquivos

ARQUIVOS = {"video.mp4": "video/mp4", "capa.jpg": "image/jpeg", "rali.json": "application/json"}
ANTES, DEPOIS = 0.7, 1.0                    # segundos do vídeo em volta do rali
DESFOQUE = 7


def versao():
    """0 sem vídeo escolhido; senão um número que muda quando o vídeo muda, para o navegador não misturar um com o outro."""
    if not all((settings.VITRINE / nome).is_file() for nome in ARQUIVOS):
        return 0
    return int((settings.VITRINE / "rali.json").stat().st_mtime)


def tirar():
    """Tira a pasta de uma vez. O Windows não deixa enquanto alguém está vendo o vídeo: aí nada muda."""
    velha = settings.VITRINE.with_name("vitrine-velha")
    shutil.rmtree(velha, ignore_errors=True)
    if settings.VITRINE.is_dir():
        settings.VITRINE.replace(velha)
        shutil.rmtree(velha, ignore_errors=True)


def servir(request, nome):
    """Aberto a quem não entrou: é a página inicial. Só os três arquivos escolhidos, nunca outro."""
    if nome not in ARQUIVOS or not versao():
        raise Http404
    r = arquivos.enviar(request, settings.VITRINE / nome, ARQUIVOS[nome])
    r["Cache-Control"] = "public, max-age=300"
    return r


@lru_cache(1)
def ler_modelo():
    from ultralytics import YOLO
    return YOLO(str(settings.AQUI / "yolo11n-seg.pt"))


def silhuetas(quadro, caixas, mudou):
    """A silhueta de cada jogador, vista de perto para o contorno sair fino. Devolve uma máscara de 0 a 1 por jogador.
    `mudou` diz onde a imagem se mexe: a câmera é parada, então quem não se mexe não está jogando."""
    import numpy as np
    saida = []
    for caixa in caixas:
        dele, outros, topo = np.zeros(quadro.shape[:2], np.float32), np.zeros(quadro.shape[:2], np.float32), caixa[1] + 0.05 * (caixa[3] - caixa[1])
        for folga in (1.25, 1.7, 1.05, 2.2):               # quando a cabeça fica de fora, olha de novo de outra distância e junta
            forma, mais = recortar(quadro, caixa, folga, mudou)
            dele, outros = np.maximum(dele, forma), np.maximum(outros, mais)
            mascara = dele * mudou * (1 - outros)          # quem uma das vezes foi visto como outra pessoa não entra
            linhas = np.flatnonzero(mascara.max(1) > 0.5)
            if len(linhas) and linhas[0] <= topo:
                break
        saida.append(mascara)
    return saida


def coincide(p, q):
    """Quanto duas caixas são a mesma, de 0 a 1."""
    w, h = min(p[2], q[2]) - max(p[0], q[0]), min(p[3], q[3]) - max(p[1], q[1])
    comum = max(0, w) * max(0, h)
    return comum / ((p[2] - p[0]) * (p[3] - p[1]) + (q[2] - q[0]) * (q[3] - q[1]) - comum)


def recortar(quadro, caixa, folga, mudou):
    """Duas máscaras: o jogador da caixa e quem está atrás dele."""
    import cv2
    import numpy as np
    (alto, largo), (x1, y1, x2, y2) = quadro.shape[:2], caixa
    dele, outros, lado = np.zeros((alto, largo), np.float32), np.zeros((alto, largo), np.float32), max(x2 - x1, y2 - y1) * folga
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    a, b = max(0, int(cx - lado / 2)), max(0, int(cy - lado / 2))
    c, d = min(largo, int(cx + lado / 2)), min(alto, int(cy + lado / 2))
    achado = ler_modelo()(quadro[b:d, a:c], classes=[0], conf=0.1, verbose=False, retina_masks=True, imgsz=640)[0]
    if achado.masks is None:
        return dele, outros
    formas, certezas, caixas = achado.masks.data.cpu().numpy() > 0.5, achado.boxes.conf.cpu().numpy(), achado.boxes.xyxy.cpu().numpy() + [a, b, a, b]
    notas = [coincide(c, caixa) * (certeza >= 0.25) for c, certeza in zip(caixas, certezas)]
    jogador = int(np.argmax(notas))
    if notas[jogador] <= 0.4:
        return dele, outros
    forma = formas[jogador]
    dele[b:d, a:c] = cv2.resize(forma.astype(np.float32), (c - a, d - b))
    mexe = cv2.resize(mudou[b:d, a:c], forma.shape[::-1])
    for i, outra in enumerate(formas):
        if i == jogador or not outra.any():
            continue
        # o braço ou a cabeça do jogador também aparecem como "outra pessoa": são pedaços grandes, ou em cima do corpo dele
        separada = certezas[i] >= 0.25 and outra.sum() < 0.35 * forma.sum() and (outra & forma).sum() < 0.15 * outra.sum()
        if separada or mexe[outra].mean() < 0.5:
            outros[b:d, a:c] = np.maximum(outros[b:d, a:c], cv2.resize(cv2.dilate(outra.astype(np.float32), np.ones((7, 7))), (c - a, d - b)))
    return dele, outros


def so_o_corpo(mascara):
    """Os pedaços grandes da silhueta: às vezes o tronco fica separado das pernas. Os pequenos costumam ser de quem está atrás."""
    import cv2
    import numpy as np
    quantas, partes, medidas, _ = cv2.connectedComponentsWithStats(cv2.erode((mascara > 0.5).astype(np.uint8), np.ones((5, 5))))
    if quantas < 2:
        return mascara * 0
    areas = medidas[1:, cv2.CC_STAT_AREA]
    corpo = np.isin(partes, 1 + np.flatnonzero(areas >= 0.3 * areas.max())).astype(np.uint8)
    return mascara * cv2.dilate(corpo, np.ones((9, 9)))


def cena_parada(cap, ini, fim):
    """O que fica quando os jogadores se mexem: a mediana de quadros espalhados pelo trecho. Quem assiste sentado faz parte dela."""
    import cv2
    import numpy as np
    quadros = []
    for f in np.linspace(ini, fim, 41).round().astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(f))
        ok, quadro = cap.read()
        if ok:
            quadros.append(quadro)
    return np.median(np.stack(quadros), 0).astype(np.uint8)


def mexeu(quadro, parada):
    """1 onde a imagem é diferente da cena parada. Fecha os buracos do corpo, que pode ter a cor do fundo."""
    import cv2
    import numpy as np
    diferente = (cv2.GaussianBlur(cv2.absdiff(quadro, parada), (0, 0), 1.5).max(2) > 22).astype(np.uint8)
    diferente = cv2.morphologyEx(diferente, cv2.MORPH_OPEN, np.ones((3, 3)))
    formas, _ = cv2.findContours(cv2.morphologyEx(diferente, cv2.MORPH_CLOSE, np.ones((13, 13))), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return cv2.drawContours(np.zeros(quadro.shape[:2], np.float32), formas, -1, 1, cv2.FILLED)


def quem_joga(cap, ini, fim, jogadores, parada, tamanho):
    """(número, quadro, silhuetas) de cada quadro do trecho. As silhuetas são uma camada para cada lado da mesa."""
    import cv2
    import numpy as np
    cap.set(cv2.CAP_PROP_POS_FRAMES, ini)
    lados, caixas = sorted({lado for f in range(ini, fim + 1) for lado in jogadores.get(str(f), {})}), {}
    for f in range(ini, fim + 1):
        ok, quadro = cap.read()
        if not ok:
            return
        quadro = quadro[:tamanho[0], :tamanho[1]]
        caixas = {lado: p["caixa"] for lado, p in jogadores.get(str(f), {}).items()} or caixas
        camadas = np.zeros((*tamanho, max(1, len(lados))), np.float32)
        for lado, mascara in zip(caixas, silhuetas(quadro, caixas.values(), mexeu(quadro, parada))):
            camadas[..., lados.index(lado)] = so_o_corpo(mascara)
        yield f, quadro, camadas


def firmes(itens):
    """Junta os dois jogadores numa silhueta só, comparando com os dois quadros de antes e os dois de depois: o que apareceu
    num quadro só é de quem assiste, e sai; o que faltou num quadro só é do jogador, e volta. Os dois primeiros e os dois
    últimos quadros só servem de comparação."""
    import cv2
    import numpy as np
    janela = deque(maxlen=5)
    for item in itens:
        janela.append(item)
        if len(janela) < 5:
            continue
        f, quadro, camadas = janela[2]
        vizinhos = [(abs(k - 2), janela[k][2]) for k in (0, 1, 3, 4)]
        # perto de onde o vizinho tem: o jogador anda um pouco de um quadro para o outro
        tem = sum((cv2.dilate(v, np.ones((12 * k + 9, 12 * k + 9))).reshape(v.shape) > 0.5).astype(np.uint8) for k, v in vizinhos) >= 3
        faltou = sum((v > 0.5).astype(np.uint8) for _, v in vizinhos) >= 3
        camadas = np.maximum(camadas * tem, faltou)
        yield f, quadro, np.max([so_o_corpo(camadas[..., k]) for k in range(camadas.shape[2])], 0).astype(np.float32)


def contorno(mascara):
    """A silhueta como uma lista de números x, y, x, y… para o navegador recortar."""
    import cv2
    import numpy as np
    formas, _ = cv2.findContours((cv2.GaussianBlur(mascara, (0, 0), 1.6) > 0.5).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    formas = [cv2.approxPolyDP(f, 1.1, True) for f in formas if cv2.contourArea(f) > 150]
    return [f.reshape(-1).tolist() for f in formas]


def fazer(video, avisar=lambda texto: None):
    """Recorta o rali com mais golpes, desfoca quem está em volta e guarda onde a análise viu a bola, os quiques e os golpes."""
    import cv2
    import numpy as np

    from estabilizar import em_paralelo
    from video import Gravador
    de = video.pasta
    achado, mesa, jogadores = (json.loads((de / nome).read_text()) for nome in ("pontos.json", "mesa.json", "jogadores.json"))
    rali = max(achado["pontos"], key=lambda r: len(r["batidas"]))
    cap = cv2.VideoCapture(str(de / "clip.mp4"))
    fps, total = cap.get(cv2.CAP_PROP_FPS), int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    largo, alto = int(cap.get(3)) // 2 * 2, int(cap.get(4)) // 2 * 2
    ini, fim = max(2, rali["ini"] - round(ANTES * fps)), min(total - 3, rali["fim"] + round(DEPOIS * fps))      # sobram dois de cada lado para `firmes`
    parada = cena_parada(cap, ini, fim)[:alto, :largo]
    tampo = np.zeros((alto, largo), np.float32)
    cv2.fillPoly(tampo, [np.int32(mesa["pontos"][:4])], 1)
    tampo = cv2.dilate(tampo, np.ones((9, 9)))
    tampo = np.maximum(tampo, np.roll(tampo, round(alto * 0.02), 0))          # a borda do tampo
    nova = settings.VITRINE.with_name("vitrine-nova")
    shutil.rmtree(nova, ignore_errors=True)
    nova.mkdir(parents=True)
    pessoas, saida = [], Gravador(str(nova / "video.mp4"), fps, largo, alto)

    def tratar(item):
        f, quadro, juntos = item
        # o fundo é desfocado sem as cores dos jogadores, para não ficar uma sombra em volta deles
        fora = 1 - cv2.dilate(juntos, np.ones((5, 5)))
        borrado = cv2.GaussianBlur(quadro * fora[..., None], (0, 0), DESFOQUE) / np.maximum(cv2.GaussianBlur(fora, (0, 0), DESFOQUE), 0.02)[..., None]
        nitido = cv2.GaussianBlur(np.maximum(juntos, tampo), (0, 0), 1.2)[..., None]
        return f, np.clip(quadro * nitido + borrado * (1 - nitido), 0, 255).astype(np.uint8), contorno(juntos)

    for f, pronto, contornos in em_paralelo(tratar, firmes(quem_joga(cap, ini - 2, fim + 2, jogadores, parada, (alto, largo)))):
        saida.write(cv2.cvtColor(pronto, cv2.COLOR_BGR2RGB))
        if f == (rali["ini"] + rali["fim"]) // 2:
            cv2.imwrite(str(nova / "capa.jpg"), pronto, [cv2.IMWRITE_JPEG_QUALITY, 82])
        pessoas.append(contornos)
        if len(pessoas) % 40 == 0:
            avisar(f"{len(pessoas)} de {fim - ini + 1} quadros")
    saida.release()
    hora = lambda q: round((q - ini) / fps, 3)
    dados = {
        "largura": largo, "altura": alto, "fps": round(fps, 3), "dura": round(len(pessoas) / fps, 3),
        "mesa": [[round(v) for v in p] for p in mesa["pontos"]],
        "bola": [[hora(int(q)), round(x), round(y)] for q, (x, y) in achado["posicoes"].items() if ini <= int(q) <= fim],
        "golpes": [hora(q) for q, _ in rali["batidas"]], "saque": rali.get("saca") is not None,
        # onde quicou no vídeo e no tampo visto de cima; `visto` falso: a bola estava escondida e o lugar é conta
        "quiques": [{"t": hora(q["quadro"]), "c": round(min(1, max(0, q["x"] / 2.74)), 3), "l": round(min(1, max(0, 1 - q["y"] / 1.525)), 3),
                     "lado": q["lado"], "visto": q["visto"]} for q in rali["quiques"] if q["x"] is not None],
        "pessoas": pessoas}
    (nova / "rali.json").write_text(json.dumps(dados, separators=(",", ":")))
    (nova / "origem.txt").write_text(str(video.pk))                            # se esse vídeo for apagado, este trecho some junto
    tirar()
    nova.replace(settings.VITRINE)
