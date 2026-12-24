#!/bin/sh
# Mac e Linux: ./iniciar.sh   (use ./iniciar.sh --rede para abrir no celular)
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null || { echo "Instale o Python 3.10 ou mais novo: https://www.python.org/downloads/"; exit 1; }
  python3 -c 'import ensurepip, venv' 2>/dev/null || { echo "Falta o venv do Python. No Ubuntu e no Debian: sudo apt install python3-venv"; exit 1; }
  python3 -m venv .venv || exit 1
fi
# no Linux sem placa NVIDIA, o PyTorch só de processador: 200 MB em vez de alguns GB que nunca seriam usados
if [ "$(uname)" = Linux ] && ! command -v nvidia-smi >/dev/null && ! .venv/bin/python -c 'import importlib.util as u, sys; sys.exit(not u.find_spec("torchvision"))'; then
  .venv/bin/python -m pip install -q torch torchvision --index-url https://download.pytorch.org/whl/cpu || echo "Sem a versão só de processador; sigo com a comum."
fi
.venv/bin/python -m pip install -q -r requirements.txt || exit 1
exec .venv/bin/python manage.py abrir "$@"
