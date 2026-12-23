#!/bin/sh
# Mac e Linux: ./iniciar.sh   (use ./iniciar.sh --rede para abrir no celular)
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] || python3 -m venv .venv || exit 1
.venv/bin/python -m pip install -q -r requirements.txt || exit 1
exec .venv/bin/python manage.py abrir "$@"
