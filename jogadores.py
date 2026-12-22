"""Acha os dois jogadores (ESQUERDA/DIREITA). Salva jogadores.json."""
import json, os, sys
import cv2
import numpy as np


def escolher(caixas, pontos_mesa):
    """Para cada lado, a maior pessoa perto da ponta da mesa (ignora fundo e reflexos)."""
    xs = [p[0] for p in pontos_mesa[:4]]
    esq, dir_ = min(xs), max(xs)
    meio, larg = (esq + dir_) / 2, dir_ - esq
    escolha = {}
    for i, (x1, y1, x2, y2) in enumerate(caixas):
        cx, area = (x1 + x2) / 2, (x2 - x1) * (y2 - y1)
        if not esq - 0.8 * larg <= cx <= dir_ + 0.8 * larg:
            continue
        lado = "ESQUERDA" if cx < meio else "DIREITA"
        if lado not in escolha or area > escolha[lado][1]:
            escolha[lado] = (i, area)
    return {lado: v[0] for lado, v in escolha.items()}


def escolher_fundo(caixas, pontos_mesa):
    """Câmera atrás: separa em PERTO/LONGE pela altura dos pés em relação à rede."""
    xs = [p[0] for p in pontos_mesa[:4]]
    esq, larg = min(xs), max(xs) - min(xs)
    rede = (pontos_mesa[4][1] + pontos_mesa[5][1]) / 2
    escolha = {}
    for i, (x1, y1, x2, y2) in enumerate(caixas):
        cx, area = (x1 + x2) / 2, (x2 - x1) * (y2 - y1)
        if not esq - 1.6 * larg <= cx <= esq + 2.6 * larg:
            continue  # árbitros nas laterais
        lado = "PERTO" if y2 > rede + 0.3 * larg else "LONGE"
        if lado not in escolha or area > escolha[lado][1]:
            escolha[lado] = (i, area)
    return {lado: v[0] for lado, v in escolha.items()}


def main(video):
    from ultralytics import YOLO
    mesa = json.load(open("mesa.json"))
    modelo = YOLO(os.path.join(os.path.dirname(os.path.abspath(__file__)), "yolo11n-seg.pt"))
    cap = cv2.VideoCapture(video)
    saida, n = {}, 0
    while True:
        ok, quadro = cap.read()
        if not ok:
            break
        if n % 2 == 0:
            r = modelo(quadro, classes=[0], verbose=False)[0]
            caixas = r.boxes.xyxy.cpu().numpy().tolist()
            saida[n] = {}
            separar = escolher_fundo if mesa.get("vista") == "fundo" else escolher
            for lado, i in separar(caixas, mesa["pontos"]).items():
                contorno = r.masks.xy[i].astype(int).tolist() if r.masks is not None else []
                saida[n][lado] = {"caixa": caixas[i], "contorno": contorno}
        n += 1
        if n % 300 == 0:
            print(f"{n} quadros...")
    json.dump(saida, open("jogadores.json", "w"))
    print("Salvo em jogadores.json")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "clip.mp4")
