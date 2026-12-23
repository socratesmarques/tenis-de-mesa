"""Confere o que ficou mais rápido sem poder mudar o resultado: o alinhamento dos quadros, a montagem em pedaços e o modelo da bola enxuto.
Uso: python teste_video.py"""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

import estabilizar
import video
from apoio_teste import VERDADE, video as video_artificial
from estabilizar import FIRME, Tripe, adiantar, em_paralelo
from achar_mesa import montar as montar_mesa

AQUI = Path(__file__).resolve().parent
L, A = 1920, 1080


def ginasio():
    """Um ginásio de mentira, com manchas de vários tamanhos, já borrado como uma imagem de verdade."""
    rng = np.random.default_rng(5)
    q = np.full((A, L, 3), (150, 120, 40), np.uint8)
    for _ in range(700):
        x, y, a, b = *rng.integers(0, (L, A)), *rng.integers(8, 90, 2)
        cv2.rectangle(q, (int(x), int(y)), (int(x + a), int(y + b)), [int(v) for v in rng.integers(30, 200, 3)], -1)
    return cv2.GaussianBlur(q, (0, 0), 1.2)


def tremer(q, dx, dy, giro=0.0):
    M = cv2.getRotationMatrix2D((L / 2, A / 2), giro, 1)
    M[:, 2] += dx, dy
    return cv2.warpAffine(q, M, (L, A), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), np.vstack([M, [0, 0, 1]])


class NaPasta(unittest.TestCase):
    def setUp(self):
        antes, pasta = os.getcwd(), tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(pasta.cleanup)
        self.addCleanup(os.chdir, antes)
        os.chdir(pasta.name)


class Alinhamento(NaPasta):
    def test_mede_o_tremor_de_um_celular_apoiado(self):
        parado, sorte = ginasio(), np.random.default_rng(1)
        tripe, cantos = Tripe(parado), np.float64([[0, 0, 1], [L, 0, 1], [L, A, 1], [0, A, 1]]).T
        for dx, dy, giro in ((1.3, -0.8, 0), (-2.4, 1.7, 0.04), (0.6, 3.1, -0.05), (3.6, 0.4, 0)):
            q, M = tremer(parado, dx, dy, giro)
            q = np.uint8(np.clip(q + sorte.normal(0, 3, q.shape), 0, 255))
            cv2.rectangle(q, (500, 300), (760, 1000), (40, 40, 40), -1)                  # um jogador que não estava lá
            H = tripe.medir(q)
            self.assertIsNotNone(H, (dx, dy, giro))
            volta = H @ M @ cantos
            erro = np.linalg.norm((volta / volta[2] - cantos)[:2], axis=0).max()
            self.assertLess(erro, 0.35, (dx, dy, giro))

    def test_quem_nao_tremeu_fica_como_esta(self):
        parado = ginasio()
        tripe = Tripe(parado)
        self.assertIs(tripe.medir(parado), FIRME)
        self.assertIs(tripe.medir(tremer(parado, 0.15, -0.1)[0]), FIRME)
        self.assertIs(estabilizar.levar(parado, FIRME), parado)

    def test_camera_que_andou_ou_outra_imagem_nao_e_tremor(self):
        parado = ginasio()
        tripe = Tripe(parado)
        self.assertIsNone(tripe.medir(tremer(parado, 25, 4)[0]))
        self.assertIsNone(tripe.medir(cv2.flip(parado, 1)))
        self.assertIsNone(tripe.medir(np.full_like(parado, 90)))

    def gravar(self, nome, lugares):
        base = cv2.resize(ginasio(), (1280, 720), interpolation=cv2.INTER_AREA)
        out = cv2.VideoWriter(nome, cv2.VideoWriter_fourcc(*"mp4v"), 30, (1280, 720))
        for n, (dx, dy) in enumerate(lugares):
            q = cv2.warpAffine(base, np.float64([[1, 0, dx], [0, 1, dy]]), (1280, 720), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            cv2.circle(q, (400 + 9 * (n % 50), 330 + 6 * (n % 9)), 30, (245, 245, 245), -1)         # alguém se mexe, senão os quadros seriam repetidos
            out.write(q)
        out.release()

    def alinhar(self, entrada):
        fala = io.StringIO()
        with contextlib.redirect_stdout(fala):
            estabilizar.main(entrada, "clip.mp4")
        return fala.getvalue(), json.loads(Path("clip.json").read_text())

    def test_video_parado_nao_e_gravado_de_novo(self):
        self.gravar("entrada.mp4", [(0, 0)] * 60)
        fala, clipe = self.alinhar("entrada.mp4")
        self.assertEqual(Path("clip.mp4").read_bytes(), Path("entrada.mp4").read_bytes())
        self.assertTrue(clipe["continuo"])
        self.assertEqual((len(clipe["tempos"]), clipe["cortes"]), (60, [0]))
        partes = [int(p) for p in re.findall(r"progresso (\d+)/1000", fala)]
        self.assertEqual(partes, sorted(partes))
        self.assertTrue(all(500 <= p <= 1000 for p in partes), partes)

    def test_camera_que_anda_e_que_treme_fica_parada(self):
        for nome, lugares in (("anda", [(round(18 * np.sin(n / 12), 2), round(5 * np.cos(n / 9), 2)) for n in range(60)]),
                              ("treme", [(2.5 * np.sin(n * 1.9), 2 * np.cos(n * 1.3)) for n in range(60)])):
            self.gravar("entrada.mp4", lugares)
            _, clipe = self.alinhar("entrada.mp4")
            self.assertEqual(len(clipe["tempos"]), 60, nome)
            quadros = [q for _, q in estabilizar.quadros("clip.mp4")]
            antes = [q for _, q in estabilizar.quadros("entrada.mp4")]
            canto = np.s_[40:200, 700:1200]                                                  # longe das bordas e de quem se mexe
            muda = lambda v: np.mean([np.abs(v[n][canto].astype(int) - v[30][canto]).mean() for n in range(0, 60, 7) if n != 30])
            self.assertLess(muda(quadros), 0.45 * muda(antes), nome)


class Montagem(NaPasta):
    def test_dividir_o_trabalho(self):
        for pesos, partes in (([1] * 100, 6), ([5] * 10 + [1] * 200, 4), ([1, 1], 6), ([1], 3), ([9, 1, 1, 1], 2)):
            pedacos = video.dividir(pesos, partes)
            self.assertEqual([n for a, b in pedacos for n in range(a, b)], list(range(len(pesos))))
            self.assertLessEqual(len(pedacos), partes)
            self.assertTrue(all(sum(pesos[a:b]) <= sum(pesos) / partes + max(pesos) for a, b in pedacos))

    def test_em_pedacos_sai_o_mesmo_video(self):
        """Cada desenho, antes de ir para o gravador, tem de ser igual bit a bit ao de quem monta tudo de uma vez."""
        origem = video_artificial(".")
        os.replace(origem, "clip.mp4")
        Path("mesa.json").write_text(json.dumps(montar_mesa([[340, 440], [940, 440], [980, 520], [300, 520]], (1280, 720), 0)))
        Path("bola.json").write_text(json.dumps({"posicoes": VERDADE}))
        Path("jogadores.json").write_text(json.dumps({n: {} for n in range(90)}))
        Path("partida.json").write_text(json.dumps({"nomes": {"ESQUERDA": "Ana", "DIREITA": "Beto"}}))
        with ThreadPoolExecutor(4) as juntos:
            inteiro, *pedacos = juntos.map(self.desenhos, (0, 1, 2, 3))
        self.assertGreater(len(inteiro), 90)
        self.assertEqual([d for p in pedacos for d in p], inteiro)

    def desenhos(self, k):
        codigo = """import sys, zlib, numpy as np
sys.path.insert(0, sys.argv.pop(1))
import video
class Gravador:
    def __init__(self, *a, **k): self.tudo = []
    def write(self, tela): self.tudo.append(zlib.crc32(np.ascontiguousarray(tela)))
    def release(self): open(onde, "w").write(" ".join(map(str, self.tudo)))
video.Gravador = Gravador
onde = sys.argv.pop()
video.os.cpu_count = lambda: 1
video.main()"""
        r = subprocess.run([sys.executable, "-c", codigo, str(AQUI), "clip.mp4", "--formato=quadrado", *([f"--pedaco={k}/3"] if k else []), f"desenhos{k}.txt"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        return Path(f"desenhos{k}.txt").read_text().split()


class Gravacao(NaPasta):
    def test_a_cor_que_entra_e_a_que_sai(self):
        """Cores chapadas, com o preto, o branco e o dourado da marca: depois de gravar e ler, têm de voltar iguais."""
        cores = [(0, 0, 0), (255, 255, 255), (255, 176, 0), (17, 27, 52), (200, 30, 40), (40, 160, 90)]
        tela = np.zeros((64, 64 * len(cores), 3), np.uint8)
        for k, c in enumerate(cores):
            tela[:, 64 * k:64 * (k + 1)] = c
        saida = video.Gravador("cor.mp4", 30, tela.shape[1], tela.shape[0])
        for _ in range(8):
            saida.write(tela)
        saida.release()
        from rastrear import ffmpeg
        cru = subprocess.run([ffmpeg(), "-v", "error", "-i", "cor.mp4", "-frames:v", "1", "-vf", "scale=in_color_matrix=bt709", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE, check=True).stdout
        lido = np.frombuffer(cru, np.uint8).reshape(tela.shape).astype(int)
        for k, c in enumerate(cores):
            self.assertLess(np.abs(lido[32, 64 * k + 32] - c).max(), 5, c)


class Adiantado(unittest.TestCase):
    def test_mesma_ordem_e_o_erro_aparece(self):
        self.assertEqual(list(adiantar(range(50))), list(range(50)))
        self.assertEqual(list(adiantar([])), [])
        self.assertEqual(list(em_paralelo(lambda x: x * x, range(50))), [x * x for x in range(50)])

        def quebra():
            yield 1
            raise OSError("vídeo cortado")
        com_defeito = adiantar(quebra())
        self.assertEqual(next(com_defeito), 1)
        self.assertRaises(OSError, next, com_defeito)


class SoAsCaixas(unittest.TestCase):
    def test_sem_a_silhueta_as_caixas_sao_as_mesmas(self):
        import ultralytics
        from jogadores import so_caixas
        from ultralytics import YOLO
        fotos = [cv2.imread(str(f)) for f in sorted((Path(ultralytics.__file__).parent / "assets").glob("*.jpg"))]
        self.assertTrue(fotos)
        com, sem = YOLO(str(AQUI / "yolo11n-seg.pt")), so_caixas()
        for foto in fotos:
            a, b = (m(foto, classes=[0], verbose=False)[0].boxes.data.numpy() for m in (com, sem))
            self.assertGreater(len(a), 0)
            np.testing.assert_array_equal(a, b)


class ModeloEnxuto(NaPasta):
    def test_a_mesma_resposta_com_menos_contas(self):
        """Num pedaço pequeno de modelo com a mesma receita: ampliar, juntar e filtrar."""
        import onnx
        import torch
        from onnx.reference import ReferenceEvaluator
        from navegador import enxugar, so_os_pesos

        class Mini(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.a, self.b = torch.nn.Conv2d(3, 8, 3, padding=1), torch.nn.Conv2d(8, 6, 3, padding=1)
                self.c, self.d = torch.nn.Conv2d(6 + 8, 5, 3, padding=1), torch.nn.Conv2d(5, 2, 1)

            def forward(self, x):
                a = torch.relu(self.a(x))
                b = torch.relu(self.b(torch.nn.functional.max_pool2d(a, 2)))
                b = torch.nn.functional.interpolate(b, scale_factor=2, mode="nearest")
                return torch.sigmoid(self.d(torch.relu(self.c(torch.cat([b, a], 1)))))

        torch.manual_seed(4)
        mini = Mini()
        with torch.no_grad():
            for p in mini.parameters():
                p.copy_(p.half().float())                    # os pesos viajam em 16 bits: aqui já nascem assim
        with contextlib.redirect_stdout(io.StringIO()):
            torch.onnx.export(mini, torch.zeros(1, 3, 32, 48), "mini.onnx", input_names=["x"], output_names=["y"],
                              dynamic_axes={"x": {0: "n"}, "y": {0: "n"}}, opset_version=17, dynamo=False)
        x = np.random.default_rng(0).random((1, 3, 32, 48), np.float32)
        rodar = lambda m: ReferenceEvaluator(m).run(None, {"x": x})[0]
        antes = onnx.load("mini.onnx")
        certo = rodar(antes)
        leve = enxugar(onnx.load("mini.onnx"))
        onnx.checker.check_model(leve)
        self.assertNotIn("Resize", {n.op_type for n in leve.graph.node})
        self.assertLess(np.abs(rodar(leve) - certo).max(), 2e-6)
        # e o que o placa.js lê: os mesmos filtros, inteiros, na ordem em que a conta passa por eles
        esperado = b"".join(p.detach().numpy().astype(tipo).tobytes() for c in (mini.a, mini.b, mini.c, mini.d)
                            for p, tipo in ((c.weight, np.float16), (c.bias, np.float32)))
        self.assertEqual(so_os_pesos(leve), esperado)


if __name__ == "__main__":
    unittest.main()
