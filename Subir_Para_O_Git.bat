@echo off
chcp 65001 > nul
title Enviar Projeto para o GitHub - Papiro Reverso

echo ========================================================
echo   🚀 ENVIAR PROJETO PAPIRO REVERSO PARA O GITHUB
echo ========================================================
echo.

:: 1. Verifica se o Git esta instalado
where git >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERRO] O Git nao foi encontrado no seu computador!
    echo.
    echo Para instalar o Git:
    echo 1. Acesse: https://git-scm.com/download/win
    echo 2. Baixe e instale a versao para Windows (basta clicar em Avancar/Next).
    echo 3. Depois de instalar, execute este arquivo novamente.
    echo.
    pause
    exit /b
)

:: 2. Entra na pasta do projeto
cd /d "%~dp0"
echo [1/4] Preparando repositorio na pasta:
echo       %cd%
echo.

:: 3. Inicializa o Git se ainda nao estiver inicializado
if not exist ".git" (
    echo [2/4] Inicializando repositorio Git...
    git init
    git branch -M main
) else (
    echo [2/4] Repositorio Git ja inicializado.
)

:: 4. Adiciona todos os arquivos (respeitando o .gitignore)
echo.
echo [3/4] Selecionando arquivos do projeto...
git add .

set /p MSG_COMMIT="Digite uma mensagem para a versao (ou pressione ENTER para padrao): "
if "%MSG_COMMIT%"=="" set MSG_COMMIT="Atualizacao da plataforma Papiro Reverso"

git commit -m "%MSG_COMMIT%"

:: 5. Verifica se o link remoto do GitHub ja esta configurado
git remote get-url origin >nul 2>nul
if %errorlevel% neq 0 (
    echo.
    echo --------------------------------------------------------
    echo ATENCAO: O repositorio do GitHub ainda nao foi vinculado!
    echo.
    echo 1. Va no site https://github.com/new e crie um repositorio.
    echo 2. Copie o link HTTPS dele (ex: https://github.com/seunome/papiro-reverso.git)
    echo --------------------------------------------------------
    echo.
    set /p REPO_URL="Cole o link do seu repositorio GitHub aqui: "
    if not "%REPO_URL%"=="" (
        git remote add origin %REPO_URL%
    ) else (
        echo [AVISO] Link nao informado. O commit foi feito localmente, mas nao foi enviado ao GitHub.
        pause
        exit /b
    )
)

:: 6. Envia para o GitHub
echo.
echo [4/4] Enviando arquivos para o GitHub...
git push -u origin main

if %errorlevel% equ 0 (
    echo.
    echo ========================================================
    echo   ✅ PROJETO ENVIADO COM SUCESSO PARA O GITHUB!
    echo ========================================================
) else (
    echo.
    echo ========================================================
    echo   [AVISO] Se foi solicitado login, autorize no navegador.
    echo   Se o repositorio ja tinha arquivos, tente:
    echo   git pull origin main --rebase
    echo   e depois execute este arquivo novamente.
    echo ========================================================
)

echo.
pause
