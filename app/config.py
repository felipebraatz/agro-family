"""Leitura das chaves do arquivo .env (sem biblioteca extra).

As chaves (GEMINI_API_KEY, TELEGRAM_TOKEN) ficam só no .env, que não entra no Git.
Uma variável de ambiente já definida tem prioridade sobre o .env.
"""

import os
from pathlib import Path

ARQUIVO_ENV = Path(__file__).resolve().parent.parent / ".env"


def _ler_env(caminho: Path) -> dict[str, str]:
    valores: dict[str, str] = {}
    try:
        linhas = caminho.read_text(encoding="utf-8").splitlines()
    except OSError:
        return valores
    for linha in linhas:
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        nome, valor = linha.split("=", 1)
        valores[nome.strip()] = valor.strip().strip('"').strip("'")
    return valores


def obter(nome: str) -> str | None:
    """Devolve o valor da chave, ou None se não existir ou estiver vazia."""
    valor = os.environ.get(nome)
    if valor is None:
        valor = _ler_env(ARQUIVO_ENV).get(nome)
    return valor or None


def tem_chave(nome: str) -> bool:
    """Diz só se a chave está configurada. Nunca devolve o valor."""
    return obter(nome) is not None
