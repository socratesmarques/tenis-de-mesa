"""Mede a separação dos pontos contra um gabarito, ligando cada trecho achado a no máximo um rali, e cada rali a no máximo um trecho.

    python avaliar.py partida.json.gz [outras.json.gz ...] [--lista]          mede, com um resumo para cada tipo de vista
    python avaliar.py --cadastrar PASTA GABARITO.csv SAIDA.json.gz --vista celular_lateral --autorizado "quem autorizou e quando"

Como cadastrar uma partida e a regra usada: exemplos/AVALIAR.md. As partidas daqui servem para medir, e não para ajustar o programa."""
import sem_wmi  # noqa: F401  (primeiro de todos)
import argparse, csv, gzip, json, os, sys

VISTAS = ("tv", "celular_lateral", "celular_fundo")
SOBREPOR = 0.5                                             # quanto do mais curto dos dois precisa estar dentro do outro
FAIXAS = [("alta", 0.75, 9), ("média", 0.4, 0.75), ("sem palpite na tela", 0, 0.4)]


def sobreposicao(a, b):
    """Que parte do mais curto dos dois está dentro do outro, de 0 a 1."""
    curto = min(a["ate"] - a["de"], b["ate"] - b["de"])
    return max(0.0, min(a["ate"], b["ate"]) - max(a["de"], b["de"])) / curto if curto > 0 else 0.0


def ligar(achados, ralis):
    """[(índice do achado, índice do rali)]: a ligação um a um, na ordem do tempo, com mais pares; entre iguais, a de maior sobreposição."""
    n, m = len(achados), len(ralis)
    melhor = [[(0, 0.0)] * (m + 1) for _ in range(n + 1)]
    for i in range(n):
        for j in range(m):
            opcoes, s = [melhor[i][j + 1], melhor[i + 1][j]], sobreposicao(achados[i], ralis[j])
            if s >= SOBREPOR:
                opcoes.append((melhor[i][j][0] + 1, melhor[i][j][1] + s))
            melhor[i + 1][j + 1] = max(opcoes)
    pares, i, j = [], n, m
    while i and j:
        if melhor[i][j] == melhor[i - 1][j]:
            i -= 1
        elif melhor[i][j] == melhor[i][j - 1]:
            j -= 1
        else:
            i, j = i - 1, j - 1
            pares.append((i, j))
    return pares[::-1]


def medir(achados, ralis):
    """As contas todas. `achados`: {de, ate, saca, perdeu, certeza}, em segundos; `ralis`: {de, ate, saca, perdeu}, com None no que o gabarito não diz."""
    achados, ralis = sorted(achados, key=lambda a: a["de"]), sorted(ralis, key=lambda r: r["de"])
    pares = ligar(achados, ralis)
    com_rali, com_achado = {a for a, _ in pares}, {r for _, r in pares}
    toca = [[sobreposicao(a, r) >= SOBREPOR for r in ralis] for a in achados]
    c = {"ralis": len(ralis), "achados": len(achados), "certos": len(pares), "saque": [0, 0, 0], "perdeu": [0, 0, 0], "por certeza": {nome: [0, 0] for nome, *_ in FAIXAS},
         "fragmentados": [r for r in range(len(ralis)) if sum(linha[r] for linha in toca) > 1], "fundidos": [a for a, linha in enumerate(toca) if sum(linha) > 1],
         "a mais": [(achados[a]["de"], achados[a]["ate"]) for a in range(len(achados)) if a not in com_rali],
         "faltaram": [(ralis[r]["de"], ralis[r]["ate"]) for r in range(len(ralis)) if r not in com_achado]}
    for a, r in pares:
        a, r = achados[a], ralis[r]
        for nome, campo in (("saque", "saca"), ("perdeu", "perdeu")):              # [certos, palpites dados, quantos o gabarito sabe]
            if r[campo] is not None:
                c[nome][2] += 1
                if a[campo] is not None:
                    c[nome][1] += 1
                    c[nome][0] += a[campo] == r[campo]
        if r["perdeu"] is not None and a["perdeu"] is not None:
            nome = next(nome for nome, de, ate in FAIXAS if de <= a["certeza"] < ate)
            c["por certeza"][nome][0] += a["perdeu"] == r["perdeu"]
            c["por certeza"][nome][1] += 1
    return c


def notas(c):
    """(precisão, revocação, F1); None quando não há o que dividir."""
    p, r = c["certos"] / c["achados"] if c["achados"] else None, c["certos"] / c["ralis"] if c["ralis"] else None
    return p, r, 2 * c["certos"] / (c["achados"] + c["ralis"]) if c["achados"] + c["ralis"] else None


def somar(contas):
    """Várias partidas da mesma vista numa conta só. As listas de tempos ficam com cada partida."""
    c = {k: sum(x[k] for x in contas) for k in ("ralis", "achados", "certos")}
    for k in ("saque", "perdeu"):
        c[k] = [sum(v) for v in zip(*(x[k] for x in contas))]
    c["por certeza"] = {nome: [sum(v) for v in zip(*(x["por certeza"][nome] for x in contas))] for nome, *_ in FAIXAS}
    c.update({k: [y for x in contas for y in x[k]] for k in ("fragmentados", "fundidos", "a mais", "faltaram")})
    return c


def contar(c, lista=False):
    pct = lambda x: "sem dado" if x is None else f"{100 * x:.1f}%".replace(".", ",")
    p, r, f = notas(c)
    tempos = lambda t: ", ".join(f"{de:.1f}-{ate:.1f} s" for de, ate in t) or "nenhum"
    print(f"  um a um: {c['certos']} pares entre {c['achados']} trechos achados e {c['ralis']} ralis. Precisão {pct(p)} ({c['certos']}/{c['achados']}), revocação {pct(r)} ({c['certos']}/{c['ralis']}), F1 {pct(f)}")
    print(f"  ralis partidos em mais de um trecho: {len(c['fragmentados'])}; trechos que juntam mais de um rali: {len(c['fundidos'])}")
    for nome, titulo in (("saque", "quem sacou"), ("perdeu", "quem perdeu")):
        certos, ditos, sabidos = c[nome]
        print(f"  {titulo}: certo em {certos} de {ditos} palpites; palpite em {ditos} dos {sabidos} pares em que o gabarito sabe")
    print("  quem perdeu, por certeza: " + "; ".join(f"{nome}: {a} de {b}" for nome, (a, b) in c["por certeza"].items()))
    if lista:
        print(f"  trechos sem rali (a revisar no vídeo; o gabarito também pode ter deixado passar): {tempos(c['a mais'])}")
        print(f"  ralis sem trecho: {tempos(c['faltaram'])}")


def abrir(caminho):
    with gzip.open(caminho, "rt", encoding="utf-8") as f:
        return json.load(f)


def achar(e):
    """Os pontos que o programa acha nesta partida, em segundos do vídeo original."""
    import numpy as np
    from pontos import pontos_do_jogo
    from trajeto import Camera
    _, pontos = pontos_do_jogo({int(k): v for k, v in e["candidatas"].items()}, Camera(e["mesa"], e["largura"], e["altura"]), e["fps"], e["cortes"], e["tempos"])
    segundo = lambda q: float(np.interp(q, np.arange(len(e["tempos"])), e["tempos"])) if e["tempos"] else q / e["fps"]
    return [{**p, "de": segundo(p["ini"]), "ate": segundo(p["fim"])} for p in pontos]


def ler_gabarito(caminho):
    """CSV com ponto e vírgula: de;ate;saca;perdeu. Tempos em segundos; saca e perdeu são 0, 1 ou vazio."""
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        linhas = list(csv.DictReader(f, delimiter=";"))
    numero, lado = lambda t: float(t.replace(",", ".")), lambda t: int(t) if t.strip() else None
    ralis = sorted(({"de": numero(l["de"]), "ate": numero(l["ate"]), "saca": lado(l["saca"]), "perdeu": lado(l["perdeu"])} for l in linhas), key=lambda r: r["de"])
    for r, seguinte in zip(ralis, ralis[1:] + [None]):
        if r["ate"] <= r["de"] or not {r["saca"], r["perdeu"]} <= {0, 1, None} or seguinte and seguinte["de"] < r["ate"]:
            raise ValueError(f"o rali que começa em {r['de']} s tem o tempo ou o lado errado, ou entra no seguinte")
    return ralis


def cadastrar(pasta, gabarito, saida, vista, autorizado):
    """Junta o que a análise deixou na pasta do vídeo com o gabarito. Vão só as manchas da bola e os números: nenhuma imagem, nenhum nome."""
    import cv2
    ler = lambda nome: json.load(open(os.path.join(pasta, nome), encoding="utf-8"))
    bola, mesa, clipe = ler("bola.json"), ler("mesa.json"), ler("clip.json")
    cap = cv2.VideoCapture(os.path.join(pasta, "clip.mp4"))
    fps, largura, altura, quadros = cap.get(cv2.CAP_PROP_FPS), int(cap.get(3)), int(cap.get(4)), int(cap.get(7))
    tempos = clipe.get("tempos") or [clipe.get("inicio", 0) + q / fps for q in range(quadros)]
    with gzip.open(saida, "wt", encoding="utf-8") as f:
        json.dump({"vista": vista, "autorizado": autorizado, "largura": largura, "altura": altura, "fps": fps, "mesa": mesa["pontos"], "cortes": clipe.get("cortes", []),
                   "tempos": tempos, "candidatas": bola["candidatas"], "ralis": ler_gabarito(gabarito)}, f)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arquivos", nargs="+")
    ap.add_argument("--lista", action="store_true")
    ap.add_argument("--cadastrar", action="store_true")
    ap.add_argument("--vista", choices=VISTAS)
    ap.add_argument("--autorizado", default="")
    a = ap.parse_args()
    if a.cadastrar:
        if len(a.arquivos) != 3 or not a.vista or not a.autorizado.strip():
            ap.error("para cadastrar: PASTA GABARITO.csv SAIDA.json.gz --vista ... --autorizado \"quem autorizou e quando\"")
        return cadastrar(*a.arquivos, a.vista, a.autorizado)
    por_vista = {}
    for caminho in a.arquivos:
        e = abrir(caminho)
        if e.get("vista") != "tv" and "vista" in e and not e.get("autorizado"):
            sys.exit(f"{caminho}: falta dizer quem autorizou o uso.")
        c = medir(achar(e), e["ralis"])
        print(os.path.basename(caminho))
        contar(c, a.lista)
        por_vista.setdefault(e.get("vista", "tv"), []).append(c)
    for vista, contas in por_vista.items():                # uma vista não esconde a outra: nunca uma média de todas
        if len(contas) > 1:
            print(f"{vista}: {len(contas)} partidas")
            contar(somar(contas))


if __name__ == "__main__":
    main()
