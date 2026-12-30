"""Confere os pontos em dois vídeos reais marcados à mão (exemplos/) e em partidas inventadas em 3D (partida_falsa.py).
Uso: python teste_pontos.py"""
import json
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from partida_falsa import conferir, partida
from pontos import FREOU, achar_pontos, desatualizados, devolvidas, freada, iguais, julgar, ligar, notas_dos_quadros
from trajeto import Camera, escolher

AQUI = Path(__file__).resolve().parent


def exemplo(nome):
    d = json.loads((AQUI / "exemplos" / f"{nome}.json").read_text(encoding="utf-8"))
    return d, Camera(d["mesa"], d["largura"], d["altura"]), {int(k): v for k, v in d["candidatas"].items()}


def simular(caso):
    vista, fps, semente = caso
    camera, manchas, verdade, _ = partida(semente, vista, 6, fps)
    return caso, conferir(verdade, achar_pontos(manchas, camera, fps)[1], fps)


def simular_saques(caso):
    """[(sacou quem devia, segundos entre a raquetada achada e a de verdade)] com a bola jogada bem alto, de uma mão que se mexe."""
    vista, fps, semente = caso
    camera, manchas, verdade, _ = partida(semente, vista, 7, fps, alto=(3.5, 5.5))
    achados, saida = achar_pontos(manchas, camera, fps)[1], []
    for v in verdade:
        ini, fim = v["golpes"][0][0], max(v["golpes"][-1][0], v["quiques"][-1][0])
        p = max(achados, key=lambda p: min(fim, p["fim"]) - max(ini, p["ini"]))
        saida.append((p["saca"] == v["saca"], (p["batidas"][0][0] - ini) / fps))
    return saida


class Rede(unittest.TestCase):
    def test_a_rede_para_a_bola_e_a_mesa_nao(self):
        d, camera, _ = exemplo("ginasio")
        fps, passo = 30, 5 / 30                            # 5 m/s
        for lado in (0, 1):
            for resta, parou in ((0.8, False), (0.5, False), (0.1, True), (-0.2, True)):
                # da outra metade até 30 cm depois da rede; dali em diante sobra só uma parte da velocidade
                anda = [0.3 + passo * n * (1 if n < 0 else resta) for n in range(-5, 5)]
                pos = {100 + n: camera.ver([[1.37 + a * (1 if lado else -1), 0.7, 0.02 + 0.02 * abs(n)]])[0] for n, a in zip(range(-5, 5), anda)}
                sobrou = freada(camera, pos, fps, 95, {"quadro": 100, "lado": lado, "y": 0.7})
                self.assertAlmostEqual(sobrou, resta, delta=0.1)
                self.assertEqual(sobrou < FREOU, parou)
        self.assertIsNone(freada(camera, {f: p for f, p in pos.items() if f <= 100}, fps, 95, {"quadro": 100, "lado": 1, "y": 0.7}))    # sumiu logo depois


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

    def test_a_bola_jogada_para_o_alto_nao_e_o_saque(self):
        """Nestes dois a análise contava a bola ainda na mão, ou no ar, como saque e como golpe; num deles trocava quem sacou."""
        d = json.loads((AQUI / "exemplos" / "lancamentos.json").read_text(encoding="utf-8"))
        camera = Camera(d["mesa"], d["largura"], d["altura"])
        for n, s in enumerate(d["saques"]):
            p = achar_pontos({int(k): v for k, v in s["candidatas"].items()}, camera, d["fps"], (), s["tempos"])[1][0]
            self.assertEqual(p["saca"], s["saca"], n)
            self.assertLessEqual(abs(p["batidas"][0][0] - s["raquetada"]), 3, n)
            self.assertGreater(p["quiques"][0]["quadro"], s["raquetada"], n)
            self.assertEqual([q["lado"] for q in p["quiques"][:2]], [s["saca"], 1 - s["saca"]], n)

    def test_a_bola_devolvida_a_quem_vai_sacar_nao_e_ponto(self):
        """Entre dois pontos a bola volta devagar por cima da mesa. Aqui, a 30 quadros por segundo."""
        def trecho(ini, saca, lenta=True, quiques=2, golpes=1):
            q = ini + (24 if lenta else 14)
            return {"ini": ini, "fim": ini + 40, "saca": saca, "batidas": [[ini, saca]] * golpes, "quiques": [{"quadro": ini + 5}, {"quadro": q}, {"quadro": q + 10}][:quiques]}
        fica = lambda *l, **k: [p["ini"] for p in l if not any(p is d for d in devolvidas(list(l), lambda f: f / 30, **k))]
        ponto = trecho(200, 1, golpes=5)
        self.assertEqual(fica(trecho(100, 0), ponto), [200])
        self.assertEqual(fica(trecho(100, 0, lenta=False), ponto), [100, 200])          # saque de verdade que ninguém devolveu
        self.assertEqual(fica(trecho(100, 1), ponto), [100, 200])                      # quem saca é o mesmo
        self.assertEqual(fica(trecho(100, 0, golpes=3), ponto), [100, 200])            # houve troca de bola
        self.assertEqual(fica(trecho(100, 0), {**ponto, "ini": 400}), [100, 400])      # deu tempo de jogar um ponto
        self.assertEqual(fica(trecho(100, 0), ponto, cortes=[150]), [100, 200])        # a câmera cortou: não se sabe quanto tempo passou
        self.assertEqual(fica(trecho(100, 0), {**ponto, "saca": None}), [100, 200])
        self.assertEqual((fica(), fica(ponto)), ([], [200]))

    def test_versao_antiga_e_separada_de_novo(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "pontos.json"
            for conteudo, velho in (({"pontos": []}, True), ({"versao": 1}, True), ({"versao": 99}, False)):
                arquivo.write_text(json.dumps(conteudo))
                self.assertEqual(desatualizados(arquivo), velho)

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

    def test_saque_com_a_bola_jogada_alto(self):
        with ProcessPoolExecutor(4) as varios:
            saques = [x for r in varios.map(simular_saques, [("alta", 30, 1), ("fundo", 60, 12), ("tv", 30, 3), ("tv", 60, 2)]) for x in r]
        certo, atraso = np.array(saques, float).T
        print(f"\nsaques: quem sacou {certo.mean():.0%}, raquetada a {1000 * np.median(np.abs(atraso)):.0f} ms da de verdade, adiantada em {np.mean(atraso < -0.08):.0%}")
        self.assertGreaterEqual(certo.mean(), 0.9)
        self.assertLessEqual(np.mean(atraso < -0.08), 0.05)
        self.assertLess(np.median(np.abs(atraso)), 0.05)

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
