"""Configuração. No seu computador não precisa mexer em nada: tudo o que é guardado fica em dados/.
No site, os valores vêm de variáveis de ambiente (RALI_...), nunca do código."""
import os
import secrets
import sys
from pathlib import Path
from urllib.parse import urlparse

AQUI = BASE_DIR = Path(__file__).resolve().parent.parent
DADOS = Path(os.environ.get("RALI_DADOS") or AQUI / "dados")
VIDEOS, FOTOS, COPIAS, VITRINE = DADOS / "videos", DADOS / "fotos", DADOS / "copias", DADOS / "vitrine"
DADOS.mkdir(parents=True, exist_ok=True)

ENDERECO = os.environ.get("RALI_ENDERECO", "").rstrip("/")      # ex.: https://aitabletennis.com.br
NO_SITE = bool(ENDERECO)


def chave():
    """Segredo que assina as sessões. Criado na primeira vez e guardado fora do repositório."""
    if os.environ.get("RALI_CHAVE"):
        return os.environ["RALI_CHAVE"]
    arquivo = DADOS / "chave.txt"
    if not arquivo.exists():
        arquivo.write_text(secrets.token_urlsafe(60), encoding="ascii")
    return arquivo.read_text(encoding="ascii").strip()


SECRET_KEY = chave()
TESTANDO = sys.argv[1:2] == ["test"]
DEBUG = os.environ.get("RALI_DEPURAR") == "1"
ALLOWED_HOSTS = [urlparse(ENDERECO).hostname] if NO_SITE else ["localhost", "127.0.0.1", "[::1]"]
if os.environ.get("RALI_REDE") and not NO_SITE:                 # "abrir --rede": o endereço no Wi-Fi
    ALLOWED_HOSTS.append(os.environ["RALI_REDE"])

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "jogo",                        # antes do allauth: as nossas telas têm preferência
    "allauth",
    "allauth.account",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "jogo.seguranca.Cabecalhos",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]
ROOT_URLCONF = "raiox.urls"
WSGI_APPLICATION = "raiox.wsgi.application"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "jogo.contexto.geral",
    ]},
}]

DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": DADOS / "rali.sqlite3",
    # o site e o trabalhador escrevem ao mesmo tempo: WAL e espera curta evitam "banco ocupado"
    "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE",
                "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;"},
}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# contas
AUTH_USER_MODEL = "jogo.Conta"
AUTHENTICATION_BACKENDS = ["allauth.account.auth_backends.AuthenticationBackend"]
AUTH_PASSWORD_VALIDATORS = [{"NAME": f"django.contrib.auth.password_validation.{n}"} for n in (
    "UserAttributeSimilarityValidator", "MinimumLengthValidator", "CommonPasswordValidator", "NumericPasswordValidator")]
if TESTANDO:                                                     # a conta lenta de propósito só atrasaria os testes
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
ACCOUNT_ADAPTER = "jogo.adaptador.Adaptador"
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*"]
ACCOUNT_SIGNUP_FORM_CLASS = "jogo.formularios.Cadastro"
ACCOUNT_SESSION_REMEMBER = True
ACCOUNT_CHANGE_EMAIL = True                                     # um e-mail só por conta
ACCOUNT_LOGOUT_REDIRECT_URL = "/"
ACCOUNT_EMAIL_SUBJECT_PREFIX = ""
LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "partidas"

# e-mail: no site, por um serviço de envio; no seu computador, cada mensagem vira um arquivo em dados/emails
if os.environ.get("RALI_EMAIL_SERVIDOR"):
    EMAIL_HOST = os.environ["RALI_EMAIL_SERVIDOR"]
    EMAIL_PORT = 587
    EMAIL_USE_TLS = True
    EMAIL_HOST_USER = os.environ.get("RALI_EMAIL_USUARIO", "")
    EMAIL_HOST_PASSWORD = os.environ.get("RALI_EMAIL_SENHA", "")
    ACCOUNT_EMAIL_VERIFICATION = "mandatory"
else:
    EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"
    EMAIL_FILE_PATH = DADOS / "emails"
    ACCOUNT_EMAIL_VERIFICATION = "none"
EMAIL_EM_ARQUIVO = not os.environ.get("RALI_EMAIL_SERVIDOR")
DEFAULT_FROM_EMAIL = os.environ.get("RALI_EMAIL_REMETENTE", "AI Table Tennis <nao-responda@localhost>")

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = DADOS / "estaticos" if NO_SITE else None
STATICFILES_DIRS = [("fontes", AQUI / "fontes")]
WHITENOISE_USE_FINDERS = True                                   # dispensa o collectstatic
WHITENOISE_MAX_AGE = 0                                          # o navegador pergunta se mudou; assim uma atualização vale na hora
MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"

# segurança
SESSION_COOKIE_AGE = 60 * 60 * 24 * 60
SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
if NO_SITE:
    CSRF_TRUSTED_ORIGINS = [ENDERECO]
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30

# vídeos
LIMITE_VIDEO = int(os.environ.get("RALI_LIMITE_GB", 12)) << 30
FOLGA_DISCO = 5 << 30                                           # nunca deixa o disco com menos que isto
DIAS_DO_ORIGINAL = 30                                            # depois disso ficam só os recortes e os números
PEDACO = 8 << 20                                                # o envio vai em pedaços e retoma de onde parou

LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "handlers": {"tela": {"class": "logging.StreamHandler"}},
    "loggers": {"django": {"handlers": ["tela"], "level": "WARNING"},
                # nos testes, 404 e 403 são o resultado esperado
                "django.request": {"level": "ERROR" if TESTANDO else "WARNING"},
                "django.security": {"level": "ERROR" if TESTANDO else "WARNING"}},
}
