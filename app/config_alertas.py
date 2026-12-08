"""Configuração dos alertas do tempo pelo Telegram (sem login).

Rota:
    POST /api/alertas/config
        {"perfil_id": "...", "cidade": "Cuiabá", "uf": "MT",
         "latitude": -15.6, "longitude": -56.1, "tipos": ["chuva_forte", "geada"]}

O app não guarda nada. Ele repassa a configuração para o fluxo do n8n
(`n8n/vinculo-sem-login.workflow.json`), que salva o perfil e devolve o link
do bot no Telegram. O endereço do webhook fica no .env (N8N_ALERTAS_URL).
"""

from typing import Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import config

TEMPO_LIMITE_SEGUNDOS = 15.0
INICIO_LINK_TELEGRAM = "https://t.me/"

MENSAGEM_SEM_CONFIG = "Os alertas pelo Telegram ainda não estão disponíveis."
MENSAGEM_FORA_DO_AR = "Não foi possível salvar agora. Verifique a internet e tente de novo."

# Usado pelos testes para simular a rede. Em uso normal fica None (rede real).
TRANSPORTE_HTTP = None

router = APIRouter(prefix="/api/alertas", tags=["alertas"])

TipoAlerta = Literal["chuva_forte", "geada", "vento_forte"]


class ConfigAlertas(BaseModel):
    perfil_id: str = Field(..., pattern=r"^[A-Za-z0-9-]{8,64}$", description="Código aleatório criado no celular")
    cidade: str = Field(..., min_length=2, max_length=80)
    uf: str | None = Field(None, max_length=2)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    tipos: list[TipoAlerta] = Field(..., min_length=1, max_length=3)


def _repassar_ao_n8n(url: str, dados: dict) -> dict:
    """Envia a configuração ao n8n. Qualquer falha vira 503 com mensagem simples."""
    try:
        with httpx.Client(timeout=TEMPO_LIMITE_SEGUNDOS, transport=TRANSPORTE_HTTP) as cliente:
            resposta = cliente.post(url, json=dados)
            resposta.raise_for_status()
            return resposta.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=503, detail=MENSAGEM_FORA_DO_AR)


@router.post("/config", summary="Salva os alertas escolhidos e devolve o link do Telegram")
def salvar_config(pedido: ConfigAlertas) -> dict:
    url = config.obter("N8N_ALERTAS_URL")
    if not url:
        raise HTTPException(status_code=503, detail=MENSAGEM_SEM_CONFIG)

    dados = pedido.model_dump()
    dados["tipos"] = sorted(set(pedido.tipos))
    resposta = _repassar_ao_n8n(url, dados)

    link = resposta.get("link") if isinstance(resposta, dict) else None
    # Só devolve ao celular um link do próprio Telegram.
    if not isinstance(link, str) or not link.startswith(INICIO_LINK_TELEGRAM):
        raise HTTPException(status_code=502, detail=MENSAGEM_FORA_DO_AR)
    return {
        "link": link,
        "expira_em": resposta.get("expira_em"),
        "vinculado": resposta.get("vinculado") is True,
    }
