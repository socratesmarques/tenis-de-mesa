@echo off
rem Windows: dois cliques neste arquivo. Precisa do Python (python.org) instalado.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist .venv\Scripts\python.exe (
  echo Instale o Python em https://www.python.org/downloads/ e marque "Add python.exe to PATH".
  pause
  exit /b 1
)
rem A placa de video, de qualquer marca, e usada pelo navegador: nao precisa instalar nada para ela.
.venv\Scripts\python -m pip install -q -r requirements.txt || (pause & exit /b 1)
.venv\Scripts\python manage.py abrir %*
pause
