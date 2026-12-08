@echo off
setlocal
cd /d "%~dp0"
title Agro Family

echo.
echo  ==== Agro Family ====
echo.

REM 1. Achar o Python 3
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY python --version >nul 2>&1 && set "PY=python"
if not defined PY python3 --version >nul 2>&1 && set "PY=python3"
if not defined PY goto sem_python

REM 2. Ambiente .venv
if exist ".venv\Scripts\python.exe" goto venv_ok
echo  Preparando o programa pela primeira vez. Isso pode levar alguns minutos...
if exist ".venv" rmdir /s /q ".venv"
call %PY% -m venv .venv
if errorlevel 1 goto erro_venv
:venv_ok
set "VPY=.venv\Scripts\python.exe"

REM 3. Dependencias, so quando o requirements.txt mudar
fc /b requirements.txt .venv\requirements.instalado >nul 2>&1
if not errorlevel 1 goto deps_ok
echo  Instalando o que o programa precisa...
call "%VPY%" -m pip install -r requirements.txt
if not errorlevel 1 goto deps_gravar
echo  Primeira tentativa falhou. Tentando de novo...
call "%VPY%" -m pip install --upgrade pip
call "%VPY%" -m pip install -r requirements.txt
if errorlevel 1 goto erro_pip
:deps_gravar
copy /y requirements.txt .venv\requirements.instalado >nul
:deps_ok

REM 4. Arquivo .env com as chaves, opcional
if exist ".env" goto env_ok
if exist ".env.exemplo" copy /y ".env.exemplo" ".env" >nul
if not exist ".env" if exist ".env.example" copy /y ".env.example" ".env" >nul
if not exist ".env" (
  echo GEMINI_API_KEY=
  echo TELEGRAM_TOKEN=
) > ".env"
echo.
echo  Aviso: foi criado o arquivo .env sem chaves.
echo  As chaves sao opcionais. O site funciona sem elas,
echo  so o chat e os alertas ficam indisponiveis.
echo.
:env_ok

REM 5. Pasta do banco de dados
if not exist "dados" mkdir dados

REM 6. Porta livre: 8000, senao 8080
set "PORTA=8000"
"%VPY%" -c "import socket;s=socket.socket();s.bind(('127.0.0.1',8000))" >nul 2>&1
if not errorlevel 1 goto porta_ok
set "PORTA=8080"
"%VPY%" -c "import socket;s=socket.socket();s.bind(('127.0.0.1',8080))" >nul 2>&1
if errorlevel 1 goto erro_porta
echo  A porta 8000 esta ocupada. Usando a porta 8080.
:porta_ok

REM 7. Abrir o navegador e subir o servidor
set "URL=http://127.0.0.1:%PORTA%"
echo.
echo  Abrindo %URL% no navegador...
echo  Deixe esta janela aberta enquanto usar o programa. Para parar, feche a janela.
echo.
start "" /b "%VPY%" -c "import time,webbrowser;time.sleep(3);webbrowser.open('%URL%')"
"%VPY%" -m uvicorn app.main:app --host 127.0.0.1 --port %PORTA%

REM 8. Se o servidor parar
echo.
echo  O servidor parou. Se houve erro, a mensagem esta logo acima.
goto fim

:sem_python
echo  Nao achei o Python 3 neste computador.
echo  Baixe e instale em https://www.python.org/downloads/
echo  Na instalacao, marque a opcao Add Python to PATH. Depois abra este atalho de novo.
goto fim

:erro_venv
echo  Nao consegui preparar a pasta .venv. Veja a mensagem acima.
goto fim

:erro_pip
echo  Nao consegui instalar o que o programa precisa.
echo  Confira a internet e tente de novo. A mensagem do erro esta logo acima.
goto fim

:erro_porta
echo  As portas 8000 e 8080 estao ocupadas. Feche o outro programa que usa essas portas e tente de novo.
goto fim

:fim
echo.
pause
endlocal
