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
rem Placa NVIDIA: instala o PyTorch que usa a placa (baixa uns 2,5 GB na primeira vez).
where nvidia-smi >nul 2>nul
if errorlevel 1 goto directml
.venv\Scripts\python -c "import torch,sys; sys.exit(0 if torch.cuda.is_available() else 1)" >nul 2>nul
if not errorlevel 1 goto bibliotecas
set CUDA=cu126
nvidia-smi --query-gpu=name --format=csv,noheader | findstr /c:"RTX 50" >nul && set CUDA=cu128
echo Instalando o suporte a placa de video. Pode demorar.
.venv\Scripts\python -m pip uninstall -y -q torch torchvision >nul 2>nul
.venv\Scripts\python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/%CUDA% || echo Nao deu para usar a placa; seguindo com o processador.
goto bibliotecas
:directml
rem Placa AMD ou Intel: usa o DirectML do Windows. Se nao der, segue com o processador.
.venv\Scripts\python -c "import onnxruntime, onnx" >nul 2>nul
if errorlevel 1 .venv\Scripts\python -m pip install -q onnxruntime-directml onnx || echo Nao deu para usar a placa; seguindo com o processador.
:bibliotecas
.venv\Scripts\python -m pip install -q -r requirements.txt || (pause & exit /b 1)
.venv\Scripts\python app.py %*
pause
