"""O que o navegador precisa para seguir a bola na máquina de quem está usando:
o modelo em ONNX, a biblioteca onnxruntime-web e o vídeo já reduzido ao tamanho do modelo.

    python navegador.py clip.mp4      gera bola.h264, fundo.raw e bola_info.json na pasta atual"""
import base64, gzip, hashlib, io, json, os, subprocess, sys, tarfile, threading, urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
MODELO = os.path.join(AQUI, "bola_navegador.onnx")
PROVA = os.path.join(AQUI, "bola_navegador.json")      # conta de conferência: entrada conhecida, saída esperada
ORT = os.path.join(AQUI, "ort")
# 1.24 e 1.31 erram a conta na placa (testado em AMD RDNA 2); a 1.22 acerta. Ao trocar, confira o resultado.
ORT_URL = "https://registry.npmjs.org/onnxruntime-web/-/onnxruntime-web-1.22.0.tgz"
ORT_SHA = "Ud/+EBo6mhuaQWt/OjaOk0iNWjXqJoeeMFr6xQEERZdIZH2OWpGzuujz7lfuOBjUa6TEE/sc4nb7Da5dNL34fg=="
ORT_ARQUIVOS = ("ort.webgpu.min.mjs", "ort-wasm-simd-threaded.jsep.mjs", "ort-wasm-simd-threaded.jsep.wasm")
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


def converter():
    """Pesos em ONNX com 16 bits: metade do tamanho para baixar; a conta continua em 32 bits."""
    if os.path.isfile(MODELO) and os.path.isfile(PROVA):
        return
    import numpy as np
    import onnx
    from onnx import TensorProto, helper, numpy_helper
    from rastrear import PESOS, baixar_pesos
    import torch
    from tracknet import A, L, N, carregar, exportar
    if not baixar_pesos():
        raise OSError("sem o modelo da bola")
    cheio = MODELO + ".cheio"
    exportar(PESOS, cheio)
    m = onnx.load(cheio)
    os.remove(cheio)
    casts = []
    for i in m.graph.initializer:
        if i.data_type == TensorProto.FLOAT and len(i.dims) == 4:
            nome = i.name
            i.CopyFrom(numpy_helper.from_array(numpy_helper.to_array(i).astype(np.float16), nome + "_16"))
            casts.append(helper.make_node("Cast", [nome + "_16"], [nome], to=TensorProto.FLOAT))
    nos = casts + list(m.graph.node)
    del m.graph.node[:]
    m.graph.node.extend(nos)
    onnx.save(m, MODELO + ".part")
    os.replace(MODELO + ".part", MODELO)
    # cena simples (a mesma de bola.js): fundo com faixas e uma bola clara andando
    yy, xx = np.mgrid[0:A, 0:L]
    x = np.zeros((1, N + 1, 3, A, L), np.float32)
    x[:] = np.where((xx // 32 + yy // 32) % 2, 0.35, 0.25)
    for k in range(N):
        x[0, k + 1, :, (xx - 200 - 14 * k) ** 2 + (yy - 150 + 5 * k) ** 2 <= 16] = 1
    with torch.inference_mode():
        y = carregar(PESOS)(torch.from_numpy(x.reshape(1, -1, A, L)))[0, -1].numpy().ravel()
    pontos = np.argsort(-y, kind="stable")[:40].tolist() + list(range(0, A * L, 5003))
    with open(PROVA, "w") as f:
        json.dump({"pontos": pontos, "saida": [round(float(y[p]), 4) for p in pontos]}, f)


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


def main(video):
    import cv2
    import numpy as np
    from rastrear import ffmpeg
    L, A = 512, 288
    cap = cv2.VideoCapture(video)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    # H.264 cru, um quadro por vez e sem quadros fora de ordem: o navegador lê sem precisar de mais nada
    p = subprocess.Popen([ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{L}x{A}", "-r", "30",
                          "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "12", "-bf", "0", "-g", "60", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
                          "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
                          "-x264-params", "aud=1:repeat-headers=1", "-f", "h264", "bola.h264.part"], stdin=subprocess.PIPE)
    amostra, passo, n = [], max(1, total // 60), 0
    while True:
        ok, q = cap.read()
        if not ok:
            break
        q = cv2.resize(q, (L, A))
        if n % passo == 0:
            amostra.append(q)
        p.stdin.write(q.tobytes())
        n += 1
    p.stdin.close()
    if p.wait() or not n:
        sys.exit("Não consegui preparar o vídeo para o navegador.")
    np.median(np.stack(amostra), axis=0).astype(np.uint8).tofile("fundo.raw")
    with open("bola_info.json", "w") as f:
        json.dump({"quadros": n, "largura": int(cap.get(3)), "altura": int(cap.get(4)),
                   "fps": cap.get(cv2.CAP_PROP_FPS) or 30}, f)
    os.replace("bola.h264.part", "bola.h264")          # por último: é o sinal de que está pronto


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "clip.mp4")
