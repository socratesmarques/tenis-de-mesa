from django.apps import AppConfig


class JogoConfig(AppConfig):
    name = "jogo"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from . import arquivos  # noqa: F401  (liga a limpeza de arquivos quando algo é apagado)
