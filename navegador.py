"""O que o navegador precisa para seguir a bola na máquina de quem está usando:
o modelo em ONNX, a biblioteca onnxruntime-web e o vídeo já reduzido ao tamanho do modelo.

    python navegador.py clip.mp4      gera bola.h264, fundo.raw e bola_info.json na pasta atual"""
import base64, gzip, hashlib, io, json, os, subprocess, sys, tarfile, threading, urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
MODELO = os.path.join(AQUI, "bola_leve.onnx")
PESOS = os.path.join(AQUI, "bola_pesos.bin")           # os pesos desse modelo, para o placa.js
PROVA = os.path.join(AQUI, "bola_navegador.json")      # conta de conferência: entrada conhecida, saída esperada
ORT = os.path.join(AQUI, "ort")
# 1.24 e 1.31 erram a conta na placa (testado em AMD RDNA 2); a 1.22 acerta. Ao trocar, confira o resultado.
ORT_URL = "https://registry.npmjs.org/onnxruntime-web/-/onnxruntime-web-1.22.0.tgz"
ORT_SHA = "Ud/+EBo6mhuaQWt/OjaOk0iNWjXqJoeeMFr6xQEERZdIZH2OWpGzuujz7lfuOBjUa6TEE/sc4nb7Da5dNL34fg=="
ORT_ARQUIVOS = ("ort.webgpu.min.mjs", "ort-wasm-simd-threaded.jsep.mjs", "ort-wasm-simd-threaded.jsep.wasm")
L, A = 512, 288                                        # o tamanho em que o modelo vê o vídeo
trava = threading.Lock()


def baixar_ort():
    """Biblioteca que roda o modelo no navegador (Microsoft, licença MIT), conferida pelo SHA-512."""
    if all(os.path.isfile(os.path.join(ORT, a + ".gz")) for a in ORT_ARQUIVOS):
        return
    with urllib.request.urlopen(ORT_URL, timeout=60) as r:
        pacote = r.read()
    if base64.b64encode(hashlib.sha512(pacote).digest()).decode() != ORT_SHA:
        raise OSError("a biblioteca baixada não confere")
    os.makedirs(ORT, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(pacote)) as t:
        for a in ORT_ARQUIVOS:
            final = os.path.join(ORT, a + ".gz")
            with open(final + ".part", "wb") as f:
                f.write(gzip.compress(t.extractfile("package/dist/" + a).read(), 6))
            os.replace(final + ".part", final)


def enxugar(m):
    """O mesmo modelo com menos contas. Três camadas ampliam a imagem 2 vezes, repetindo cada pixel, e passam um filtro 3x3 por
    cima: dá no mesmo passar quatro filtros 2x2 antes de ampliar, um para cada pixel repetido, com 2,25 vezes menos
    multiplicações. Quem soma os pesos é o próprio navegador, ao abrir o modelo. Eles vão em 16 bits, para baixar a metade, mas
    a conta é em 32: em 16 ela fica uns 15% mais rápida, só que muda a posição da bola em alguns quadros."""
    import numpy as np
    from onnx import TensorProto, helper, numpy_helper
    g, no = m.graph, helper.make_node
    pesos = {i.name: numpy_helper.to_array(i) for i in g.initializer if i.data_type == TensorProto.FLOAT}
    de_onde = {n.output[0]: n for n in g.node}
    # o filtro de 3 visto de antes de ampliar: no pixel par ele pega [a-1, a, a]; no ímpar, [a, a, a+1]
    dobras = {f"{lado}{p}": np.float32(d if lado == "linha" else np.transpose(d)) for lado in ("linha", "coluna")
              for p, d in enumerate(([[1, 0, 0], [0, 1, 1]], [[1, 1, 0], [0, 0, 1]]))}
    nos, guardados, casts = [], dict(dobras), []

    def peso(nome, valor):
        if nome not in guardados:
            guardados[nome] = np.ascontiguousarray(valor)
            if valor.ndim == 4:
                casts.append(no("Cast", [nome + "_16"], [nome], to=TensorProto.FLOAT))
        return nome

    for n in g.node:
        junta = de_onde.get(n.input[0]) if n.op_type == "Conv" else None
        ampliada = de_onde.get(junta.input[0]) if junta is not None and junta.op_type == "Concat" else None
        if ampliada is not None and ampliada.op_type == "Resize":
            w, b, o, pequena = pesos[n.input[1]], pesos[n.input[2]], n.output[0], ampliada.input[0]
            canais = pesos[de_onde[de_onde[pequena].input[0]].input[1]].shape[0]       # quantos canais vêm da imagem ampliada
            peso(o + "_wa", w[:, :canais])
            for p in (0, 1):
                nos.append(no("MatMul", [f"linha{p}", o + "_wa"], [f"{o}_w{p}"]))
                for q in (0, 1):
                    nos.append(no("MatMul", [f"{o}_w{p}", f"coluna{q}"], [f"{o}_w{p}{q}"]))
                    nos.append(no("Conv", [pequena, f"{o}_w{p}{q}"], [f"{o}_{p}{q}"], kernel_shape=[2, 2], pads=[1 - p, 1 - q, p, q]))
            nos.append(no("Concat", [f"{o}_{p}{q}" for p in (0, 1) for q in (0, 1)], [o + "_4"], axis=1))
            nos.append(no("DepthToSpace", [o + "_4"], [o + "_grande"], blocksize=2, mode="DCR"))
            nos.append(no("Conv", [junta.input[1], peso(o + "_wl", w[:, canais:]), peso(o + "_b", b)], [o + "_lado"], kernel_shape=[3, 3], pads=[1, 1, 1, 1]))
            nos.append(no("Add", [o + "_grande", o + "_lado"], [o]))
            continue
        for k, x in enumerate(n.input):
            if n.op_type == "Conv" and x in pesos:
                peso(x, pesos[x])
        nos.append(n)
    precisa, vivos = {g.output[0].name}, []
    for n in reversed(nos):                            # o que ampliava e juntava antes já não serve para nada
        if precisa & set(n.output):
            vivos.append(n)
            precisa |= set(n.input)
    outros = [i for i in g.initializer if i.name in precisa and i.name not in guardados]
    del g.node[:], g.initializer[:], g.value_info[:]
    g.node.extend(casts + vivos[::-1])
    g.initializer.extend(outros + [numpy_helper.from_array(v.astype(np.float16), k + "_16") if v.ndim == 4 else numpy_helper.from_array(v, k)
                                   for k, v in guardados.items()])
    return m


def so_os_pesos(m):
    """Os filtros do modelo enxuto, um atrás do outro, na ordem em que o placa.js lê: os pesos em 16 bits e as somas em 32."""
    import numpy as np
    from onnx import numpy_helper
    guardados, partes = {i.name: numpy_helper.to_array(i) for i in m.graph.initializer}, []
    for n in m.graph.node:
        if n.op_type != "Conv" or n.input[1] + "_16" not in guardados:             # os 4 filtros de ampliar são feitos do "_wa"
            continue
        w, b = guardados[n.input[1] + "_16"], guardados[n.input[2]]
        if n.output[0].endswith("_lado"):                                          # o que foi separado em dois volta a ser um
            w = np.concatenate([guardados[n.output[0].removesuffix("_lado") + "_wa_16"], w], 1)
        partes += [w.tobytes(), b.astype(np.float32).tobytes()]
    return b"".join(partes)


def converter():
    """O modelo da bola para o navegador, já enxuto, e as respostas certas de uma cena simples, para conferir a placa."""
    import onnx
    if os.path.isfile(MODELO) and os.path.isfile(PROVA):
        if not os.path.isfile(PESOS):
            with open(PESOS + ".part", "wb") as f:
                f.write(so_os_pesos(onnx.load(MODELO)))
            os.replace(PESOS + ".part", PESOS)
        return
    import numpy as np
    from rastrear import PESOS as TREINADO, baixar_pesos
    import torch
    from tracknet import A, L, N, carregar, exportar
    if not baixar_pesos():
        raise OSError("sem o modelo da bola")
    cheio = MODELO + ".cheio"
    exportar(TREINADO, cheio)
    m = enxugar(onnx.load(cheio))
    onnx.checker.check_model(m)
    onnx.save(m, MODELO + ".part")
    os.replace(MODELO + ".part", MODELO)
    os.remove(cheio)
    # cena simples (a mesma de bola.js): fundo com faixas e uma bola clara andando
    yy, xx = np.mgrid[0:A, 0:L]
    x = np.zeros((1, N + 1, 3, A, L), np.float32)
    x[:] = np.where((xx // 32 + yy // 32) % 2, 0.35, 0.25)
    for k in range(N):
        x[0, k + 1, :, (xx - 200 - 14 * k) ** 2 + (yy - 150 + 5 * k) ** 2 <= 16] = 1
    with torch.inference_mode():
        y = carregar(TREINADO)(torch.from_numpy(x.reshape(1, -1, A, L)))[0, -1].numpy().ravel()
    pontos = np.argsort(-y, kind="stable")[:40].tolist() + list(range(0, A * L, 5003))
    with open(PROVA, "w") as f:
        json.dump({"pontos": pontos, "saida": [round(float(y[p]), 4) for p in pontos]}, f)
    if os.path.isfile(PESOS):                          # de um modelo anterior
        os.remove(PESOS)
    converter()


def preparar():
    """Deixa tudo pronto na primeira vez. Devolve False se não der (aí a bola fica com o servidor)."""
    with trava:
        try:
            baixar_ort()
            converter()
            return True
        except Exception as e:
            print(f"Não preparei a parte do navegador ({type(e).__name__}: {e}).", flush=True)
            return False


class VideoDaBola:
    """O vídeo pequeno que o navegador lê, o fundo (sem os jogadores) e as medidas, na pasta atual. Recebe os quadros já em L x A.
    É H.264 cru, um quadro por vez e sem quadros fora de ordem: o navegador lê sem precisar de mais nada."""

    def __init__(self, total):
        from rastrear import ffmpeg
        self.amostra, self.passo, self.n = [], max(1, total // 60), 0
        self.p = subprocess.Popen([ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{L}x{A}", "-r", "30",
                          "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "12", "-bf", "0", "-g", "60", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
                          "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                          "-x264-params", "aud=1:repeat-headers=1", "-f", "h264", "bola.h264.part"], stdin=subprocess.PIPE)

    def write(self, q):
        if self.n % self.passo == 0:
            self.amostra.append(q)
        self.p.stdin.write(q.tobytes())
        self.n += 1

    def abandonar(self):
        self.p.kill()
        self.p.wait()
        if os.path.exists("bola.h264.part"):
            os.remove("bola.h264.part")

    def release(self, largura, altura, fps):
        import numpy as np
        self.p.stdin.close()
        if self.p.wait() or not self.n:
            sys.exit("Não consegui preparar o vídeo para o navegador.")
        np.median(np.stack(self.amostra), axis=0).astype(np.uint8).tofile("fundo.raw")
        with open("bola_info.json", "w") as f:
            json.dump({"quadros": self.n, "largura": largura, "altura": altura, "fps": fps}, f)
        os.replace("bola.h264.part", "bola.h264")      # por último: é o sinal de que está pronto


def main(video):
    import cv2
    cap = cv2.VideoCapture(video)
    saida = VideoDaBola(int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    while True:
        ok, q = cap.read()
        if not ok:
            break
        saida.write(cv2.resize(q, (L, A)))
    saida.release(int(cap.get(3)), int(cap.get(4)), cap.get(cv2.CAP_PROP_FPS) or 30)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "clip.mp4")
