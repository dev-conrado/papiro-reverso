@echo off
setlocal EnableExtensions
chcp 65001 > nul
title Instalar transcricao (opcional)
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Primeiro de dois cliques em Iniciar.bat para preparar o programa.
  goto :fim
)
echo Instalando os componentes de transcricao e IA. Sao pesados: pode levar varios minutos...
".venv\Scripts\python.exe" bootstrap.py --transcricao
:fim
echo.
pause
endlocal
