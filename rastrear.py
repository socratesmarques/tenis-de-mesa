"""Um comando só: do vídeo do jogo ao vídeo vertical.

    python rastrear.py jogo.mp4 --fundo              (câmera atrás de um jogador)
    python rastrear.py jogo.mp4                      (câmera de lado)
    python rastrear.py jogo.mp4 --fundo --tv         (transmissão ou gravação de tela)

Tudo fica em saida/<nome do vídeo>/. Etapas já feitas são reaproveitadas."""
import argparse, json, os, shutil, subprocess, sys

AQUI = os.path.dirname(os.path.abspath(__file__))


def rodar(pasta, script, *args):
    print(f"\n=== {script}")
    if subprocess.run([sys.executable, os.path.join(AQUI, script), *args], cwd=pasta).returncode:
        sys.exit(f"Parou em {script}. Corrija o erro acima e rode o mesmo comando de novo.")


def perguntar(lados):
    """Cria o partida.json com respostas digitadas."""
    def numero(t):
        while True:
            r = input(f"{t} [0]: ").strip() or "0"
            if r.isdigit():
                return int(r)
    nomes = {l: input(f"Nome do jogador {l}: ").strip() or l for l in lados}
    sets = {l: numero(f"Sets de {nomes[l]}") for l in lados}
    pontos = {l: numero(f"Pontos de {nomes[l]} antes deste rali") for l in lados}
    saca = input(f"Quem saca ({'/'.join(lados)}): ").strip().upper()
    return {"nomes": nomes, "sets": sets, "pontos": pontos, "saca": saca if saca in lados else lados[0]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--fundo", action="store_true", help="câmera atrás de um jogador")
    ap.add_argument("--tv", action="store_true", help="câmera se mexe ou há quadros repetidos")
    ap.add_argument("--vencedor", choices=["perto", "longe", "esquerda", "direita"])
    ap.add_argument("--cor", choices=["branca", "laranja"], default="branca", help="só sem o modelo de IA")
    ap.add_argument("--pesos", default=os.path.join(AQUI, "balltrack_best.pth"))
    ap.add_argument("--refazer", action="store_true", help="apaga o que já foi feito para este vídeo")
    a = ap.parse_args()
    video = os.path.abspath(a.video)
    if not os.path.isfile(video):
        sys.exit(f"Vídeo não encontrado: {a.video}")
    pasta = os.path.join(AQUI, "saida", os.path.splitext(os.path.basename(video))[0])
    if a.refazer:
        shutil.rmtree(pasta, ignore_errors=True)
    os.makedirs(pasta, exist_ok=True)
    existe = lambda nome: os.path.isfile(os.path.join(pasta, nome))

    lados = ("PERTO", "LONGE") if a.fundo else ("ESQUERDA", "DIREITA")
    if a.vencedor and a.vencedor.upper() not in lados:
        ap.error(f"com esta câmera, --vencedor é {lados[0].lower()} ou {lados[1].lower()}")

    rodar(pasta, "verificar.py", video)
    clip = video
    if a.tv:
        clip = os.path.join(pasta, "clip.mp4")
        if not existe("clip.mp4"):
            rodar(pasta, "estabilizar.py", video, clip)
    if not existe("mesa.json"):
        rodar(pasta, "mesa.py", clip, *(["--fundo"] if a.fundo else []))
    if not existe("partida.json"):
        with open(os.path.join(pasta, "partida.json"), "w", encoding="utf-8") as f:
            json.dump(perguntar(lados), f)
    if not existe("jogadores.json"):
        rodar(pasta, "jogadores.py", clip)
    if not existe("bola.json"):
        if os.path.isfile(a.pesos):
            rodar(pasta, "tracknet.py", clip, "--pesos", os.path.abspath(a.pesos))
        else:
            print("\nModelo de IA não encontrado: usando o método simples (bem menos preciso).")
            rodar(pasta, "bola.py", clip, "--cor", a.cor, *(["--parado"] if a.tv else []))
    rodar(pasta, "video.py", clip, *(["--vencedor", a.vencedor] if a.vencedor else []))
    print(f"\nPronto: {os.path.join(pasta, 'vertical.mp4')}")


if __name__ == "__main__":
    main()
