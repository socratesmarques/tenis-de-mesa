"""O vídeo de fundo da página inicial, com a análise por cima. Só aparece o que quem cuida do sistema escolheu com `manage.py vitrine`.
O vídeo fica em dados/vitrine, fora do código: nele aparecem pessoas, e cada instalação escolhe o seu."""
import json
import shutil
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


def silhuetas(quadro, caixas):
    """A silhueta de cada jogador, vista de perto para o contorno sair fino. Devolve uma máscara de 0 a 1 por jogador."""
    import cv2
    import numpy as np
    alto, largo = quadro.shape[:2]
    saida, modelo = [], ler_modelo()
    for x1, y1, x2, y2 in caixas:
        lado = max(x2 - x1, y2 - y1) * 1.25
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        a, b = max(0, int(cx - lado / 2)), max(0, int(cy - lado / 2))
        c, d = min(largo, int(cx + lado / 2)), min(alto, int(cy + lado / 2))
        achado = modelo(quadro[b:d, a:c], classes=[0], verbose=False, retina_masks=True, imgsz=640)[0]
        mascara = np.zeros((alto, largo), np.float32)
        if achado.masks is not None:
            quais, melhor = achado.boxes.xyxy.cpu().numpy(), (0, None)
            for i, (u1, v1, u2, v2) in enumerate(quais):         # a pessoa do recorte que mais coincide com a caixa do jogador
                w, h = min(u2 + a, x2) - max(u1 + a, x1), min(v2 + b, y2) - max(v1 + b, y1)
                comum = max(0, w) * max(0, h)
                tudo = (u2 - u1) * (v2 - v1) + (x2 - x1) * (y2 - y1) - comum
                melhor = max(melhor, (comum / tudo, i), key=lambda m: m[0])
            if melhor[0] > 0.4:
                m = achado.masks.data[melhor[1]].cpu().numpy().astype(np.float32)
                mascara[b:d, a:c] = cv2.resize(m, (c - a, d - b))
        saida.append(mascara)
    return saida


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
    ini, fim = max(0, rali["ini"] - round(ANTES * fps)), min(total - 1, rali["fim"] + round(DEPOIS * fps))
    cap.set(cv2.CAP_PROP_POS_FRAMES, ini)
    tampo = np.zeros((alto, largo), np.float32)
    cv2.fillPoly(tampo, [np.int32(mesa["pontos"][:4])], 1)
    tampo = cv2.dilate(tampo, np.ones((9, 9)))
    tampo = np.maximum(tampo, np.roll(tampo, round(alto * 0.02), 0))          # a borda do tampo
    nova = settings.VITRINE.with_name("vitrine-nova")
    shutil.rmtree(nova, ignore_errors=True)
    nova.mkdir(parents=True)
    pessoas, saida = [], Gravador(str(nova / "video.mp4"), fps, largo, alto)

    def quadros():
        caixas = {}
        for f in range(ini, fim + 1):
            ok, quadro = cap.read()
            if not ok:
                return
            quadro = quadro[:alto, :largo]
            caixas = {l: p["caixa"] for l, p in jogadores.get(str(f), {}).items()} or caixas
            yield f, quadro, silhuetas(quadro, caixas.values())

    def tratar(item):
        f, quadro, cada = item
        juntos = np.clip(sum(cada, np.zeros((alto, largo), np.float32)), 0, 1)
        # o fundo é desfocado sem as cores dos jogadores, para não ficar uma sombra em volta deles
        fora = 1 - cv2.dilate(juntos, np.ones((5, 5)))
        borrado = cv2.GaussianBlur(quadro * fora[..., None], (0, 0), DESFOQUE) / np.maximum(cv2.GaussianBlur(fora, (0, 0), DESFOQUE), 0.02)[..., None]
        nitido = cv2.GaussianBlur(np.maximum(juntos, tampo), (0, 0), 1.2)[..., None]
        return f, np.clip(quadro * nitido + borrado * (1 - nitido), 0, 255).astype(np.uint8), [c for m in cada for c in contorno(m)]

    for f, pronto, contornos in em_paralelo(tratar, quadros()):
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
        "golpes": [hora(q) for q, _ in rali["batidas"]],
        # onde quicou no vídeo e no tampo visto de cima; `visto` falso: a bola estava escondida e o lugar é conta
        "quiques": [{"t": hora(q["quadro"]), "c": round(min(1, max(0, q["x"] / 2.74)), 3), "l": round(min(1, max(0, 1 - q["y"] / 1.525)), 3),
                     "lado": q["lado"], "visto": q["visto"]} for q in rali["quiques"] if q["x"] is not None],
        "pessoas": pessoas}
    (nova / "rali.json").write_text(json.dumps(dados, separators=(",", ":")))
    (nova / "origem.txt").write_text(str(video.pk))                            # se esse vídeo for apagado, este trecho some junto
    tirar()
    nova.replace(settings.VITRINE)
