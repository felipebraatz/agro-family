"""Contador de tokens gastos com a chave do Gemini no dia.

O Google não informa por API quanto ainda resta da cota. Então o app soma os
tokens que o próprio Gemini diz ter usado em cada resposta (usageMetadata) e
compara com o limite escrito no .env (GEMINI_LIMITE_TOKENS_DIA).
A cota do Gemini zera à meia-noite no horário do Pacífico, e o contador também.
Só números são salvos (nada de perguntas ou respostas).
"""

import json
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app import config

# No Vercel só a pasta /tmp aceita gravação, e ela é de cada instância (zera quando a instância
# é trocada). Lá o contador é aproximado; para um número exato seria preciso um banco (ex.: Upstash).
if os.environ.get("VERCEL"):
    ARQUIVO_USO = Path("/tmp") / "uso_gemini.json"
else:
    ARQUIVO_USO = Path(__file__).resolve().parent.parent / "dados" / "uso_gemini.json"
LIMITE_PADRAO = 250_000

try:
    from zoneinfo import ZoneInfo

    FUSO_COTA = ZoneInfo("America/Los_Angeles")
except Exception:  # noqa: BLE001 - Windows sem tzdata: usa UTC-8 fixo
    FUSO_COTA = timezone(timedelta(hours=-8))

_trava = threading.Lock()


def _hoje() -> str:
    return datetime.now(FUSO_COTA).date().isoformat()


def limite() -> int:
    try:
        valor = int(config.obter("GEMINI_LIMITE_TOKENS_DIA") or LIMITE_PADRAO)
    except ValueError:
        valor = LIMITE_PADRAO
    return max(valor, 1)


def _ler() -> dict:
    vazio = {"dia": _hoje(), "tokens": 0, "pedidos": 0, "esgotado": False}
    try:
        dados = json.loads(ARQUIVO_USO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return vazio
    if not isinstance(dados, dict) or dados.get("dia") != vazio["dia"]:
        return vazio
    return {**vazio, **dados}


def _gravar(dados: dict) -> None:
    try:
        ARQUIVO_USO.parent.mkdir(parents=True, exist_ok=True)
        ARQUIVO_USO.write_text(json.dumps(dados), encoding="utf-8")
    except OSError:
        pass  # sem disco gravável o chat continua; só o contador se perde


def registrar(tokens: int) -> None:
    with _trava:
        dados = _ler()
        dados["tokens"] += max(int(tokens or 0), 0)
        dados["pedidos"] += 1
        _gravar(dados)


def marcar_esgotado() -> None:
    """O Gemini respondeu 429: a cota acabou, mesmo que a soma local seja menor."""
    with _trava:
        dados = _ler()
        dados["esgotado"] = True
        _gravar(dados)


def resumo() -> dict:
    dados = _ler()
    total = limite()
    esgotado = bool(dados["esgotado"]) or dados["tokens"] >= total
    return {
        "usados": dados["tokens"],
        "limite": total,
        "pedidos": dados["pedidos"],
        "esgotado": esgotado,
        "chave_configurada": bool(config.obter("GEMINI_API_KEY")),
    }
