"""Um vídeo curto para cada ponto. Eles ficam; o vídeo original sai do computador depois do prazo."""
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from rastrear import ffmpeg

from .models import Video

ANTES, DEPOIS = 1.2, 0.8                               # respiro em volta do ponto, em segundos


def duracao(video):
    """Quantos segundos tem o vídeo em que os pontos são marcados. None se não der para saber."""
    try:
        dura = float(json.loads((video.pasta / "clip.json").read_text())["duracao"])
        if dura > 0:
            return dura
    except (OSError, ValueError, KeyError, TypeError):
        pass
    if not (exe := ffmpeg()):
        return None
    dito = subprocess.run([exe, "-hide_banner", "-nostdin", "-i", str(video.pasta / "clip.mp4")], capture_output=True, text=True, errors="replace").stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", dito)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else None


def comeco(ponto):
    """Em que segundo do vídeo estabilizado o recorte começa."""
    return max(0.0, ponto.ini - ANTES)


def recortar(ponto):
    """Corta o ponto, com o som do original e só o pedaço da imagem em que há jogo. Devolve se deu certo."""
    video, exe = ponto.video, ffmpeg()
    pasta, parte = video.pasta, ponto.clipe.with_suffix(".parte.mp4")
    if not exe or not video.tem("clip.mp4"):
        return False
    de, resumo = comeco(ponto), video.resumo or {}
    dura = ponto.fim + DEPOIS - de
    filtro = "scale='min(1280,iw)':-2"
    if resumo.get("recorte"):
        x, y, larg, alto = resumo["recorte"]
        filtro = f"crop={larg // 2 * 2}:{alto // 2 * 2}:{x}:{y}," + filtro
    som = []
    if video.original.is_file():
        try:
            clip = json.loads((pasta / "clip.json").read_text())
            tempos = clip.get("tempos")
            de_som = tempos[min(len(tempos) - 1, round(de * resumo.get("fps", 30)))] if tempos else clip["inicio"] + de
            som = ["-ss", f"{de_som:.3f}", "-t", f"{dura:.3f}", "-i", str(video.original), "-map", "0:v", "-map", "1:a?", "-c:a", "aac", "-b:a", "96k"]
        except (OSError, ValueError, KeyError):
            pass
    # o clipe e a capa, tirada do meio dele, saem juntos: abrir o ffmpeg demora quase tanto quanto cortar um ponto
    ok = subprocess.run([exe, "-v", "error", "-y", "-nostdin", "-ss", f"{de:.3f}", "-t", f"{dura:.3f}", "-i", str(pasta / "clip.mp4"), *(som or ["-map", "0:v"]),
                         "-vf", filtro, "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(parte),
                         "-map", "0:v", "-ss", f"{dura / 2:.3f}", "-frames:v", "1", "-vf", f"{filtro},scale=480:-2", "-q:v", "5", "-update", "1", str(ponto.capa)]).returncode == 0
    if not ok:
        parte.unlink(missing_ok=True)
        return False
    parte.replace(ponto.clipe)
    return True


def com_recorte(video):
    """Os pontos que a pessoa pode querer ver: os que valem e os que a análise deixou fora da conta e ela ainda não decidiu."""
    return video.pontos.filter(Q(vale=True) | Q(vale_dito=False))


def recortar_todos(video, andar=lambda feito, total: True):
    """Corta os que faltam. `andar` recebe o andamento e devolve False para parar."""
    faltam = []
    for p in com_recorte(video):
        p.video = video                                # o resumo desta análise pode ainda não estar no banco
        if not p.clipe.is_file():
            faltam.append(p)
    with ThreadPoolExecutor(3) as varios:
        for i in range(0, len(faltam), 3):
            if not andar(i, len(faltam)):
                return
            list(varios.map(recortar, faltam[i:i + 3]))


def apagar_originais():
    """Passado o prazo, some com o vídeo inteiro. Só quando cada ponto já tem o seu recorte: sem eles não há o que rever."""
    limite = timezone.now() - timedelta(days=settings.DIAS_DO_ORIGINAL)
    for video in Video.objects.filter(situacao="pronto", original_apagado=None, criado__lt=limite):
        pontos = list(video.pontos.filter(vale=True))
        if not pontos or not all(p.clipe.is_file() for p in com_recorte(video)):
            continue
        if Video.objects.filter(pk=video.pk, situacao="pronto").update(original_apagado=timezone.now()):
            for caminho in (video.original, video.pasta / "clip.mp4", video.pasta / "fonte.mp4", *video.pasta.glob("momento_*.jpg"), *video.pasta.glob("jogo_*.jpg")):
                caminho.unlink(missing_ok=True)
