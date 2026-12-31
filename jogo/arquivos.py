"""Fotos e vídeos em disco: gravar, servir em pedaços e apagar junto com o registro."""
import io
import os
import re
import shutil
import uuid

from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.http import FileResponse, Http404, HttpResponse
from PIL import Image, ImageOps, UnidentifiedImageError

from .models import Perfil, Video

A_APAGAR = "a_apagar"
NOME_DE_PASTA = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")


@receiver(post_delete, sender=Video)
def apagar_pasta(instance, **_):
    pasta, codigo = instance.pasta, str(instance.pk)          # depois de apagado, o registro perde o número

    def sumir():
        recado = settings.VIDEOS / A_APAGAR / codigo           # fica até a pasta sumir de vez: é o que autoriza a faxina a tentar de novo
        if pasta.exists():
            recado.parent.mkdir(exist_ok=True)
            recado.touch()
        terminar_de_apagar(recado)
        if de_quem_e_a_vitrine() == codigo:                   # o trecho dele que passa na página inicial vai junto
            shutil.rmtree(settings.VITRINE, ignore_errors=True)
    transaction.on_commit(sumir)


def terminar_de_apagar(recado):
    shutil.rmtree(settings.VIDEOS / recado.name, ignore_errors=True)
    if not (settings.VIDEOS / recado.name).exists():
        recado.unlink(missing_ok=True)


def de_quem_e_a_vitrine():
    origem = settings.VITRINE / "origem.txt"
    return origem.read_text() if origem.is_file() else ""


@receiver(post_delete, sender=Perfil)
def apagar_foto(instance, **_):
    if instance.foto:
        foto = settings.FOTOS / instance.foto
        transaction.on_commit(lambda: foto.unlink(missing_ok=True))


def varrer():
    """Pastas de vídeos que a pessoa apagou e ainda estavam em uso na hora (o Windows não deixa remover). Pasta que só não está no banco fica
    onde está: se o banco voltou de uma cópia antiga, ela pode ser o único vídeo de um jogo."""
    fila = settings.VIDEOS / A_APAGAR
    for recado in fila.iterdir() if fila.is_dir() else ():
        if NOME_DE_PASTA.fullmatch(recado.name) and not Video.objects.filter(pk=recado.name).exists():
            terminar_de_apagar(recado)
    codigo = de_quem_e_a_vitrine()
    if settings.VITRINE.is_dir() and not (codigo and Video.objects.filter(pk=codigo).exists()):
        shutil.rmtree(settings.VITRINE, ignore_errors=True)


def guardar_foto(perfil, enviada):
    """Refaz a imagem em 512 px: some o que vem escondido na foto, como o lugar em que foi tirada."""
    try:
        img = ImageOps.exif_transpose(Image.open(enviada)).convert("RGB")
        img = ImageOps.fit(img, (512, 512))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValueError("Não consegui abrir essa imagem. Use JPG ou PNG.") from None
    settings.FOTOS.mkdir(parents=True, exist_ok=True)
    pronta = io.BytesIO()
    img.save(pronta, "JPEG", quality=86)
    velha, perfil.foto = perfil.foto, f"{uuid.uuid4().hex}.jpg"
    (settings.FOTOS / perfil.foto).write_bytes(pronta.getvalue())
    if velha:
        (settings.FOTOS / velha).unlink(missing_ok=True)


class Pedaco:
    """Um trecho do arquivo, lido aos poucos."""
    def __init__(self, arquivo, de, tamanho):
        self.arquivo, self.falta = arquivo, tamanho
        arquivo.seek(de)

    def __iter__(self):
        while self.falta > 0 and (bloco := self.arquivo.read(min(self.falta, 1 << 18))):
            self.falta -= len(bloco)
            yield bloco

    def close(self):
        self.arquivo.close()


def enviar(request, caminho, tipo, baixar=None):
    """Com suporte a pedaços (Range), que o iPhone exige para tocar vídeo. Nunca fica em cache compartilhado."""
    if not caminho.is_file():
        raise Http404
    try:
        aberto = open(caminho, "rb")
    except FileNotFoundError:                              # sumiu agora mesmo, como a imagem do momento quando a análise acaba
        raise Http404 from None
    total = os.fstat(aberto.fileno()).st_size              # deste que foi aberto: o do disco pode ser trocado por outro no meio
    faixa = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("Range", ""))
    if faixa and (faixa[1] or faixa[2]):
        de, ate = (int(faixa[1]), min(int(faixa[2] or total - 1), total - 1)) if faixa[1] else (max(total - int(faixa[2]), 0), total - 1)
        if de > ate:
            aberto.close()
            return HttpResponse(status=416, headers={"Content-Range": f"bytes */{total}"})
        r = FileResponse(Pedaco(aberto, de, ate - de + 1), content_type=tipo, status=206)
        r["Content-Range"] = f"bytes {de}-{ate}/{total}"
        r["Content-Length"] = ate - de + 1
    else:
        r = FileResponse(aberto, content_type=tipo)
        r["Content-Length"] = total
    r["Accept-Ranges"] = "bytes"
    r["Cache-Control"] = "private, no-store"
    if baixar:
        r["Content-Disposition"] = f'attachment; filename="{baixar}"'
    return r
