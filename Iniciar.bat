@echo off
setlocal EnableExtensions
chcp 65001 > nul
title Papiro Reverso
cd /d "%~dp0"

echo ==============================================================
echo    PAPIRO REVERSO - plataforma de estudos para concursos
echo ==============================================================
echo.

rem ---------- 1) Python: o recomendado e o 3.13 (o Whisper ainda nao funciona no 3.14 ou mais novo) ----------
set "PY="
for %%V in (3.13 3.12 3.11 3.10) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PY=py -%%V"
  )
)
if not defined PY python -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>nul
if not defined PY if not errorlevel 1 set "PY=python"
if not defined PY goto :sem_python

rem ---------- 2) Ambiente virtual (.venv): cria na primeira vez; recria se foi feito com um Python incompativel ----------
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,13) else 1)" >nul 2>nul
  if errorlevel 1 (
    echo O ambiente antigo usa um Python incompativel ou quebrado. Recriando com o Python recomendado...
    rmdir /s /q ".venv"
  )
)
set "NOVO_VENV="
if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Preparando o ambiente do programa. So na primeira vez, leva 1 a 3 minutos...
  %PY% -m venv .venv
  if errorlevel 1 goto :erro_venv
  set "NOVO_VENV=1"
)
set "VPY=%~dp0.venv\Scripts\python.exe"
if defined NOVO_VENV "%VPY%" bootstrap.py --pip

rem ---------- 3) Componentes (instala so o que faltar) ----------
echo [2/3] Conferindo os componentes...
"%VPY%" bootstrap.py
if errorlevel 1 goto :erro_deps

rem ---------- 4) Programa ----------
echo [3/3] Iniciando o programa...
"%VPY%" iniciar_plataforma.py
if errorlevel 1 goto :erro_exec
goto :fim

:sem_python
echo.
echo  Nao encontrei o Python 3.13 neste computador (o programa funciona do 3.10 ao 3.13).
echo.
echo  IMPORTANTE: nao use o Python 3.14 ou mais novo. O Whisper, que transcreve as aulas,
echo  ainda nao tem versao para eles. Pode manter os dois instalados: este programa escolhe o 3.13.
echo.
echo  Como resolver, leva 2 minutos:
echo    1. Abra  https://www.python.org/downloads/windows/  e procure "Python 3.13" (Windows installer 64-bit).
echo    2. Na primeira tela do instalador, MARQUE a caixa "Add python.exe to PATH".
echo    3. Clique em "Install Now". Quando terminar, de dois cliques em Iniciar.bat de novo.
echo.
choice /c SN /n /m "Abrir a pagina de download agora? [S/N] "
if errorlevel 2 goto :fim
start "" "https://www.python.org/downloads/windows/"
goto :fim

:erro_venv
echo.
echo  Nao consegui criar o ambiente do programa.
echo  Dicas: mova esta pasta para um lugar simples, como C:\papiro_reverso, e tente de novo.
echo         Se estiver dentro do OneDrive ou de um .zip, extraia antes.
goto :fim

:erro_deps
echo.
echo  A instalacao dos componentes nao terminou. Leia a mensagem acima e de dois cliques
echo  em Iniciar.bat de novo: ele continua de onde parou.
goto :fim

:erro_exec
echo.
echo  O programa foi encerrado com erro. Copie as ultimas linhas acima e envie para o suporte.
goto :fim

:fim
echo.
pause
endlocal
