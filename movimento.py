"""EXPERIMENTAL. Como cada jogador se mexe durante os pontos: onde fica, quanto anda de lado, a que distância da mesa joga e se volta ao lugar
depois de bater. Sai das caixas que o jogadores.py já achou, sem olhar o vídeo de novo: custa um segundo. As distâncias são aproximadas: saem
de onde os pés tocam o chão na imagem. Com --postura, um modelo de pose mede também o joelho e o tronco: pesa mais e por isso só roda a pedido.
Uso, na pasta do vídeo: python movimento.py [--postura]"""
import sem_wmi  # noqa: F401  (primeiro de todos)
import json, os, sys
import numpy as np
from trajeto import Camera

COMP, LARG = 2.74, 1.525
LONGE = 6.0                                                # metros da mesa: mais do que isto é erro de medida ou outra pessoa
VOLTOU, SAIU = 0.35, 0.5                                   # metros do lugar em que jogou aquele ponto: voltou a ele; saiu dele
CHAO = -0.76                                               # metros, contados do tampo


def pes_no_chao(camera):
    """Função que diz onde a pessoa pisa, em metros, contados na mesa: (ao longo dela, na largura). None: acima do horizonte."""
    volta = camera.R.T @ np.linalg.inv(camera.K)

    def onde(caixa):
        rumo = volta @ [(caixa[0] + caixa[2]) / 2, caixa[3], 1]
        if rumo[2] >= -1e-6:
            return None
        return tuple((camera.lugar + (CHAO - camera.lugar[2]) / rumo[2] * rumo)[:2])
    return onde


def alisar(v, n):
    """Mediana de n quadros em volta de cada um, sem contar os que faltam."""
    if len(v) < 2:
        return v
    cheio = np.pad(v, ((n // 2, n - 1 - n // 2), (0, 0)), constant_values=np.nan)
    janelas = np.lib.stride_tricks.sliding_window_view(cheio, n, axis=0)
    ha = ~np.isnan(janelas).all(axis=2)
    saida = np.full(v.shape, np.nan)
    saida[ha] = np.nanmedian(janelas[ha], axis=1)
    return saida


def lugares(ponto, jogadores, onde, lado, nome, fps):
    """[(distância da ponta da mesa, lugar na largura)] em metros, um por quadro do ponto; NaN quando o jogador não aparece."""
    v = np.full((ponto["fim"] - ponto["ini"] + 1, 2), np.nan)
    for n in range(len(v)):
        quem = jogadores.get(str(ponto["ini"] + n), {}).get(nome)
        aqui = quem and onde(quem["caixa"])
        if aqui:
            d = -aqui[0] if lado == 0 else aqui[0] - COMP
            if -1 < d < LONGE and -LONGE < aqui[1] < LARG + LONGE:
                v[n] = d, aqui[1] if lado == 0 else LARG - aqui[1]             # para os dois, a largura conta a partir da mesma mão
    return alisar(v, max(3, round(0.3 * fps) | 1))


def medir(pontos, jogadores, mesa, fps, largura, altura):
    """O resumo dos dois jogadores: o 0 é quem começou o vídeo na ponta 0, e continua sendo ele depois da troca de lado."""
    onde = pes_no_chao(Camera(mesa["pontos"], largura, altura))
    nomes = ("PERTO", "LONGE") if mesa.get("vista") == "fundo" else ("ESQUERDA", "DIREITA")
    saida = []
    for quem in (0, 1):
        trechos = [(p, lado, lugares(p, jogadores, onde, lado, nomes[lado], fps)) for p in pontos for lado in [quem ^ bool(p.get("trocado"))]]
        tudo = np.concatenate([v for *_, v in trechos]) if trechos else np.zeros((0, 2))
        ha = ~np.isnan(tudo[:, 0])
        if ha.sum() < 5 * fps:
            saida.append({"presenca": round(float(ha.mean()), 3) if len(ha) else 0.0})
            continue
        sairam, voltas, tempos = 0, 0, []
        faixas = [float(np.diff(np.nanpercentile(v[:, 1], (5, 95)))[0]) for *_, v in trechos if (~np.isnan(v[:, 1])).mean() > 0.6]
        for p, lado, v in trechos:
            if (~np.isnan(v[:, 0])).mean() < 0.6:
                continue
            base = np.nanmedian(v, axis=0)
            batidas = [f - p["ini"] for f, l in p["batidas"] if l == lado]
            for a, b in zip(batidas, batidas[1:]):         # entre uma batida dele e a seguinte
                longe = np.hypot(*(v[max(0, a):b] - base).T)
                if not len(longe) or np.isnan(longe).any() or longe.max() < SAIU:
                    continue
                sairam += 1
                pico = int(longe.argmax())
                perto = np.flatnonzero(longe[pico:] <= VOLTOU)
                if len(perto):
                    voltas += 1
                    tempos.append((pico + perto[0]) / fps)
        saida.append({"presenca": round(float(ha.mean()), 3), "distancia": round(float(np.nanmedian(tudo[:, 0])), 2), "distancia_faixa": [round(float(x), 2) for x in np.nanpercentile(tudo[:, 0], (10, 90))],
                      "lateral": round(float(np.median(faixas)), 2) if faixas else None, "saiu": sairam, "voltou": voltas, "tempo_de_volta": round(float(np.median(tempos)), 2) if tempos else None})
    return saida


def angulo(a, b, c):
    """Em graus, no ponto b."""
    u, v = a - b, c - b
    return float(np.degrees(np.arccos(np.clip(u @ v / max(1e-6, np.linalg.norm(u) * np.linalg.norm(v)), -1, 1))))


def postura(pontos, jogadores, mesa, fps, video="clip.mp4", por_segundo=4):
    """O joelho mais dobrado e a inclinação do tronco de cada um, vistos da câmera: de lado e de frente dão números diferentes para o mesmo corpo."""
    import cv2
    from ultralytics import YOLO
    modelo, cap = YOLO(os.path.join(os.path.dirname(os.path.abspath(__file__)), "yolo11n-pose.pt")), cv2.VideoCapture(video)
    nomes, medidas = ("PERTO", "LONGE") if mesa.get("vista") == "fundo" else ("ESQUERDA", "DIREITA"), ([], [])
    for k, p in enumerate(pontos):
        cap.set(cv2.CAP_PROP_POS_FRAMES, p["ini"])
        for f in range(p["ini"], p["fim"] + 1):
            if not cap.grab():
                break
            if (f - p["ini"]) % max(1, round(fps / por_segundo)):
                continue
            imagem = cap.retrieve()[1]
            for lado, nome in enumerate(nomes):
                caixa = jogadores.get(str(f), {}).get(nome, {}).get("caixa")
                if not caixa:
                    continue
                x1, y1, x2, y2 = caixa
                g = 0.15 * (y2 - y1)
                r = modelo(imagem[max(0, int(y1 - g)):int(y2 + g), max(0, int(x1 - g)):int(x2 + g)], imgsz=256, verbose=False)[0]
                if not len(r.boxes):
                    continue
                n = int(r.boxes.conf.argmax())
                xy, visto = r.keypoints.xy[n].numpy(), r.keypoints.conf[n].numpy() > 0.5
                joelhos = [angulo(xy[a], xy[a + 2], xy[a + 4]) for a in (11, 12) if visto[[a, a + 2, a + 4]].all()]
                if joelhos and visto[[5, 6, 11, 12]].all():
                    tronco = xy[[5, 6]].mean(axis=0) - xy[[11, 12]].mean(axis=0)
                    medidas[lado ^ bool(p.get("trocado"))].append((min(joelhos), np.degrees(np.arctan2(abs(tronco[0]), -tronco[1]))))
        print(f"progresso {k + 1}/{len(pontos)}", flush=True)
    return [{"joelho": round(float(np.median([a for a, _ in m]))), "tronco": round(float(np.median([b for _, b in m]))), "imagens": len(m)} if len(m) >= 20 else None for m in medidas]


def gravar(com_postura=False, video="clip.mp4"):
    import cv2
    cap = cv2.VideoCapture(video)
    with open("pontos.json") as f:
        achado = json.load(f)
    with open("jogadores.json") as f:
        jogadores = json.load(f)
    with open("mesa.json") as f:
        mesa = json.load(f)
    pontos = achado["pontos"]
    saida = {"trocas_vistas": any(p.get("trocado") is not None for p in pontos), "jogadores": medir(pontos, jogadores, mesa, achado["fps"], int(cap.get(3)), int(cap.get(4)))}
    if com_postura:
        saida["postura"] = postura(pontos, jogadores, mesa, achado["fps"])
    with open("movimento.json.part", "w") as f:
        json.dump(saida, f)
    os.replace("movimento.json.part", "movimento.json")
    return saida


if __name__ == "__main__":
    print(json.dumps(gravar("--postura" in sys.argv), indent=1))
