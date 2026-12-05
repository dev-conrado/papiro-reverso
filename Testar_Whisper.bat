@echo off
setlocal EnableExtensions
chcp 65001 > nul
title Teste do Whisper
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Primeiro de dois cliques em Iniciar.bat para preparar o programa.
  goto :fim
)
".venv\Scripts\python.exe" testar_whisper.py %*
:fim
echo.
pause
endlocal
