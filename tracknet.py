"""Bola com o modelo treinado TrackNetV3 do projeto RacketVision (licença MIT,
github.com/OrcustD/RacketVision). Pesos: balltrack_best.pth, do repositório
linfeng302/RacketVision-Models no Hugging Face. Gera bola.json.
Uso: python tracknet.py clip.mp4"""
import sem_wmi  # noqa: F401  (primeiro de todos)
import argparse, json, os, warnings
import cv2
import numpy as np
import torch
import torch.nn as nn
import ao_vivo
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


def exportar(pesos, arquivo):
    """Converte os pesos para ONNX, o formato que roda em qualquer placa e no navegador."""
    parte = arquivo + ".part"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        torch.onnx.export(carregar(pesos), torch.zeros(1, 3 * (N + 1), A, L), parte, input_names=["x"],
                          output_names=["y"], dynamic_axes={"x": {0: "n"}, "y": {0: "n"}},
                          opset_version=17, dynamo=False)
    os.replace(parte, arquivo)


def na_placa(pesos):
    """Modelo rodando em placa AMD, Intel ou NVIDIA pelo DirectML do Windows, ou None se não der.
    Na primeira vez converte os pesos para ONNX (fica ao lado deles)."""
    try:
        import onnxruntime as ort
        if "DmlExecutionProvider" not in ort.get_available_providers():
            return None
        arquivo = os.path.splitext(pesos)[0] + ".onnx"
        if not os.path.isfile(arquivo):
            exportar(pesos, arquivo)
        op = ort.SessionOptions()
        op.enable_mem_pattern = False               # exigência do DirectML
        op.log_severity_level = 3
        sessao = ort.InferenceSession(arquivo, op, providers=["DmlExecutionProvider"])
        if sessao.get_providers()[0] != "DmlExecutionProvider":
            return None
        sessao.run(None, {"x": np.zeros((1, 3 * (N + 1), A, L), np.float32)})     # confere que a placa responde
        return lambda x: sessao.run(None, {"x": x})[0]
    except Exception as e:                          # sem placa, driver antigo, pacote faltando...
        print(f"Sem DirectML ({type(e).__name__}).", flush=True)
        return None


def preparar(pesos):
    """(função que faz a conta, nome do que está sendo usado, tamanho do lote)."""
    if not torch.cuda.is_available():
        conta = na_placa(pesos)
        if conta:
            return conta, "placa", 4
    placa = torch.cuda.is_available()
    modelo = carregar(pesos).to("cuda" if placa else "cpu")

    def conta(x):
        with torch.inference_mode():
            return modelo(torch.from_numpy(x).to("cuda" if placa else "cpu")).cpu().numpy()
    return conta, "placa" if placa else "processador", 8 if placa else 2


def manchas(mapa, fraca=0.15, maximo=8):
    """Todas as manchas do mapa, mesmo as fracas: (x, y, pico, tamanho). A mesma conta de manchas() no bola.js."""
    n, rotulos, medidas, _ = cv2.connectedComponentsWithStats(np.uint8(mapa > fraca), connectivity=8)
    achadas = []
    for k in range(1, n):
        x, y, l, h, area = medidas[k]
        peso = np.where(rotulos[y:y + h, x:x + l] == k, mapa[y:y + h, x:x + l], 0)
        soma = float(peso.sum())
        achadas.append((float((peso.sum(0) * np.arange(x, x + l)).sum()) / soma + 0.5,
                        float((peso.sum(1) * np.arange(y, y + h)).sum()) / soma + 0.5, float(peso.max()), int(area)))
    return sorted(achadas, key=lambda m: -m[2])[:maximo]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", nargs="?", default="clip.mp4")
    ap.add_argument("--pesos", default="balltrack_best.pth")
    ap.add_argument("--limiar", type=float, default=0.5)
    a = ap.parse_args()
    cap = cv2.VideoCapture(a.video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w, h = int(cap.get(3)), int(cap.get(4))
    conta, onde, lote = preparar(a.pesos)
    print(f"Usando {'a placa de vídeo' if onde == 'placa' else 'o processador'}.", flush=True)

    def pequenos(mostrar=False):
        """Quadros já reduzidos, um de cada vez (vídeo longo não cabe na memória)."""
        c = cv2.VideoCapture(a.video)
        while True:
            ok, q = c.read()
            if not ok:
                return
            if mostrar:
                ao_vivo.mostrar(q)
            yield cv2.resize(q, (L, A))

    passo = max(1, total // 60)
    fundo = np.median(np.stack([q for i, q in enumerate(pequenos()) if i % passo == 0]), axis=0)
    tensor = lambda q: np.float32(q).transpose(2, 0, 1) / 255
    fundo = tensor(fundo)

    pos, conf, cands, fila, n = {}, {}, {}, [], 0

    def rodar_lote():
        calor = conta(np.stack([e for _, e in fila]))
        for (i, _), m in zip(fila, calor):
            mapa = m[-1]            # só a última das N respostas acerta a bola; as outras não servem de atalho
            if todas := manchas(mapa):
                cands[i] = [[round(x * w / L, 2), round(y * h / A, 2), round(p, 3), t] for x, y, p, t in todas]
            cont, _ = cv2.findContours(np.uint8(mapa > a.limiar), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if cont:
                x, y, lw, lh = max((cv2.boundingRect(c) for c in cont), key=lambda r: r[2] * r[3])
                pos[i] = ((x + lw / 2) * w / L, (y + lh / 2) * h / A)
                conf[i] = round(float(mapa[y:y + lh, x:x + lw].mean()), 3)
        fila.clear()

    janela = []
    for i, q in enumerate(pequenos(mostrar=True)):
        t = tensor(q)
        janela = (janela or [t] * (N - 1))[-(N - 1):] + [t]
        n = i + 1
        fila.append((i, np.concatenate([fundo] + janela)))
        if len(fila) == lote:
            rodar_lote()
        if i % 10 == 0:
            print(f"progresso {i}/{total}", flush=True)
    if fila:
        rodar_lote()

    qq = quiques(pos, json.load(open("mesa.json"))["H"]) if os.path.exists("mesa.json") else []
    json.dump({"fps": fps, "posicoes": pos, "confianca": conf, "candidatas": cands, "quiques": qq}, open("bola.json", "w"))
    print(f"Bola em {len(pos)} de {n} quadros; {len(qq)} quiques em {[x['quadro'] for x in qq]}.")


if __name__ == "__main__":
    main()
