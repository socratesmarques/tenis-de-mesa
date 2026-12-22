"""Bola com o modelo treinado TrackNetV3 do projeto RacketVision (licença MIT,
github.com/OrcustD/RacketVision). Pesos: balltrack_best.pth, do repositório
linfeng302/RacketVision-Models no Hugging Face. Gera bola.json e bola_teste.mp4.
Uso: python tracknet.py clip.mp4"""
import argparse, json, os
import cv2
import numpy as np
import torch
import torch.nn as nn
from bola import quiques

L, A, N = 512, 288, 4   # largura, altura e quadros por entrada do modelo


class Bloco(nn.Module):
    def __init__(self, e, s):
        super().__init__()
        self.conv = nn.Conv2d(e, s, 3, padding="same", bias=False)
        self.bn = nn.BatchNorm2d(s)

    def forward(self, x):
        return torch.relu(self.bn(self.conv(x)))


class Pilha(nn.Module):
    def __init__(self, e, s, n):
        super().__init__()
        self.n = n
        for i in range(1, n + 1):
            setattr(self, f"conv_{i}", Bloco(e if i == 1 else s, s))

    def forward(self, x):
        for i in range(1, self.n + 1):
            x = getattr(self, f"conv_{i}")(x)
        return x


class TrackNet(nn.Module):
    def __init__(self, d=64):
        super().__init__()
        self.down_block_1 = Pilha(3 * (N + 1), d, 2)
        self.down_block_2 = Pilha(d, d * 2, 2)
        self.down_block_3 = Pilha(d * 2, d * 4, 3)
        self.bottleneck = Pilha(d * 4, d * 8, 3)
        self.up_block_1 = Pilha(d * 12, d * 4, 3)
        self.up_block_2 = Pilha(d * 6, d * 2, 2)
        self.up_block_3 = Pilha(d * 3, d, 2)
        self.predictor = nn.Conv2d(d, N, 1)

    def forward(self, x):
        desce = nn.functional.max_pool2d
        sobe = lambda t: nn.functional.interpolate(t, scale_factor=2)
        x1 = self.down_block_1(x)
        x2 = self.down_block_2(desce(x1, 2))
        x3 = self.down_block_3(desce(x2, 2))
        x = self.bottleneck(desce(x3, 2))
        x = self.up_block_1(torch.cat([sobe(x), x3], 1))
        x = self.up_block_2(torch.cat([sobe(x), x2], 1))
        x = self.up_block_3(torch.cat([sobe(x), x1], 1))
        return torch.sigmoid(self.predictor(x))


class _Vazio:
    """Ocupa o lugar do histórico de treino guardado no arquivo; não faz nada."""
    def __setstate__(self, estado):
        pass


def _nada(*_):
    return None


def carregar(caminho):
    from numpy._core import multiarray
    permitidos = [(_Vazio, "mmengine.logging.history_buffer.HistoryBuffer"), (_nada, "builtins.getattr"),
                  (multiarray.scalar, "numpy.core.multiarray.scalar"),
                  (multiarray._reconstruct, "numpy.core.multiarray._reconstruct"),
                  np.ndarray, np.dtype]
    permitidos += [type(np.dtype(t)) for t in ("float64", "float32", "int64", "int32")]
    with torch.serialization.safe_globals(permitidos):  # modo seguro: nenhum código do arquivo roda
        estado = torch.load(caminho, map_location="cpu", weights_only=True)
    estado = estado.get("state_dict", estado)
    m = TrackNet()
    m.load_state_dict({k.removeprefix("module."): v for k, v in estado.items()})
    return m.eval()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", nargs="?", default="clip.mp4")
    ap.add_argument("--pesos", default="balltrack_best.pth")
    ap.add_argument("--limiar", type=float, default=0.5)
    a = ap.parse_args()
    cap = cv2.VideoCapture(a.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    quadros = []
    while True:
        ok, q = cap.read()
        if not ok:
            break
        quadros.append(q)
    h, w = quadros[0].shape[:2]
    peq = np.stack([cv2.resize(q, (L, A)) for q in quadros])
    fundo = np.median(peq[:: max(1, len(peq) // 60)], axis=0)
    tensor = lambda q: np.float32(q).transpose(2, 0, 1) / 255
    modelo = carregar(a.pesos)
    dispositivo = "cuda" if torch.cuda.is_available() else "cpu"
    modelo.to(dispositivo)

    pos, conf = {}, {}
    for i in range(len(peq)):
        entrada = [tensor(fundo)] + [tensor(peq[max(0, j)]) for j in range(i - N + 1, i + 1)]
        with torch.inference_mode():
            calor = modelo(torch.from_numpy(np.concatenate(entrada))[None].to(dispositivo))[0, -1]
        calor = calor.cpu().numpy()
        cont, _ = cv2.findContours(np.uint8(calor > a.limiar), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if cont:
            x, y, lw, lh = max((cv2.boundingRect(c) for c in cont), key=lambda r: r[2] * r[3])
            pos[i] = ((x + lw / 2) * w / L, (y + lh / 2) * h / A)
            conf[i] = round(float(calor[y:y + lh, x:x + lw].mean()), 3)

    qq = quiques(pos, json.load(open("mesa.json"))["H"]) if os.path.exists("mesa.json") else []
    json.dump({"fps": fps, "posicoes": pos, "confianca": conf, "quiques": qq}, open("bola.json", "w"))
    print(f"Bola em {len(pos)} de {len(quadros)} quadros; {len(qq)} quiques em {[x['quadro'] for x in qq]}.")

    saida = cv2.VideoWriter("bola_teste.mp4", cv2.VideoWriter_fourcc(*"mp4v"), fps / 4, (w, h))
    for i, q in enumerate(quadros):
        for g in range(i - 8, i + 1):
            if g in pos:
                cv2.circle(q, tuple(map(int, pos[g])), 4 if g < i else 16, (0, 255, 255), 2)
        cv2.putText(q, str(i), (20, 40), 0, 1, (255, 255, 255), 2)
        saida.write(q)
    saida.release()


if __name__ == "__main__":
    main()
