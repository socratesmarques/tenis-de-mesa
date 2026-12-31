"""A fila: uma olhada rápida em cada vídeo que chega e, depois que a pessoa confere a mesa, a análise longa.
Roda num processo só, separado do site (python manage.py trabalhador)."""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
from collections import Counter

from django.conf import settings
from django.db import OperationalError, close_old_connections, connection
from django.utils import timezone
from django.utils.formats import date_format

import navegador
from app import parar as encerrar

from . import contagem, copia, recortes
from .arquivos import varrer
from .models import Video

# o que só serve durante a análise e pesa no disco
SOBRAS = ("entrada.mp4", "parcial.mp4", "parcial.json", "bola.h264", "fundo.raw", "bola_info.json", "bola_parcial.json", "mesa_fundo.jpg", "agora.jpg", "pedacos.txt")
SOBRAS_COM_NUMERO = ("agora_*.jpg", "pedaco_*.mp4", "bola_parte_*.json")
SITUACAO = {0: "pronto", 3: "mesa", 4: "bola"}
PAROU = "A análise parou no meio. Continue de onde parou ou confira se o vídeo abre no seu aparelho."
FECHANDO = threading.Event()                           # o programa está sendo fechado: para a análise em curso, que depois continua de onde parou


def tirar(arquivo):
    """Apaga. No Windows, se a página estiver lendo o arquivo bem agora, espera um pouco; o que ainda assim ficar, a faxina leva."""
    for _ in range(20):
        try:
            return arquivo.unlink(missing_ok=True)
        except PermissionError:
            time.sleep(0.1)


def navegador_pronto():
    """O modelo e a biblioteca que o navegador usa para seguir a bola já estão aqui?"""
    return all(map(os.path.isfile, [navegador.MODELO, navegador.PROVA,
                                    *(os.path.join(navegador.ORT, a + ".gz") for a in navegador.ORT_ARQUIVOS)]))


def por_na_fila(video, **campos):
    """Muda só o que foi pedido, para não atropelar o que o outro processo gravou."""
    campos = {"situacao": "fila", "na_fila_desde": timezone.now(), "parar": False, "aviso": "", "aviso_fechado": False, "etapa": "",
              "feito": 0, "total": 0, **campos}
    Video.objects.filter(pk=video.pk).update(**campos)


def pontos_corrigidos(video):
    """(os pontos como a pessoa os corrigiu, os argumentos do começo do placar). Só quando todos foram conferidos vão junto quem ganhou, o
    placar e quem estava de cada lado, e aí há argumentos: com palpite no meio, sairia errado. (None, []) se ainda não há o que mandar."""
    pontos, fps = list(video.pontos.filter(vale=True)), (video.resumo or {}).get("fps")
    if not pontos or not fps or not video.meu_lado or video.mesa_nova or not video.tem("pontos.json"):
        return None, []
    f, comeco = lambda s: round(s * fps), video.meu_lado - 1                    # comeco: a ponta em que a pessoa estava quando o vídeo começou
    certo, informados = all(p.conferido and p.meu_lado is not None for p in pontos), list(video.partida.sets.all())
    par = lambda meu, dele: [meu, dele] if comeco == 0 else [dele, meu]
    numero, placar = video.do_set, [video.comeca_meus, video.comeca_dele]
    sets = [sum(s.meus > s.dele for s in informados if s.numero < numero), sum(s.dele > s.meus for s in informados if s.numero < numero)]
    abertura, saida, vistas = (list(placar), list(sets)), [], contagem.trocas_vistas(pontos)
    for p in pontos:
        r = {"ini": f(p.ini), "fim": f(p.fim), "batidas": [[f(t), l] for t, l in p.golpes], "quiques": [f(q["t"]) for q in p.quiques], "vencedor": 0}
        if vistas and p.meu_lado is not None:              # quem está em cada ponta a imagem mostrou: o nome acompanha a pessoa mesmo sem conferir
            r["trocado"] = p.meu_lado != comeco
        if certo:
            if p.do_set != numero:                         # virou o set: conta para quem o ganhou e o placar volta a zero
                acabou = next(([s.meus, s.dele] for s in informados if s.numero == numero), placar)
                sets = [sets[0] + (acabou[0] > acabou[1]), sets[1] + (acabou[1] > acabou[0])]
                numero, placar = p.do_set, [0, 0]
            r.update(vencedor=(comeco if p.ganhei else 1 - comeco) + 1, set=numero, trocado=p.meu_lado != comeco, placar=par(*placar), sets=par(*sets))
            r["saca"] = p.sacou
            if p.saque_dito:
                r["saque_dito"] = True                     # vale mais do que a conta de quem é a vez
            placar = [placar[0] + p.ganhei, placar[1] + (not p.ganhei)]
        saida.append(r)
    if not certo:
        return saida, []
    args = [f"--{nome}={'-'.join(map(str, par(*n)))}" for nome, n in zip(("pontos", "sets"), abertura)]
    return saida, args + ([f"--saca={(pontos[0].sacou ^ saida[0]['trocado']) + 1}"] if pontos[0].sacou is not None else [])


def escrito_no_video(video):
    """O que vai escrito no vídeo além do placar: os sets, a data e os nomes."""
    partida = video.partida
    sets = f"Sets {video.do_set} a {video.ate_set}" if video.ate_set > video.do_set else f"Set {video.do_set}"
    args = [f"--legenda={sets}, {date_format(partida.data, r'j \d\e F \d\e Y').lower()}"]
    if video.meu_lado:
        nomes = [partida.dono.perfil.nome, partida.adversario.nome_atual]
        if video.meu_lado == 2:
            nomes.reverse()
        args += [f"--nome{i}={n}" for i, n in enumerate(nomes, 1)] + [f"--eu={video.meu_lado}"]
    return args


def pontos_da_pessoa(video):
    """Deixa para o video.py os pontos corrigidos e devolve os argumentos do placar. Guarda também o que foi escrito, para depois saber se mudou."""
    saida, args = pontos_corrigidos(video)
    if saida is not None:
        (video.pasta / "pontos_meus.json").write_text(json.dumps({"pontos": saida, "escrito": escrito_no_video(video) + args}))
    return args


def ficou_velho(video):
    """O vídeo pronto foi montado com um placar, pontos ou nomes que já mudaram?"""
    try:
        montado = json.loads((video.pasta / "pontos_meus.json").read_text())
    except (OSError, ValueError):                          # montado antes de a pessoa conferir qualquer coisa
        return False
    saida, args = pontos_corrigidos(video)
    return saida is not None and (montado["pontos"] != json.loads(json.dumps(saida)) or montado.get("escrito", escrito_no_video(video) + args) != escrito_no_video(video) + args)


def comando(video):
    """Os argumentos do rastrear.py para este vídeo."""
    partida, varios = video.partida, video.ate_set > video.do_set
    cmd = [sys.executable, str(settings.AQUI / "rastrear.py"), str(video.original), f"--pasta={video.pasta}",
           f"--formato={video.formato}" if video.formato else "--sem-video", *escrito_no_video(video)]
    if video.cantos and (video.mesa_nova or not video.tem("mesa.json")):
        cmd += ["--mesa=" + " ".join(f"{x:.1f},{y:.1f}" for x, y in video.cantos), "--pontas", "--quadro-mesa=olhar_mesa.jpg"]
    placar = pontos_da_pessoa(video)
    if video.meu_lado:
        cmd += placar
        # os dois trocam de lado entre os sets e aos 5 pontos do último: até tudo ser conferido, o nome poderia ficar no jogador errado
        # (com folga, porque um saque na rede não é achado como ponto)
        ja, ultimo = max(video.comeca_meus, video.comeca_dele), video.do_set == partida.melhor_de
        if not placar and (varios or ultimo and ja < 5):
            cmd.append(f"--troca-em={max(1, (3 if ultimo else 8) - ja)}")
    if navegador_pronto() and not video.bola_aqui:
        cmd.append("--bola-fora")
    return cmd


def rodar(video, cmd):
    """Executa e vai gravando o andamento. Devolve (código, últimas linhas, segundos por etapa)."""
    ambiente = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    baixa = {"creationflags": subprocess.BELOW_NORMAL_PRIORITY_CLASS} if os.name == "nt" else {"start_new_session": True}
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ambiente, cwd=video.pasta,
                         encoding="utf-8", errors="replace", **baixa)
    acabou = threading.Event()

    def vigiar():
        """A pessoa cancelou, apagou o vídeo ou a conta, ou o programa está fechando: para na hora."""
        try:
            while not acabou.wait(1.5):
                try:
                    seguir = not FECHANDO.is_set() and Video.objects.filter(pk=video.pk).values_list("parar", flat=True).first() is False
                except OperationalError:                   # o banco estava ocupado: pergunta de novo, senão o botão de cancelar deixaria de valer
                    continue
                if not seguir:
                    encerrar(p)
                    break
        finally:
            connection.close()

    threading.Thread(target=vigiar, daemon=True).start()
    linhas, etapas, gravado = [], [], 0.0
    try:
        for linha in p.stdout:
            linha, mudou = linha.rstrip(), {}
            if linha.startswith("=== "):
                etapas.append((linha[4:], time.time()))
                mudou = {"etapa": linha[4:][:80], "feito": 0, "total": 0}
            elif linha.startswith("progresso ") and time.time() - gravado > 1:
                feito, _, total = linha[10:].partition("/")
                if feito.isdigit() and total.isdigit():
                    mudou = {"feito": int(feito), "total": int(total)}
            elif linha and not linha.startswith("progresso "):
                linhas = (linhas + [linha])[-30:]
            if mudou:
                Video.objects.filter(pk=video.pk).update(**mudou)
                gravado = time.time()
        codigo = p.wait()
    finally:
        acabou.set()
        if p.poll() is None:                           # deu problema aqui: sem isto, a próxima tentativa dividiria a pasta com este
            encerrar(p)
            p.wait()
        p.stdout.close()
    fins = [t for _, t in etapas[1:]] + [time.time()]
    return codigo, linhas, {nome: round(fim - ini, 1) for (nome, ini), fim in zip(etapas, fins)}


def olhar(video):
    codigo, linhas, _ = rodar(video, [sys.executable, str(settings.AQUI / "olhar.py"), str(video.original)])
    if FECHANDO.is_set():                              # continua na fila para quando o programa abrir de novo
        return
    ok = codigo == 0 and video.tem("olhar.json")
    if not ok and Video.objects.filter(pk=video.pk, parar=True).exists():
        return Video.objects.filter(pk=video.pk).update(situacao="cancelado", parar=False)
    Video.objects.filter(pk=video.pk).update(
        situacao="mesa" if ok else "erro", etapa="", feito=0, total=0,
        aviso="" if ok else "Não consegui ler esse arquivo de vídeo. Ele abre no seu aparelho? Tente enviar em MP4.")
    if not ok:
        print("\n".join(linhas), flush=True)


def separar_com_a_conta_nova(video):
    """Se a conta que separa os pontos melhorou desde a última análise, separa de novo antes de montar. Assim o que a pessoa já conferiu
    passa para os pontos novos e vai junto para o vídeo."""
    from pontos import desatualizados                      # só aqui: carrega o OpenCV, que o site não usa
    if video.mesa_nova or not all(map(video.tem, ("clip.mp4", "pontos.json", "bola.json", "mesa.json"))) or not desatualizados(video.pasta / "pontos.json"):
        return
    if json.loads((video.pasta / "bola.json").read_text()).get("candidatas"):
        Video.objects.filter(pk=video.pk).update(etapa="Separando os pontos")
        if rodar(video, [sys.executable, str(settings.AQUI / "pontos.py")])[0] == 0:
            contagem.guardar(video)


def analisar(video):
    if shutil.disk_usage(settings.VIDEOS).free < settings.FOLGA_DISCO:         # o disco cheio derrubaria o computador inteiro
        Video.objects.filter(pk=video.pk).update(situacao="erro", aviso=(
            f"Faltam {settings.FOLGA_DISCO >> 30} GB livres no computador para analisar com segurança. Libere espaço e continue."))
        return
    Video.objects.filter(pk=video.pk).update(situacao="rodando", etapa="Começando", feito=0, total=0)
    separar_com_a_conta_nova(video)
    contagem.recontar(video)                               # o placar pode ter mudado enquanto o vídeo esperava na fila
    codigo, linhas, tempos = rodar(video, comando(video))
    if FECHANDO.is_set():                              # fica como "rodando": ao abrir de novo, volta para a fila
        return
    video = Video.objects.filter(pk=video.pk).first()
    if video is None:                              # apagado no meio
        return
    medidas = dict(video.medidas)
    for nome, s in tempos.items():
        medidas[nome] = round(medidas.get(nome, 0) + s, 1)
    medidas["disco_mb"] = max(medidas.get("disco_mb", 0), round(sum(a.stat().st_size for a in video.pasta.iterdir()) / 2**20))
    campos = {"medidas": medidas, "etapa": "", "feito": 0, "total": 0, "situacao": SITUACAO.get(codigo, "erro")}
    if video.parar:
        campos.update(situacao="cancelado", parar=False)
    elif codigo in (0, 4):
        campos["mesa_nova"] = False
    if campos["situacao"] == "pronto":
        campos.update(resumo=json.loads((video.pasta / "resumo.json").read_text(encoding="utf-8")), pronto_em=timezone.now())
        inicio, video.resumo = time.time(), campos["resumo"]
        contagem.guardar(video)
        recortes.recortar_todos(video, lambda feito, total: not FECHANDO.is_set() and Video.objects.filter(pk=video.pk, parar=False).update(
            etapa="Recortando os pontos", feito=feito, total=total))
        if FECHANDO.is_set():
            return
        medidas["Recortando os pontos"] = round(medidas.get("Recortando os pontos", 0) + time.time() - inicio, 1)
        video = Video.objects.filter(pk=video.pk).first()
        if video is None:
            return
        if video.parar:
            campos.update(situacao="cancelado", parar=False)
        for sobra in [*(video.pasta / nome for nome in SOBRAS), *(a for nome in SOBRAS_COM_NUMERO for a in video.pasta.glob(nome))]:
            tirar(sobra)
    if campos["situacao"] == "erro":
        campos["aviso"] = PAROU
        print("\n".join(linhas), flush=True)
    Video.objects.filter(pk=video.pk).update(**campos)
    if campos["situacao"] == "bola":               # a bola pode ter chegado bem na hora de sair: confere depois de gravar
        video.refresh_from_db()
        if video.situacao == "bola" and (video.bola_aqui or video.tem("bola.json")):
            por_na_fila(video)


def proximo(situacao):
    return (Video.objects.filter(situacao=situacao).select_related("partida__dono__perfil", "partida__adversario")
            .order_by("na_fila_desde").first())


def tropecar(video, situacao, tropecos):
    """O programa falhou neste vídeo. Pode ter sido passageiro, então ele ganha outra chance, no fim da fila; na segunda vez para e avisa a
    pessoa. Sem isto, ele seria sempre o primeiro e ninguém atrás dele andaria."""
    tropecos[video.pk] += 1
    campos = {"situacao": situacao, "na_fila_desde": timezone.now()}
    if tropecos[video.pk] > 1:
        del tropecos[video.pk]
        campos = {"situacao": "erro", "aviso": PAROU}
    Video.objects.filter(pk=video.pk, situacao__in=(situacao, "rodando")).update(etapa="", feito=0, total=0, **campos)


def repetir(fim, situacao, fazer, a_parte=None):
    tropecos = Counter()
    while not fim.is_set():
        video = None
        try:
            close_old_connections()
            video = proximo(situacao)
            if video:
                fazer(video)
                tropecos.pop(video.pk, None)
                continue
            if a_parte:
                a_parte()
        except Exception as e:                     # um vídeo com problema não derruba a fila
            print(f"Erro na fila ({type(e).__name__}: {e})", flush=True)
            fim.wait(5)
            if video:
                try:
                    tropecar(video, situacao, tropecos)
                except Exception as outro:         # nem o banco responde: tenta tudo de novo daqui a pouco
                    print(f"Erro na fila ({type(outro).__name__}: {outro})", flush=True)
        fim.wait(1)


def cuidar():
    """De hora em hora: some com sobras de vídeos apagados e com originais vencidos, e faz a cópia de segurança do dia."""
    if time.time() - cuidar.ultima > 3600:
        cuidar.ultima = time.time()
        varrer()
        recortes.apagar_originais()
        copia.do_dia()


cuidar.ultima = 0.0


def ficar_sozinho():
    """Reserva o lugar de trabalhador; None se já houver outro. O Windows e o Linux soltam a reserva se o processo morrer."""
    trava = sqlite3.connect(settings.DADOS / "trabalhador.trava", timeout=2, isolation_level=None)
    try:
        trava.execute("BEGIN EXCLUSIVE")
        return trava
    except sqlite3.OperationalError:
        trava.close()
        return None


def trabalhar(fim):
    """Duas filas: a olhada rápida não espera a partida inteira de outra pessoa acabar."""
    Video.objects.filter(situacao="rodando").update(situacao="fila")        # foi interrompido: continua de onde parou
    rapida = threading.Thread(target=repetir, args=(fim, "olhar", olhar, cuidar), daemon=True)
    rapida.start()
    navegador.preparar()                           # só demora na primeira vez, enquanto baixa o modelo
    repetir(fim, "fila", analisar)
    rapida.join(5)
