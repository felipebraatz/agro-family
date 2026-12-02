"""Clima do Agro Family: previsao de 7 dias e busca de cidade (Open-Meteo, sem chave).

Rotas:
    GET /api/clima?lat=&lon=   previsao diaria: maxima, minima e chuva
    GET /api/localizar?nome=   acha latitude e longitude de uma cidade do Brasil
"""

import httpx
from fastapi import APIRouter, HTTPException, Query

PREVISAO_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FUSO = "America/Sao_Paulo"
TEMPO_LIMITE_SEGUNDOS = 10.0
DIAS_PREVISAO = 7

AVISO_TECNICO = (
    "Esta previsão é uma ajuda. Antes de plantar, colher ou aplicar qualquer produto, "
    "procure um técnico."
)
MENSAGEM_SEM_CONEXAO = "Não foi possível buscar a previsão agora. Verifique a internet e tente de novo."

# Usado pelos testes para simular a rede. Em uso normal fica None (rede real).
TRANSPORTE_HTTP = None

router = APIRouter(prefix="/api", tags=["clima"])


def _pedir(url: str, params: dict) -> dict:
    """Faz a chamada HTTP e devolve o JSON. Qualquer falha de rede vira 503 com mensagem simples."""
    try:
        with httpx.Client(timeout=TEMPO_LIMITE_SEGUNDOS, transport=TRANSPORTE_HTTP) as cliente:
            resposta = cliente.get(url, params=params)
            resposta.raise_for_status()
            return resposta.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=503, detail=MENSAGEM_SEM_CONEXAO)


def montar_previsao(lat: float, lon: float, dados: dict) -> dict:
    """Transforma a resposta crua do Open-Meteo em um JSON simples para a tela."""
    diario = dados.get("daily") or {}
    try:
        dias = [
            {
                "data": data,
                "temperatura_maxima": maxima,
                "temperatura_minima": minima,
                "chuva_mm": chuva,
            }
            for data, maxima, minima, chuva in zip(
                diario["time"],
                diario["temperature_2m_max"],
                diario["temperature_2m_min"],
                diario["precipitation_sum"],
            )
        ]
    except (KeyError, TypeError):
        dias = []
    if not dias:
        raise HTTPException(status_code=502, detail="O serviço de clima respondeu de forma incompleta. Tente de novo.")
    return {
        "localizacao": {"latitude": lat, "longitude": lon},
        "fuso": FUSO,
        "dias": dias,
        "aviso": AVISO_TECNICO,
    }


@router.get("/clima", summary="Previsao de 7 dias: temperatura maxima, minima e chuva")
def previsao(
    lat: float = Query(..., ge=-90, le=90, description="Latitude, entre -90 e 90"),
    lon: float = Query(..., ge=-180, le=180, description="Longitude, entre -180 e 180"),
) -> dict:
    dados = _pedir(
        PREVISAO_URL,
        {
            "latitude": lat,
            "longitude": lon,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
            "timezone": FUSO,
            "forecast_days": DIAS_PREVISAO,
        },
    )
    return montar_previsao(lat, lon, dados)


@router.get("/localizar", summary="Acha latitude e longitude de uma cidade do Brasil")
def localizar(nome: str = Query(..., min_length=2, max_length=80, description="Nome da cidade")) -> dict:
    dados = _pedir(
        GEOCODING_URL,
        {"name": nome, "count": 1, "language": "pt", "format": "json", "countryCode": "BR"},
    )
    resultados = dados.get("results") or []
    if not resultados:
        raise HTTPException(status_code=404, detail="Cidade não encontrada. Tente escrever de outro jeito.")
    cidade = resultados[0]
    try:
        return {
            "nome": cidade["name"],
            "estado": cidade.get("admin1"),
            "latitude": cidade["latitude"],
            "longitude": cidade["longitude"],
        }
    except (KeyError, TypeError):
        raise HTTPException(status_code=502, detail="O serviço de busca de cidade respondeu de forma incompleta.")
