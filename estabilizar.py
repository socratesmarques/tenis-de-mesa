"""Escolhe o trecho da câmera principal e alinha os quadros (câmera de TV que se mexe)."""
import json, os, sys
import cv2
import numpy as np


info = {"continuo": True}


def sem_repetidos(entrada):
    """Gravação de tela repete quadros; devolve só os novos e o fps real."""
    cap = cv2.VideoCapture(entrada)
    fps, novos, todos, total, ant = cap.get(cv2.CAP_PROP_FPS), [], [], 0, None
    while True:
        ok, q = cap.read()
        if not ok:
            break
        total += 1
        todos.append(q)
        g = cv2.cvtColor(q, cv2.COLOR_BGR2GRAY)
        h, w = g.shape
        meio = g[h // 7:h * 7 // 10, w // 4:w * 3 // 4]
        if ant is None or np.count_nonzero(cv2.absdiff(meio, ant) > 25) > meio.size * 0.003:
            novos.append(q)
            ant = meio
    if total and len(novos) > 0.85 * total:   # câmera de verdade: não mexe nos quadros
        return todos, fps
    info["continuo"] = False
    return novos, fps * len(novos) / max(total, 1)


def pequeno(q):
    return cv2.resize(q, (96, 54), interpolation=cv2.INTER_AREA).astype(np.int16)


def quadro_de_referencia(quadros):
    """Um quadro típico da câmera principal (a que aparece na maior parte do vídeo)."""
    mini = np.array([pequeno(q) for q in quadros])
    fundo = np.median(mini[::max(1, len(mini) // 60)], axis=0)
    return int(np.argmax((np.abs(mini - fundo).max(axis=3) < 30).mean(axis=(1, 2))))


def maior_sequencia(validos):
    melhor, ini = (0, 0), None
    for i, v in enumerate(list(validos) + [False]):
        if v and ini is None:
            ini = i
        elif not v and ini is not None:
            if i - ini > melhor[1] - melhor[0]:
                melhor = (ini, i)
            ini = None
    return melhor


def main(entrada, saida):
    quadros, fps = sem_repetidos(entrada)
    if not quadros:
        sys.exit(f"Não consegui ler {entrada}")
    ref = quadros[quadro_de_referencia(quadros)]
    ref_mini = pequeno(ref)
    h, w = ref.shape[:2]
    orb = cv2.ORB_create(4000)
    # ignora o que é fixo na TELA (placar embaixo à esquerda, logos no canto)
    mascara = np.full((h, w), 255, np.uint8)
    mascara[int(0.74 * h):, :int(0.34 * w)] = 0
    mascara[:int(0.14 * h), int(0.78 * w):] = 0
    kr, dr = orb.detectAndCompute(cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY), mascara)
    casar = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)

    def alinhamento(q):
        """Matriz que leva o quadro até a referência, ou None se for outra cena."""
        k, d = orb.detectAndCompute(cv2.cvtColor(q, cv2.COLOR_BGR2GRAY), mascara)
        m = casar.match(d, dr) if d is not None else []
        if len(m) < 40:
            return None
        a = np.float32([k[x.queryIdx].pt for x in m])
        b = np.float32([kr[x.trainIdx].pt for x in m])
        H, dentro = cv2.findHomography(a, b, cv2.RANSAC, 3)
        if H is None or dentro.sum() < 40:
            return None
        # depois de alinhado, o quadro precisa mesmo parecer com a referência
        S = np.diag([96 / w, 54 / h, 1.0])
        M = S @ H @ np.linalg.inv(S)
        mini = cv2.warpPerspective(pequeno(q).astype(np.uint8), M, (96, 54), borderMode=cv2.BORDER_REPLICATE)
        parecido = (np.abs(mini - ref_mini).max(axis=2) < 30).mean()
        return H if parecido >= 0.75 else None

    matrizes = [alinhamento(q) for q in quadros]
    ini, fim = maior_sequencia([H is not None for H in matrizes])
    if fim - ini < 10:
        sys.exit("Não achei um trecho contínuo com a mesma câmera")
    if fim - ini < len(quadros):
        print(f"Usando os quadros {ini} a {fim - 1} de {len(quadros)} (o resto é outra câmera ou transição)")
    out = cv2.VideoWriter(saida, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for q, H in zip(quadros[ini:fim], matrizes[ini:fim]):
        out.write(cv2.warpPerspective(q, H, (w, h), borderMode=cv2.BORDER_REPLICATE))
    out.release()
    with open(os.path.splitext(saida)[0] + ".json", "w") as f:
        json.dump({"inicio": ini / fps, "duracao": (fim - ini) / fps, "continuo": info["continuo"]}, f)
    print(f"{fim - ini} quadros alinhados em {saida} ({fps:.0f} fps reais)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "clip.mp4")
