@echo off
rem Dois cliques: cria um link temporario para outras pessoas abrirem o site pela internet. Deixe o iniciar.bat aberto tambem.
cd /d "%~dp0"
.venv\Scripts\python manage.py link
pause
