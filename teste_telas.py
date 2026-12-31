"""Abre as telas do site num navegador de verdade, no tamanho do computador e do celular, e confere o que só existe no navegador: nenhum
erro nos programas da página, nada saindo pelo lado, a conferência pelo teclado, os mapas que abrem vídeos e o envio com a sessão vencida.

    python teste_telas.py [pasta para as fotos das telas]

Usa dados temporários (não toca nos seus). Precisa do Node 22 e do Edge ou do Chrome; se ele estiver noutro lugar, diga na variável NAVEGADOR."""
import sem_wmi  # noqa: F401  (primeiro de todos)
import os, shutil, subprocess, sys, tempfile, threading
from datetime import timedelta

AQUI, DADOS = os.path.dirname(os.path.abspath(__file__)), tempfile.mkdtemp(prefix="rali-telas-")
os.environ.update(RALI_DADOS=DADOS, DJANGO_SETTINGS_MODULE="raiox.settings")
SENHA = "bola-na-linha-31"


def semear():
    """Uma conta com duas partidas em vídeo. Em metade dos pontos ainda falta conferir, e as respostas são sempre as mesmas."""
    from django.utils import timezone
    from apoio_teste import FFMPEG
    from jogo import contagem, treino
    from jogo.models import Adversario, Conta, Partida, Perfil, Ponto, SetJogado, Video
    ana = Conta.objects.create_user("ana@teste.com", SENHA, is_staff=True)
    Perfil.objects.create(conta=ana, nome="Ana", mao="D")
    clipe, capa = os.path.join(DADOS, "clipe.mp4"), os.path.join(DADOS, "capa.jpg")
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=2", "-pix_fmt", "yuv420p", clipe, "-frames:v", "1", capa], check=True)
    for n, nome in enumerate(("Pedro", "Joana Maria de Albuquerque")):
        jogo = Partida.objects.create(dono=ana, adversario=Adversario.objects.create(dono=ana, nome=nome, mao="D"), data=timezone.localdate() - timedelta(days=9 * n))
        for k, (meus, dele) in enumerate(((11, 8), (9, 11), (11, 7), (11, 9)), 1):
            SetJogado.objects.create(partida=jogo, numero=k, meus=meus, dele=dele)
        filme = Video.objects.create(partida=jogo, nome="jogo.mp4", extensao=".mp4", tamanho=9, recebido=9, situacao="pronto", formato="vertical", meu_lado=1, cantos=[[300, 520], [340, 440], [940, 440], [980, 520]], resumo={"fps": 30})
        filme.pasta.mkdir(parents=True)
        for final in ("vertical.mp4", "fonte.mp4", "clip.mp4"):
            shutil.copy(clipe, filme.pasta / final)
        for final in ("olhar_jogo.jpg", "resumo.png", "previa.png"):
            shutil.copy(capa, filme.pasta / final)
        (filme.pasta / "pontos.json").write_text("{}")
        for k in range(19):
            saca, perdeu, trocas = (k // 2) % 2, k % 2, 1 + k % 6
            quiques = [{"t": k, "lado": saca, "u": 0.5, "v": 0.5, "visto": True}, {"t": k, "lado": 1 - saca, "u": 0.3, "v": 0.6, "visto": True}, {"t": k, "lado": perdeu, "u": 0.15 + k / 60, "v": 0.85, "visto": True}]
            p = Ponto.objects.create(video=filme, ini=8 * k, fim=8 * k + 3, saca=saca, perdeu=perdeu, como_visto="fora", certeza=0.9, quiques=quiques, golpes=[[8 * k, saca]] + [[8 * k + g, g % 2] for g in range(1, trocas)],
                                     ganhei=None if k % 2 else perdeu == 1, como="" if k % 2 else "fora")
            shutil.copy(clipe, p.clipe)
            shutil.copy(capa, p.capa)
        contagem.recontar(filme)
    semear_inteira(ana, clipe, capa)
    treino.comecar(ana, "longa-esquerda")
    treino.marcar_hoje(ana, True)


def semear_inteira(ana, clipe, capa):
    """Uma partida com todos os pontos em vídeo e conferidos: é a que enche o relatório e o "como jogar". Perco na esquerda longa e ganho na direita dele."""
    from django.utils import timezone
    from jogo import contagem
    from jogo.models import Adversario, Partida, Ponto, SetJogado, Video
    jogo = Partida.objects.create(dono=ana, adversario=Adversario.objects.create(dono=ana, nome="Rui", mao="D"), data=timezone.localdate() - timedelta(days=40))
    sets = ("ppppp" + "g" * 11, "gggg" + "p" * 11, "pg" * 9 + "gg", "g" * 11)
    for k, s in enumerate(sets, 1):
        SetJogado.objects.create(partida=jogo, numero=k, meus=s.count("g"), dele=s.count("p"))
    filme = Video.objects.create(partida=jogo, nome="inteira.mp4", extensao=".mp4", tamanho=9, recebido=9, situacao="pronto", formato="vertical", meu_lado=1, do_set=1, ate_set=len(sets), resumo={"fps": 30})
    filme.pasta.mkdir(parents=True)
    for n, (k, letra) in enumerate((k, letra) for k, s in enumerate(sets) for letra in s):
        eu, ganhei, meu_saque = k % 2, letra == "g", n // 2 % 2 == 0                      # troca-se de lado a cada set
        saca, perdeu = eu if meu_saque else 1 - eu, 1 - eu if ganhei else eu
        quiques = [{"t": n, "lado": lado, "u": u, "v": v, "visto": True} for lado, u, v in ((saca, 0.5, 0.5), (1 - saca, 0.3, 0.2), (perdeu, 0.85 if ganhei else 0.15, 0.85))]
        p = Ponto.objects.create(video=filme, ini=8 * n, fim=8 * n + 3, saca=saca, perdeu=perdeu, como_visto="fora", certeza=0.9, quiques=quiques, golpes=[[8 * n + g, g % 2] for g in range(2 + n % 6)], ganhei=ganhei, como="fora")
        shutil.copy(clipe, p.clipe)
        shutil.copy(capa, p.capa)
    contagem.recontar(filme)


def main():
    node = shutil.which("node")
    if not node:
        sys.exit("Não testei as telas: falta o Node (nodejs.org).")
    import django
    django.setup()
    import waitress
    from django.core.management import call_command
    from raiox.wsgi import application
    call_command("migrate", verbosity=0)
    semear()
    site = waitress.create_server(application, host="127.0.0.1", port=0, threads=8)
    threading.Thread(target=site.run, daemon=True).start()
    return subprocess.run([node, os.path.join(AQUI, "teste_telas.mjs"), f"http://127.0.0.1:{site.effective_port}", "ana@teste.com", SENHA, *sys.argv[1:2]]).returncode


try:
    codigo = main()
finally:
    from django.db import connections
    connections.close_all()
    shutil.rmtree(DADOS, ignore_errors=True)
sys.exit(codigo)
