#!/bin/bash
cd "$(dirname "$0")" || exit 1

parar() {
  echo
  read -r -p " Aperte Enter para fechar..." _
  exit 1
}

echo
echo " ==== Agro Family ===="
echo

# 1. Achar o Python 3
PYTHON=""
for p in python3 python; do
  if command -v "$p" >/dev/null 2>&1 && "$p" -c "import sys; sys.exit(sys.version_info[0] != 3)" >/dev/null 2>&1; then
    PYTHON="$p"
    break
  fi
done
if [ -z "$PYTHON" ]; then
  echo " Não achei o Python 3 neste computador."
  echo " Baixe e instale em https://www.python.org/downloads/ e depois abra este atalho de novo."
  parar
fi

# 2. Ambiente .venv
if [ ! -x ".venv/bin/python" ]; then
  echo " Preparando o programa pela primeira vez. Isso pode levar alguns minutos..."
  rm -rf .venv
  if ! "$PYTHON" -m venv .venv; then
    echo " Não consegui preparar a pasta .venv. Veja a mensagem acima."
    parar
  fi
fi
VPY=".venv/bin/python"

# 3. Dependências, só quando o requirements.txt mudar
if ! cmp -s requirements.txt .venv/requirements.instalado; then
  echo " Instalando o que o programa precisa..."
  if ! "$VPY" -m pip install -r requirements.txt; then
    echo " Primeira tentativa falhou. Tentando de novo..."
    "$VPY" -m pip install --upgrade pip
    if ! "$VPY" -m pip install -r requirements.txt; then
      echo " Não consegui instalar o que o programa precisa."
      echo " Confira a internet e tente de novo. A mensagem do erro está logo acima."
      parar
    fi
  fi
  cp requirements.txt .venv/requirements.instalado
fi

# 4. Arquivo .env com as chaves, opcional
if [ ! -f .env ]; then
  if [ -f .env.exemplo ]; then
    cp .env.exemplo .env
  elif [ -f .env.example ]; then
    cp .env.example .env
  else
    printf 'GEMINI_API_KEY=\nTELEGRAM_TOKEN=\n' > .env
  fi
  echo
  echo " Aviso: foi criado o arquivo .env sem chaves."
  echo " As chaves são opcionais. O site funciona sem elas,"
  echo " só o chat e os alertas ficam indisponíveis."
  echo
fi

# 5. Pasta do banco de dados
mkdir -p dados

# 6. Porta livre: 8000, senão 8080
porta_livre() {
  "$VPY" -c "import socket;s=socket.socket();s.bind(('127.0.0.1',$1))" >/dev/null 2>&1
}
PORTA=8000
if ! porta_livre 8000; then
  if porta_livre 8080; then
    PORTA=8080
    echo " A porta 8000 está ocupada. Usando a porta 8080."
  else
    echo " As portas 8000 e 8080 estão ocupadas. Feche o outro programa que usa essas portas e tente de novo."
    parar
  fi
fi

# 7. Abrir o navegador e subir o servidor
URL="http://127.0.0.1:$PORTA"
echo
echo " Abrindo $URL no navegador..."
echo " Deixe esta janela aberta enquanto usar o programa. Para parar, feche a janela."
echo
(sleep 3; open "$URL") &
"$VPY" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORTA"

# 8. Se o servidor parar
echo
echo " O servidor parou. Se houve erro, a mensagem está logo acima."
parar
