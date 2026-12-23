"""Cópia de segurança do banco. Os vídeos não entram: são grandes demais para copiar todo dia."""
import re
import sqlite3
from contextlib import closing

from django.conf import settings
from django.utils import timezone

GUARDAR = 14


def fazer(destino):
    """Copia com o sistema aberto e confere se a cópia está inteira antes de dar o nome final."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    parte = destino.with_suffix(".parte")
    parte.unlink(missing_ok=True)
    with closing(sqlite3.connect(settings.DATABASES["default"]["NAME"])) as banco, closing(sqlite3.connect(parte)) as nova:
        banco.backup(nova)
        if nova.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise OSError("a cópia de segurança saiu com defeito")
    parte.replace(destino)
    return destino


def do_dia():
    hoje = settings.COPIAS / f"rali-{timezone.localdate():%Y-%m-%d}.sqlite3"
    if hoje.exists():
        return None
    fazer(hoje)
    velhas = sorted(a for a in settings.COPIAS.iterdir() if re.fullmatch(r"rali-\d{4}-\d\d-\d\d\.sqlite3", a.name))
    for arquivo in velhas[:-GUARDAR]:
        arquivo.unlink()
    return hoje
