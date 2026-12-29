"""Quanto a separação dos pontos acerta num jogo de verdade: uma partida de TV em que o placar da transmissão diz quem sacou e quem ganhou.
Uso: python teste_partida.py [--lista]

Só entram as manchas da bola (exemplos/partida.json.gz), sem imagem. Este vídeo não serve para ajustar o programa: se servir, os números
deixam de ser honestos."""
import sem_wmi  # noqa: F401  (primeiro de todos)
import gzip, json, os, sys
import numpy as np
import avaliar
from pontos import pontos_do_jogo
from trajeto import Camera

AQUI = os.path.dirname(os.path.abspath(__file__))


def comparar(pontos, ralis, segundo):
    """Liga cada rali do gabarito aos pontos achados naquele momento. Devolve as contas e uma linha para cada rali."""
    achados, usados, linhas = [{**p, "de": segundo(p["ini"]), "ate": segundo(p["fim"])} for p in pontos], set(), []
    c = {"achados": 0, "saque": [0, 0], "perdeu": [0, 0], "com certeza alta": [0, 0]}
    for r in ralis:
        aqui = [n for n, p in enumerate(achados) if n not in usados and p["de"] > r["de"] - 1.5 and min(p["ate"], r["ate"] + 0.5) - max(p["de"], r["de"] - 0.5) > 0.3]
        if not aqui:
            linhas.append((r, None, None))
            continue
        usados.update(aqui)
        primeiro, ultimo = achados[aqui[0]], achados[aqui[-1]]
        c["achados"] += 1
        if primeiro["saca"] is not None:
            c["saque"][0] += primeiro["saca"] == r["saca"]
            c["saque"][1] += 1
        if r["perdeu"] is not None:
            for nome in ("perdeu", "com certeza alta")[:1 + (ultimo["certeza"] >= 0.75)]:
                c[nome][0] += ultimo["perdeu"] == r["perdeu"]
                c[nome][1] += 1
        linhas.append((r, primeiro, ultimo))
    return c, linhas


def main():
    with gzip.open(os.path.join(AQUI, "exemplos", "partida.json.gz"), "rt", encoding="utf-8") as f:
        e = json.load(f)
    tempos = np.float64(e["tempos"])
    _, pontos = pontos_do_jogo({int(k): v for k, v in e["candidatas"].items()}, Camera(e["mesa"], e["largura"], e["altura"]), e["fps"], e["cortes"], e["tempos"])
    c, linhas = comparar(pontos, e["ralis"], lambda q: float(np.interp(q, np.arange(len(tempos)), tempos)))
    if "--lista" in sys.argv:
        for r, primeiro, ultimo in linhas:
            print(f"{r['de']:6.1f} s", r["placar"], "não achou" if not primeiro else f"saque {primeiro['saca']} (certo {r['saca']}), perdeu {ultimo['perdeu']} (certo {r['perdeu']}), {ultimo['como']}, certeza {ultimo['certeza']}")
    print(f"Achou {c['achados']} de {len(e['ralis'])} pontos. Quem sacou: {c['saque'][0]} de {c['saque'][1]}. Quem perdeu: {c['perdeu'][0]} de {c['perdeu'][1]}; "
          f"com certeza alta, {c['com certeza alta'][0]} de {c['com certeza alta'][1]}.")
    segundo = lambda q: float(np.interp(q, np.arange(len(tempos)), tempos))
    um_a_um = avaliar.medir([{**p, "de": segundo(p["ini"]), "ate": segundo(p["fim"])} for p in pontos], e["ralis"])
    avaliar.contar(um_a_um, "--lista" in sys.argv)
    # um pouco abaixo do medido em 24/12/2026 (40; 25 de 33; 25 de 31; 10 de 10): só acusa piora de verdade
    assert c["achados"] >= 37, "acha menos pontos do que antes"
    assert c["saque"][0] >= 0.68 * c["saque"][1] and c["saque"][1] >= 28, "erra mais quem sacou"
    assert c["perdeu"][0] >= 0.72 * c["perdeu"][1], "erra mais quem perdeu"
    assert c["com certeza alta"][0] >= 0.9 * c["com certeza alta"][1] and c["com certeza alta"][1] >= 7, "a certeza alta deixou de merecer o nome"
    print("OK    partida de verdade")


if __name__ == "__main__":
    main()
