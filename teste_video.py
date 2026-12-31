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
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np

import estabilizar
import rastrear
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


    def test_camera_de_tv_que_da_zoom_e_troca_por_um_close(self):
        parado = cv2.resize(ginasio(), (1280, 720), interpolation=cv2.INTER_AREA)
        cena, cantos = estabilizar.Cena(parado), np.float64([[0, 0, 1], [1280, 0, 1], [1280, 720, 1], [0, 720, 1]]).T
        for zoom, dx in ((1.0, 0), (1.03, 12), (1.06, 20), (1.1, 30), (0.95, -14)):            # cada quadro parte da matriz do anterior ou acha a sua do zero
            M = np.float64([[zoom, 0, dx + 640 * (1 - zoom)], [0, zoom, 360 * (1 - zoom)], [0, 0, 1]])
            H = cena.alinhar(cv2.warpPerspective(parado, M, (1280, 720), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE))
            self.assertIsNotNone(H, zoom)
            volta = H @ M @ cantos
            self.assertLess(np.linalg.norm((volta / volta[2] - cantos)[:2], axis=0).max(), 1.0, zoom)
        close = np.full_like(parado, (40, 60, 200))
        cv2.circle(close, (640, 360), 250, (180, 200, 230), -1)
        self.assertIsNone(cena.alinhar(close))

    def test_o_clipe_gravado_tem_as_cores_do_original(self):
        parado = cv2.resize(ginasio(), (1280, 720), interpolation=cv2.INTER_AREA)
        g = estabilizar.Gravador("cor.mp4", 30, 1280, 720)
        for _ in range(12):
            g.write(estabilizar.levar_yuv(parado, FIRME))
        g.release()
        saiu = [q for _, q in estabilizar.quadros("cor.mp4")]
        self.assertEqual(len(saiu), 12)
        self.assertLess(np.abs((saiu[5].astype(int) - parado).mean((0, 1))).max(), 2.5)       # com a etiqueta de cor errada, a diferença passa de 4

    def test_so_grava_de_novo_o_video_que_precisa(self):
        serve = "  Stream #0:0(und): Video: h264 (High) (avc1 / 0x31637661), yuv420p(tv, bt709, progressive), 1920x1080 [SAR 1:1 DAR 16:9], 3077 kb/s, 50 fps, 50 tbr, 12800 tbn (default)"
        self.assertTrue(rastrear.ja_serve(serve))
        for de, para in (("h264", "hevc"), ("yuv420p(", "yuv420p10le("), ("1920x1080", "3840x2160"), ("50 fps, 50 tbr", "29.97 fps, 30 tbr"), ("50 fps, 50 tbr", "120 fps, 120 tbr"),
                         ("progressive", "top first"), ("SAR 1:1", "SAR 4:3"), ("(default)", "(default)\n      displaymatrix: rotation of -90.00 degrees")):
            self.assertFalse(rastrear.ja_serve(serve.replace(de, para)), para)
        self.assertFalse(rastrear.ja_serve(""))


class DeUmaVez(NaPasta):
    """O preparo numa passada só tem de dar o mesmo que o caminho em passadas."""

    OUTRO_BRANCO = [1.3, 1.02, 0.82]

    def gravar(self, nome, quadros, *como, fps=30):
        p = subprocess.Popen([rastrear.ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1280x720", "-r", str(fps), "-i", "-",
                              *como, "-pix_fmt", "yuv420p", nome], stdin=subprocess.PIPE)
        for q in quadros:
            p.stdin.write(q.tobytes())
        p.stdin.close()
        self.assertEqual(p.wait(), 0)

    def jogo(self, quantos, tremor=0.0, repete=1, muda_a_cor=False):
        fundo, rng = cv2.resize(ginasio(), (1280, 720), interpolation=cv2.INTER_AREA), np.random.default_rng(5)
        for n in range(quantos):
            q = fundo.copy()
            x = 330 + 6 * n
            cv2.rectangle(q, (x, 250), (x + 90, 600), (250, 250, 250), -1)
            if muda_a_cor and n >= quantos // 2:           # o celular mudou o branco sozinho
                q = np.clip(q * self.OUTRO_BRANCO, 0, 255).astype(np.uint8)
            if tremor:
                q = cv2.warpAffine(q, np.float64([[1, 0, rng.uniform(-tremor, tremor)], [0, 1, rng.uniform(-tremor, tremor)]]), (1280, 720), borderMode=cv2.BORDER_REPLICATE)
            for _ in range(repete):
                yield q

    def comparar(self, video):
        with contextlib.redirect_stdout(io.StringIO()):
            estabilizar.de_uma_vez(video, "novo.mp4", rastrear.FILTRO, True)
            rastrear.normalizar(video, "entrada.mp4")
            estabilizar.main("entrada.mp4", "velho.mp4")
        novo, velho = (json.loads(Path(n).read_text()) for n in ("novo.json", "velho.json"))
        self.assertEqual({k: novo[k] for k in ("continuo", "cortes", "tempos")}, {k: velho[k] for k in ("continuo", "cortes", "tempos")})
        self.assertAlmostEqual(novo["duracao"], velho["duracao"], delta=0.1)
        a, b = ([q for _, q in estabilizar.quadros(n)] for n in ("novo.mp4", "velho.mp4"))
        self.assertEqual((len(a), a[0].shape), (len(b), b[0].shape))
        self.assertGreater(min(cv2.PSNR(p, q) for p, q in zip(a[::10], b[::10])), 30)
        info = json.loads(Path("bola_info.json").read_text())
        self.assertEqual((info["quadros"], info["altura"], info["largura"]), (len(a), *a[0].shape[:2]))
        self.assertEqual(os.path.getsize("fundo.raw"), 512 * 288 * 3)
        self.assertEqual(len([1 for _ in estabilizar.quadros("bola.h264")]), len(a))
        return novo, a

    def test_os_trechos_saem_iguais_sem_esperar_o_fim(self):
        sorte = np.random.default_rng(8)
        for caso in range(3000):
            validos = [bool(v) for tamanho in sorte.integers(1, 30, sorte.integers(1, 14)) for v in [sorte.random() < 0.6] * int(tamanho if sorte.random() < 0.6 else 1 + tamanho % 5)]
            minimo, ficam, cortes = int(sorte.integers(1, 25)), [], []
            trechos = estabilizar.Trechos(minimo)
            for n, v in enumerate(validos):
                prontos = trechos.por(n, v)
                if trechos.comecou:
                    cortes.append(len(ficam))
                ficam += [i for i, _ in prontos]
                self.assertTrue(all(falhou != validos[i] for i, falhou in prontos))
            certos = estabilizar.sequencias(validos, minimo)
            self.assertEqual(ficam, [i for ini, fim in certos for i in range(ini, fim)], (caso, minimo, validos))
            self.assertEqual(len(cortes), len(certos))

    def test_o_mesmo_clipe_do_caminho_em_passadas(self):
        self.gravar("tremido.mp4", self.jogo(90, tremor=3), "-c:v", "mpeg4", "-q:v", "2")
        self.comparar("tremido.mp4")

    def test_quadro_repetido_sai(self):
        self.gravar("repetido.mp4", self.jogo(90, repete=2), "-c:v", "mpeg4", "-q:v", "2", fps=60)
        novo, a = self.comparar("repetido.mp4")
        self.assertEqual(len(a), 90)

    def test_celular_virado(self):
        self.gravar("deitado.mp4", self.jogo(80), "-c:v", "libx264", "-preset", "ultrafast")
        subprocess.run([rastrear.ffmpeg(), "-v", "error", "-y", "-display_rotation", "90", "-i", "deitado.mp4", "-c", "copy", "virado.mp4"], check=True)
        _, a = self.comparar("virado.mp4")
        self.assertEqual(a[0].shape[:2], (1280, 720))

    def test_mudar_a_cor_nao_e_mudar_de_camera(self):
        """O celular ajusta o branco sozinho. Antes esses quadros eram jogados fora, com os pontos que havia neles."""
        self.gravar("cor.mp4", self.jogo(90, muda_a_cor=True), "-c:v", "mpeg4", "-q:v", "2")
        novo, a = self.comparar("cor.mp4")
        self.assertEqual((len(a), novo["cortes"]), (90, [0]))
        antes, depois = ginasio(), np.clip(ginasio() * self.OUTRO_BRANCO, 0, 255).astype(np.uint8)
        self.assertFalse(estabilizar.mesma_cena(estabilizar.pequeno(depois), estabilizar.pequeno(antes)))      # só pela cor, pareceria outra câmera
        cena = estabilizar.Cena(antes)
        self.assertIs(cena.alinhar(depois), FIRME)
        escuro = np.clip((antes / 255.0) ** 1.8 * 200, 0, 255).astype(np.uint8)                                  # a luz também mudou
        self.assertIsNone(cena.tripe.medir(escuro))
        self.assertIs(cena.alinhar(escuro), FIRME)
        self.assertIsNone(cena.alinhar(cv2.flip(depois, 1)))                                                     # outra câmera continua sendo outra

    def test_o_que_ja_serve_nao_e_gravado_de_novo(self):
        self.gravar("firme.mp4", self.jogo(90), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12")
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(estabilizar.SemPressa):
            estabilizar.de_uma_vez("firme.mp4", "novo.mp4", rastrear.FILTRO, True, True)
        self.assertFalse([n for n in ("novo.mp4", "bola.h264", "bola.h264.part") if os.path.exists(n)])


class LerAV1(NaPasta):
    """O leitor rápido de AV1 só pode existir se entregar o que o ffmpeg entregaria, bit a bit."""
    def setUp(self):
        try:
            import av  # noqa: F401
        except ImportError:
            self.skipTest("sem a biblioteca av")
        super().setUp()

    def gravar(self, nome, larg, alt, fps, cor=None, formato="yuv420p", quadros=20):
        import av
        sorte = np.random.default_rng(3)
        fundo = cv2.resize(sorte.integers(0, 255, (alt // 40, larg // 40, 3), np.uint8), (larg, alt), interpolation=cv2.INTER_CUBIC)
        with av.open(nome, "w") as saida:
            v = saida.add_stream("libsvtav1", rate=fps, options={"preset": "10"})
            v.codec_context.width, v.codec_context.height, v.codec_context.pix_fmt = larg, alt, formato
            if cor:
                v.codec_context.colorspace, v.codec_context.color_range = cor
            for n in range(quadros):
                q = av.VideoFrame.from_ndarray(np.roll(fundo, 6 * n, axis=1), "bgr24").reformat(format=formato)
                for p in v.encode(q):
                    saida.mux(p)
            for p in v.encode():
                saida.mux(p)
        return nome

    def dos_dois(self, nome):
        cor = "out_color_matrix=bt601:out_range=tv"
        rapido = estabilizar.ler_av1(nome, rastrear.FILTRO, f"flags={estabilizar.SUAVE}:{cor}")
        cru = subprocess.run([rastrear.ffmpeg(), "-v", "error", "-i", nome, "-an", "-sws_flags", estabilizar.SUAVE, "-vf", f"{rastrear.FILTRO},scale={cor}", "-pix_fmt", "yuv420p", "-f", "rawvideo", "-"],
                             capture_output=True, check=True).stdout
        return rapido, cru

    def test_igual_ao_ffmpeg_bit_a_bit(self):
        for nome, larg, alt, fps, cor in (("do jogo.mp4", 1920, 1080, 60, (1, 1)), ("ção em pé.mp4", 720, 1280, 30, None), ("depressa.mp4", 1280, 720, 90, None), ("ntsc.mkv", 1280, 720, Fraction(30000, 1001), None)):
            with self.subTest(nome):
                rapido, cru = self.dos_dois(self.gravar(nome, larg, alt, fps, cor))
                quadros = list(rapido)
                self.assertGreater(len(quadros), 12)
                self.assertEqual(b"".join(q.tobytes() for q in quadros), cru)

    def test_no_que_nao_e_o_caso_fica_o_ffmpeg(self):
        em_pe = self.gravar("base.mp4", 320, 240, 30)
        subprocess.run([rastrear.ffmpeg(), "-v", "error", "-y", "-display_rotation", "90", "-i", em_pe, "-c", "copy", "girado.mp4"], check=True)
        subprocess.run([rastrear.ffmpeg(), "-v", "error", "-y", "-i", em_pe, "-c:v", "libx264", "h264.mp4"], check=True)
        Path("ruim.mp4").write_bytes(b"nada")
        for nome in ("girado.mp4", "h264.mp4", "ruim.mp4", "nao_existe.mp4", self.gravar("grande.mp4", 2560, 1440, 30, quadros=3), self.gravar("dez.mp4", 320, 240, 30, formato="yuv420p10le")):
            self.assertIsNone(estabilizar.ler_av1(nome, rastrear.FILTRO, "out_range=tv"), nome)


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


class Tela(unittest.TestCase):
    MESA = {"pontos": [[800, 380], [1110, 380], [1130, 566], [790, 566]]}

    def jogo(self, x1, y1, x2, y2, quadros=100):
        """Dois jogadores: um no canto de cima e outro no de baixo da caixa."""
        return {str(n): {"LONGE": {"caixa": [x2 - 120, y1, x2, y1 + 240]}, "PERTO": {"caixa": [x1, y2 - 300, x1 + 200, y2]}} for n in range(quadros)}

    def test_nada_tapa_nada_em_nenhum_formato(self):
        for formato, (W, H) in video.TAMANHOS.items():
            for proporcao in (0.56, 0.74, 0.9, 1.22, 4 / 3, 1.6, 16 / 9, 2.1):
                for pes in (0.7, 0.85, 1.0):
                    for de_tras in (True, False):
                        for com_placar in (True, False):
                            caso = formato, proporcao, pes, de_tras, com_placar
                            L = video.arrumar(*caso)
                            letra = lambda x, y, a, larg: (x, y, larg, a)
                            caixas = {"placar": L["placar"], "mesa": L["mesa"], "velocimetro": L["velocimetro"], "golpes": letra(*L["golpes"], L["golpes"][2] * 1.1)}
                            for nome, (x, y, l, a) in {**caixas, "video": L["video"]}.items():
                                self.assertTrue(x >= 0 and y >= 0 and x + l <= W and y + a <= H and l > 40 and a >= 60, (caso, nome, (x, y, l, a)))
                            nomes = list(caixas)
                            for i, um in enumerate(nomes):
                                for outro in nomes[i + 1:]:
                                    (x, y, l, a), (x2, y2, l2, a2) = caixas[um], caixas[outro]
                                    self.assertFalse(x < x2 + l2 and x2 < x + l and y < y2 + a2 and y2 < y + a, (caso, um, caixas[um], outro, caixas[outro]))
                            if L["some"]:
                                self.assertTrue(0 <= L["some"][0] < L["some"][1] <= L["video"][3], caso)

    def test_o_recorte_chega_perto_sem_cortar_ninguem(self):
        for largura, altura, caixa in ((1920, 1080, (600, 100, 1310, 860)), (1920, 1080, (60, 300, 1880, 900)), (1080, 1920, (100, 200, 1060, 1500)), (1280, 720, (0, 204, 860, 720))):
            jogo = self.jogo(*caixa)
            mesa = {"pontos": [[p[0] * largura / 1920, p[1] * altura / 1080] for p in self.MESA["pontos"]]}
            for formato, alvo in video.ALVO.items():
                x, y, l, a = video.enquadrar_de_perto(jogo, mesa, largura, altura, alvo)
                self.assertTrue(x >= 0 and y >= 0 and x + l <= largura and y + a <= altura, (formato, x, y, l, a))
                self.assertTrue(x <= caixa[0] + 1 and y <= caixa[1] + 1 and x + l >= caixa[2] - 1 and y + a >= caixa[3] - 1, (formato, caixa, (x, y, l, a)))
        folgado, perto = video.enquadrar(self.jogo(600, 100, 1310, 860), self.MESA, 1920, 1080), video.enquadrar_de_perto(self.jogo(600, 100, 1310, 860), self.MESA, 1920, 1080, video.ALVO["vertical"])
        self.assertLess(perto[2], 0.7 * folgado[2])

    def test_ampliar_anda_liso(self):
        """A conta rápida tem de dar a mesma imagem que a conta direta, também quando o começo cai no meio de um pixel."""
        q = cv2.resize(ginasio(), (960, 540), interpolation=cv2.INTER_AREA)
        for k in range(12):
            esc, x, y = 1.37 + 0.011 * k, 100 + 3.37 * k, 20 + 1.71 * k
            meio = (esc - 1) / 2
            direta = cv2.warpAffine(q, np.float32([[esc, 0, meio - x * esc], [0, esc, meio - y * esc]]), (900, 600), flags=cv2.INTER_CUBIC)
            self.assertGreater(cv2.PSNR(video.ampliar(q, x, y, esc, 900, 600), direta), 38, k)
        self.assertEqual(video.ampliar(q, 500.4, 200.2, 1.5, 700, 520).shape, (520, 700, 3))      # na beirada, repete a última linha

    def test_quantos_replays(self):
        rali = lambda golpes: {"batidas": [[n, "PERTO"] for n in range(golpes)]}
        self.assertEqual(video.escolher_replays([rali(2)], set(), [0]), [])
        self.assertEqual(video.escolher_replays([{**rali(3), "com_saque": True}], set(), [0]), [])                  # o saque não conta
        self.assertEqual(video.escolher_replays([rali(5), rali(9), rali(9)], set(), [0, 30, 50]), [2])
        self.assertEqual(video.escolher_replays([rali(5), rali(9), rali(9)], {2}, [0, 30, 50]), [1])
        self.assertEqual(len(video.escolher_replays([rali(5)] * 12, set(), [0] * 12)), 2)
        self.assertEqual(len(video.escolher_replays([rali(5)] * 90, set(), [0] * 90)), 3)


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
