"""Confere os pontos em dois vídeos reais marcados à mão (exemplos/) e em partidas inventadas em 3D (partida_falsa.py).
Uso: python teste_pontos.py"""
import json
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from partida_falsa import conferir, partida
from pontos import achar_pontos, ligar, notas_dos_quadros
from trajeto import Camera, escolher

AQUI = Path(__file__).resolve().parent


def exemplo(nome):
    d = json.loads((AQUI / "exemplos" / f"{nome}.json").read_text(encoding="utf-8"))
    return d, Camera(d["mesa"], d["largura"], d["altura"]), {int(k): v for k, v in d["candidatas"].items()}


def simular(caso):
    vista, fps, semente = caso
    camera, manchas, verdade, _ = partida(semente, vista, 6, fps)
    return caso, conferir(verdade, achar_pontos(manchas, camera, fps)[1], fps)


class Reais(unittest.TestCase):
    def test_a_bola_fica_na_mesa_certa(self):
        for nome, minimo in (("ginasio", 0.97), ("tv", 0.97)):
            d, camera, manchas = exemplo(nome)
            pos = escolher(manchas, camera, d["fps"])
            certo = sum(int(f) in pos and np.hypot(*np.subtract(pos[int(f)], manchas[int(f)][i][:2])) < d["largura"] / 100
                        for f, i in d["bola_certa"].items())
            self.assertGreaterEqual(certo / len(d["bola_certa"]), minimo, nome)

    def test_cada_golpe_no_lado_certo_e_na_hora_certa(self):
        for nome in ("ginasio", "tv"):
            d, camera, manchas = exemplo(nome)
            _, pontos = achar_pontos(manchas, camera, d["fps"])
            self.assertEqual(len(pontos), 1, nome)
            p = pontos[0]
            self.assertEqual([l + 1 for _, l in p["batidas"]], [l for _, l in d["golpes"]], nome)
            self.assertLessEqual(max(abs(a[0] - b[0]) for a, b in zip(p["batidas"], d["golpes"])), 0.13 * d["fps"], nome)
            self.assertEqual((p["saca"] + 1, p["perdeu"] + 1, p["como"]), (d["golpes"][0][1], d["perdeu"], d["como"]), nome)
            if "quiques" in d:
                self.assertEqual([q["lado"] + 1 for q in p["quiques"]], [l for _, l in d["quiques"]])
                vistos = [abs(q["quadro"] - f) for q, (f, _) in zip(p["quiques"], d["quiques"]) if q["visto"]]
                self.assertLessEqual(max(vistos), 2)

    def test_esquerda_e_direita_de_quem_joga(self):
        # ginásio: o quique do quadro 73 foi no canto direito e fundo de quem está perto da câmera
        d, camera, manchas = exemplo("ginasio")
        q = achar_pontos(manchas, camera, d["fps"])[1][0]["quiques"][4]
        self.assertEqual(q["lado"], 0)
        self.assertGreater(min(q["u"], q["v"]), 0.75)
        # TV: a bola do quadro 100 caiu na esquerda de quem está perto, bem no fundo
        d, camera, manchas = exemplo("tv")
        q = achar_pontos(manchas, camera, d["fps"])[1][0]["quiques"][5]
        self.assertEqual(q["lado"], 0)
        self.assertLess(q["u"], 0.3)
        self.assertGreater(q["v"], 0.55)

    def test_entre_instantes_iguais_vale_o_que_encaixa_melhor(self):
        # trecho real em que dois instantes chegam na nota máxima. Ficando com o primeiro, a bola parecia voltar, o quique
        # não servia para a troca de bola e o ponto perdia dois golpes
        camera = Camera([[729, 477], [778, 380.7], [540, 370], [343, 450]], 1280, 720)
        lugares = [(609.2, 329.6), (612.7, 326.9), (615.1, 328.5), (617.0, 337.1), (618.9, 346.1), (620.4, 357.9), (621.6, 370.7), (622.9, 357.4), (622.6, 340.2), (622.2, 326.8), (623.0, 316.7), (622.5, 310.6), (622.5, 309.4)]
        pos = dict(enumerate(lugares, 150))
        q = max(notas_dos_quadros(range(154, 159), pos, camera, 23.976), key=lambda q: q["nota"])
        self.assertAlmostEqual(q["quadro"], 156, delta=0.5)
        self.assertEqual((q["lado"], bool(q["chega"])), (1, True))


class Inventadas(unittest.TestCase):
    """Partidas em 3D com tremor, bola escondida pelo jogador e outra mesa atrás. As notas mínimas têm folga: servem para
    avisar se uma mudança piorar a conta, não para dizer quanto o sistema acerta em vídeo de verdade."""
    def test_pontos_saque_e_quiques(self):
        casos = [("diagonal", 30, 1), ("fundo", 24, 2), ("alta", 30, 3), ("lado", 60, 4)]
        soma = {}
        with ProcessPoolExecutor(4) as varios:
            for _, r in varios.map(simular, casos):
                for k, v in r.items():
                    soma[k] = soma.get(k, type(v)()) + v
        print("\npartidas inventadas:", {k: v for k, v in soma.items() if not isinstance(v, list)})
        self.assertGreaterEqual(soma["achados"] / soma["pontos"], 0.95)
        self.assertLessEqual(soma["a_mais"], 1)
        self.assertGreaterEqual(soma["saque"] / soma["achados"], 0.95)
        self.assertGreaterEqual(soma["quiques_ok"] / soma["quiques"], 0.95)
        self.assertGreaterEqual(soma["lugar_do_saque_ok"] / soma["lugar_do_saque"], 0.9)      # a menos de 20 cm do lugar certo
        self.assertLess(np.median(soma["desvio"]), 0.08)
        self.assertGreaterEqual(soma["perdeu"] / soma["achados"], 0.7)

    def test_sem_bola_nao_inventa_ponto(self):
        camera, *_ = partida(1, "diagonal", 1, 30)
        self.assertEqual(achar_pontos({}, camera, 30), ({}, []))
        parada = {f: [[640.0, 400.0, 0.7, 300]] for f in range(300)}
        self.assertEqual(achar_pontos(parada, camera, 30)[1], [])

    def test_corte_de_camera_separa(self):
        q = lambda f, lado, chega=True: {"quadro": f, "lado": lado, "chega": chega, "nota": 1.0}
        troca = [q(10, 0, False), q(20, 1), q(40, 0), q(60, 1), q(80, 0), q(100, 1), q(120, 0)]
        pos = {f: [0, 0] for f in range(130)}
        self.assertEqual([len(p) for p in ligar(troca, pos, 30)], [7])
        self.assertEqual([len(p) for p in ligar(troca, pos, 30, cortes=[70])], [4, 3])


if __name__ == "__main__":
    unittest.main()
