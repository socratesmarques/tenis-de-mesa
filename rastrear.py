"""Do vídeo do jogo ao vídeo vertical, sem perguntar nada.

    python rastrear.py jogo.mp4

Opcionais: --nome1 --nome2 (1 = perto da câmera ou esquerda), placar (--pontos 10-9
--sets 1-1), --saca 1|2, --vencedor 1|2, --mesa "x,y x,y x,y x,y" (4 cantos).
Tudo fica em saida/<nome do vídeo>/. Códigos de saída: 3, não achei a mesa; 4, falta a bola."""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
PESOS = os.path.join(AQUI, "balltrack_best.pth")
PESOS_URL = "https://huggingface.co/linfeng302/RacketVision-Models/resolve/main/checkpoints/balltrack_best.pth"
PESOS_SHA = "00d707b9db7a49561c411e4765956e79bcd7c7e20c7a0a535073440b3e972342"
SEM_MESA, SEM_BOLA = 3, 4


def etapa(nome):
    print(f"\n=== {nome}", flush=True)


def rodar(pasta, script, *args):
    r = subprocess.run([sys.executable, os.path.join(AQUI, script), *args], cwd=pasta)
    if r.returncode:
        sys.exit(r.returncode if r.returncode == SEM_MESA else f"Parou em {script}.")


def ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return shutil.which("ffmpeg")


def ja_serve(info):
    """O que o ffmpeg diz do arquivo: já é o H.264 que as outras etapas pedem? Na menor dúvida (celular virado, quadros de duração variada,
    cor de 10 bits, imagem entrelaçada) a resposta é não, e ele é gravado de novo."""
    imagens = [l for l in info.splitlines() if re.search(r"Stream #.*: Video:", l)]
    if len(imagens) != 1 or "rotation of" in info or "displaymatrix" in info:
        return False
    l = imagens[0]
    tam, fps, base = re.search(r", (\d+)x(\d+)", l), re.search(r", ([\d.]+) fps", l), re.search(r", ([\d.]+) tbr", l)
    if not (tam and fps and base) or "Video: h264" not in l or not re.search(r"yuv420p[(,]", l) or re.search(r"top first|bottom first|top coded|bottom coded", l):
        return False
    larg, alt = map(int, tam.groups())
    quadrado = "SAR" not in l or "SAR 1:1" in l
    return quadrado and max(larg, alt) <= 1920 and larg % 2 == alt % 2 == 0 and 10 <= float(fps[1]) <= 60 and fps[1] == base[1]


FILTRO = "scale='if(gte(iw,ih),min(1920,iw),-2)':'if(gte(iw,ih),-2,min(1920,ih))',fps='min(60,source_fps)'"


def de_uma_vez(video, pasta, bola):
    """O caminho rápido para o vídeo que precisa ser gravado de novo: converte, alinha e grava numa passada. False: vai em passadas."""
    exe = ffmpeg()
    if not exe:
        return False
    serve = ja_serve(subprocess.run([exe, "-hide_banner", "-i", video], capture_output=True, encoding="utf-8", errors="replace").stderr)
    return subprocess.run([sys.executable, os.path.join(AQUI, "estabilizar.py"), "--de-uma-vez", video, "parcial.mp4", FILTRO,
                           *["--bola"] * bola, *["--se-mexer"] * serve], cwd=pasta).returncode == 0


def normalizar(video, saida):
    """Qualquer formato vira H.264 de no máximo 1920 px e 60 fps, já na posição certa. O que já é assim só troca de embalagem, em segundos.
    Devolve quantos por cento de "Preparando o vídeo" isso representou."""
    exe = ffmpeg()
    if exe and ja_serve(subprocess.run([exe, "-hide_banner", "-i", video], capture_output=True, encoding="utf-8", errors="replace").stderr) and subprocess.run(
            [exe, "-v", "error", "-y", "-i", video, "-map", "0:v:0", "-c", "copy", saida]).returncode == 0 and inteiro(video, saida):
        return 0
    if not exe:
        shutil.copy(video, saida)
        return 0
    import cv2
    c = cv2.VideoCapture(video)
    dura = c.get(cv2.CAP_PROP_FRAME_COUNT) / (c.get(cv2.CAP_PROP_FPS) or 30)
    p = subprocess.Popen([exe, "-v", "error", "-y", "-progress", "pipe:1", "-i", video, "-an", "-vf", FILTRO, "-c:v", "libx264",
                          "-preset", "ultrafast", "-crf", "15", "-pix_fmt", "yuv420p", saida], stdout=subprocess.PIPE, text=True)
    for linha in p.stdout:                             # a conversão é a primeira metade de "Preparando o vídeo"
        if linha.startswith("out_time_us=") and linha[12:].strip().isdigit() and dura > 0:
            print(f"progresso {round(500 * min(1, int(linha[12:]) / 1e6 / dura))}/1000", flush=True)
    if p.wait():
        sys.exit("Não consegui ler esse arquivo de vídeo.")
    return 50


def inteiro(video, saida):
    """A cópia abre e tem os mesmos quadros? Um arquivo cortado no meio é gravado de novo, que é o caminho que o conserta."""
    import cv2
    a, b = cv2.VideoCapture(video), cv2.VideoCapture(saida)
    n = b.get(cv2.CAP_PROP_FRAME_COUNT)
    b.set(cv2.CAP_PROP_POS_FRAMES, max(0, n * 0.9 // 1))
    return n > 0 and abs(n - a.get(cv2.CAP_PROP_FRAME_COUNT)) <= 1 and b.read()[0]


def juntar_som(pasta, original):
    """O som do jogo, ponto por ponto, e os efeitos."""
    exe = ffmpeg()
    if exe:
        from som import por_no_video
        por_no_video(pasta, original, exe)


def previa_fonte(pasta):
    """Cópia leve do clipe, que o navegador toca, para marcar os pontos à mão."""
    exe, final = ffmpeg(), os.path.join(pasta, "fonte.mp4")
    if not exe or os.path.isfile(final):
        return
    parte = os.path.join(pasta, "fonte_parte.mp4")
    if subprocess.run([exe, "-v", "error", "-y", "-i", os.path.join(pasta, "clip.mp4"), "-vf", "scale=640:-2",
                       "-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p",
                       "-movflags", "+faststart", parte]).returncode == 0:
        os.replace(parte, final)


def baixar_pesos():
    """Modelo que acha a bola (RacketVision, licença MIT), conferido pelo SHA-256."""
    if os.path.isfile(PESOS):
        return True
    etapa("Baixando o modelo da bola (46 MB, só na primeira vez)")
    parte, soma = PESOS + ".part", hashlib.sha256()
    try:
        with urllib.request.urlopen(PESOS_URL, timeout=60) as r, open(parte, "wb") as f:
            while bloco := r.read(1 << 20):
                soma.update(bloco)
                f.write(bloco)
        if soma.hexdigest() != PESOS_SHA:
            raise OSError("o arquivo baixado não confere")
        os.replace(parte, PESOS)
        return True
    except OSError as e:
        print(f"Não baixei o modelo ({e}). Usando o método simples, bem menos preciso.")
        return False
    finally:
        if os.path.exists(parte):
            os.remove(parte)


def curto(nome):
    """Como chamar a pessoa na tela: a palavra em MAIÚSCULAS, se houver (sobrenome, estilo transmissão), senão o primeiro nome."""
    partes = nome.split()
    return next((p for p in partes if len(p) > 1 and p.isupper()), partes[0])[:14]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--pasta")
    ap.add_argument("--nome1", default="")
    ap.add_argument("--nome2", default="")
    ap.add_argument("--eu", type=int, choices=[1, 2], help="qual dos dois aparece em primeiro, em dourado")
    ap.add_argument("--troca-em", type=int, help="a partir de quantos pontos os dois podem ter trocado de lado: com mais do que isso, o vídeo sai sem nomes")
    ap.add_argument("--legenda", default="", help="frase da abertura, ex.: Set 1, 23 de dezembro")
    ap.add_argument("--pontos", help="antes do rali, ex.: 10-9")
    ap.add_argument("--sets", help="ex.: 1-1")
    ap.add_argument("--saca", type=int, choices=[1, 2])
    ap.add_argument("--vencedor", type=int, choices=[1, 2])
    ap.add_argument("--vencedores", help="vários pontos: quem fez cada um, ex.: 1,2,0 (0 = não sei)")
    ap.add_argument("--fora", help="pontos que não entram no vídeo, ex.: 2,5")
    ap.add_argument("--trechos", help='pontos marcados à mão, em segundos: "3.5-9,20-31"')
    ap.add_argument("--mesa", help='4 cantos em pixels de quadro.jpg: "x,y x,y x,y x,y"')
    ap.add_argument("--pontas", action="store_true", help="com --mesa: os 2 primeiros cantos são uma ponta da mesa (a rede é paralela a eles)")
    ap.add_argument("--quadro-mesa", help="imagem da pasta em que os cantos foram marcados, se não foi quadro.jpg")
    ap.add_argument("--formato", default="vertical", choices=["vertical", "horizontal", "transmissao", "quadrado"])
    ap.add_argument("--sem-video", action="store_true", help="para depois de separar os pontos e fazer o resumo: o vídeo é montado quando houver um formato")
    ap.add_argument("--bola-fora", action="store_true",
                    help="não segue a bola aqui: prepara o vídeo para o navegador e sai com o código 4 se bola.json faltar")
    ap.add_argument("--refazer", action="store_true")
    a = ap.parse_args()
    video = os.path.abspath(a.video)
    if not os.path.isfile(video):
        sys.exit(f"Vídeo não encontrado: {a.video}")
    pasta = os.path.abspath(a.pasta or os.path.join(AQUI, "saida", os.path.splitext(os.path.basename(video))[0]))
    if a.refazer:
        shutil.rmtree(pasta, ignore_errors=True)
    os.makedirs(pasta, exist_ok=True)
    cam = lambda nome: os.path.join(pasta, nome)

    if not os.path.isfile(cam("clip.mp4")):
        etapa("Preparando o vídeo")
        pronto = de_uma_vez(video, pasta, a.bola_fora and not os.path.isfile(cam("bola.json")))
        if not pronto:
            ja = normalizar(video, cam("entrada.mp4"))
            pronto = subprocess.run([sys.executable, os.path.join(AQUI, "estabilizar.py"), "entrada.mp4", "parcial.mp4", str(ja)], cwd=pasta).returncode == 0
        if pronto:
            os.replace(cam("parcial.mp4"), cam("clip.mp4"))
            os.replace(cam("parcial.json"), cam("clip.json"))
        else:
            print("Não consegui estabilizar; usando o vídeo como veio.")
            shutil.copy(cam("entrada.mp4"), cam("clip.mp4"))
            import cv2
            c = cv2.VideoCapture(cam("clip.mp4"))
            dur = c.get(cv2.CAP_PROP_FRAME_COUNT) / (c.get(cv2.CAP_PROP_FPS) or 30)
            with open(cam("clip.json"), "w") as f:     # quadros intactos: o som pode voltar
                json.dump({"inicio": 0, "duracao": dur, "continuo": True}, f)

    import cv2
    cap = cv2.VideoCapture(cam("clip.mp4"))
    if a.mesa:
        from achar_mesa import fundo_limpo, levar_cantos, montar
        cantos = [[float(v) for v in p.split(",")] for p in a.mesa.split()]
        if len(cantos) != 4:
            sys.exit("--mesa precisa de 4 cantos.")
        if a.quadro_mesa and os.path.isfile(cam(a.quadro_mesa)):
            cantos = levar_cantos(cantos, cv2.imread(cam(a.quadro_mesa)), fundo_limpo(cam("clip.mp4")))
        with open(cam("mesa.json"), "w") as f:
            json.dump(montar(cantos, (int(cap.get(3)), int(cap.get(4))), a.pontas), f)
        if os.path.exists(cam("jogadores.json")):    # a posição da bola não depende da mesa
            os.remove(cam("jogadores.json"))
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) // 3)
    ok, quadro = cap.read()
    if ok:
        cv2.imwrite(cam("quadro.jpg"), quadro)
    # a bola não depende da mesa: vai sendo seguida enquanto a mesa e os jogadores são procurados
    bola = None
    com_modelo = os.path.isfile(cam("bola.json")) or a.bola_fora or baixar_pesos()
    if not all(os.path.isfile(cam(n)) for n in ("mesa.json", "jogadores.json", "bola.json")):
        etapa("Analisando o jogo")
    if a.bola_fora and not os.path.isfile(cam("bola.json")):
        if not os.path.isfile(cam("bola.h264")):
            bola = subprocess.Popen([sys.executable, os.path.join(AQUI, "navegador.py"), "clip.mp4"], cwd=pasta)
    elif com_modelo and not os.path.isfile(cam("bola.json")):
        bola = subprocess.Popen([sys.executable, os.path.join(AQUI, "tracknet.py"), "clip.mp4", "--pesos", PESOS], cwd=pasta)
    try:
        achar_o_resto(a, pasta, cam)
        if bola and bola.wait():
            sys.exit("Parou ao seguir a bola.")
    finally:
        if bola and bola.poll() is None:         # a mesa não foi achada: pergunta logo, sem esperar a bola
            if not a.bola_fora:                  # o preparo para o navegador é rápido: deixa terminar
                bola.kill()
            bola.wait()
    if a.bola_fora and not os.path.isfile(cam("bola.json")):
        sys.exit(SEM_BOLA)
    if not com_modelo:
        rodar(pasta, "bola.py", "clip.mp4")
    if separar_de_novo(cam):
        etapa("Separando os pontos")
        rodar(pasta, "pontos.py")
    etapa("Resumindo o jogo" if a.sem_video else "Montando o vídeo")
    quem = a.vencedores or (str(a.vencedor) if a.vencedor else "")
    extras = [f"--vencedores={quem}"] if quem else []
    if a.fora:
        extras.append(f"--fora={a.fora}")
    if a.trechos:
        extras.append(f"--trechos={a.trechos}")
    rodar(pasta, "video.py", "clip.mp4", f"--formato={a.formato}", *["--sem-video"] * a.sem_video, *extras)
    if not a.sem_video:
        juntar_som(pasta, video)
    previa_fonte(pasta)
    print(f"\nPronto: {cam('resumo.json' if a.sem_video else 'vertical.mp4')}")


def separar_de_novo(cam):
    """Os pontos ainda não foram separados, ou a mesa ou a bola mudaram depois? Sem as candidatas do modelo, fica o método antigo."""
    with open(cam("bola.json")) as f:
        if not json.load(f).get("candidatas"):
            if os.path.exists(cam("pontos.json")):
                os.remove(cam("pontos.json"))
            return False
    from pontos import desatualizados
    return not os.path.isfile(cam("pontos.json")) or desatualizados(cam("pontos.json")) or os.path.getmtime(cam("pontos.json")) < max(map(os.path.getmtime, (cam("bola.json"), cam("mesa.json"))))


def achar_o_resto(a, pasta, cam):
    """Mesa, nomes de cada lado e jogadores."""
    if not os.path.isfile(cam("mesa.json")):
        rodar(pasta, "achar_mesa.py", "clip.mp4")

    with open(cam("mesa.json")) as f:
        fundo = json.load(f).get("vista") == "fundo"
    lados = ("PERTO", "LONGE") if fundo else ("ESQUERDA", "DIREITA")
    padrao = ("Perto", "Fundo") if fundo else ("Esquerda", "Direita")
    nomes = [n.strip() or p for n, p in zip((a.nome1, a.nome2), padrao)]
    partida = {"nomes": dict(zip(lados, nomes)),
               "curtos": {l: curto(n) for l, n in zip(lados, nomes)}, "eu": lados[(a.eu or 1) - 1], "legenda": a.legenda, "troca_em": a.troca_em}
    if a.pontos:
        try:
            partida["pontos"] = dict(zip(lados, map(int, a.pontos.split("-"))))
            partida["sets"] = dict(zip(lados, map(int, (a.sets or "0-0").split("-"))))
            assert len(partida["pontos"]) == len(partida["sets"]) == 2
        except (ValueError, AssertionError):
            sys.exit("Placar no formato 10-9.")
        if a.saca:
            partida["saca"] = lados[a.saca - 1]
    with open(cam("partida.json"), "w", encoding="utf-8") as f:
        json.dump(partida, f, ensure_ascii=False)

    if not os.path.isfile(cam("jogadores.json")):
        rodar(pasta, "jogadores.py", "clip.mp4", *([] if a.bola_fora else ["--quieto"]))      # se a bola anda junto aqui no servidor, quem conta o progresso é ela


if __name__ == "__main__":
    main()
