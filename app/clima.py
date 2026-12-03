"""Clima do Agro Family: previsão de 7 dias e busca de cidade (Open-Meteo, sem chave).

Rotas:
    GET /api/clima?lat=&lon=   previsão diária: máxima, mínima, chuva, rajada e alertas
    GET /api/localizar?nome=   acha latitude e longitude de uma cidade do Brasil
"""

import httpx
from fastapi import APIRouter, HTTPException, Query

from app.alertas import gerar_alertas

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
    # Rajada de vento é opcional: entra só se o Open-Meteo mandar.
    rajadas = diario.get("wind_gusts_10m_max")
    if isinstance(rajadas, list) and len(rajadas) == len(dias):
        for dia, rajada in zip(dias, rajadas):
            dia["rajada_kmh"] = rajada
    if not dias:
        raise HTTPException(status_code=502, detail="O serviço de clima respondeu de forma incompleta. Tente de novo.")
    return {
        "localizacao": {"latitude": lat, "longitude": lon},
        "fuso": FUSO,
        "dias": dias,
        "aviso": AVISO_TECNICO,
    }


def buscar_previsao(lat: float, lon: float) -> dict:
    """Busca e limpa a previsão de 7 dias. Reaproveitada pelo chatbot e pelo script de alertas."""
    dados = _pedir(
        PREVISAO_URL,
        {
            "latitude": lat,
            "longitude": lon,
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_gusts_10m_max",
            "timezone": FUSO,
            "forecast_days": DIAS_PREVISAO,
        },
    )
    return montar_previsao(lat, lon, dados)


@router.get("/clima", summary="Previsão de 7 dias: temperatura máxima, mínima, chuva e alertas")
def previsao(
    lat: float = Query(..., ge=-90, le=90, description="Latitude, entre -90 e 90"),
    lon: float = Query(..., ge=-180, le=180, description="Longitude, entre -180 e 180"),
) -> dict:
    resultado = buscar_previsao(lat, lon)
    resultado["alertas"] = gerar_alertas(resultado)
    return resultado


SIGLAS_UF = {
    "Acre": "AC", "Alagoas": "AL", "Amapá": "AP", "Amazonas": "AM", "Bahia": "BA", "Ceará": "CE",
    "Distrito Federal": "DF", "Espírito Santo": "ES", "Goiás": "GO", "Maranhão": "MA",
    "Mato Grosso": "MT", "Mato Grosso do Sul": "MS", "Minas Gerais": "MG", "Pará": "PA",
    "Paraíba": "PB", "Paraná": "PR", "Pernambuco": "PE", "Piauí": "PI", "Rio de Janeiro": "RJ",
    "Rio Grande do Norte": "RN", "Rio Grande do Sul": "RS", "Rondônia": "RO", "Roraima": "RR",
    "Santa Catarina": "SC", "São Paulo": "SP", "Sergipe": "SE", "Tocantins": "TO",
}
MAX_SUGESTOES = 8


@router.get("/cidades", summary="Sugere cidades do Brasil enquanto a pessoa digita")
def sugerir_cidades(nome: str = Query(..., min_length=2, max_length=80, description="Começo do nome")) -> dict:
    """Lista até 8 cidades (sem aeroportos nem repetidas) com a sigla do estado."""
    dados = _pedir(
        GEOCODING_URL,
        {"name": nome, "count": 30, "language": "pt", "format": "json", "countryCode": "BR"},
    )
    cidades, vistas = [], set()
    for item in dados.get("results") or []:
        if not str(item.get("feature_code", "PPL")).startswith("PPL"):
            continue
        try:
            nome_cidade, lat, lon = item["name"], item["latitude"], item["longitude"]
        except (KeyError, TypeError):
            continue
        estado = item.get("admin1")
        chave = (nome_cidade, estado)
        if chave in vistas:
            continue
        vistas.add(chave)
        cidades.append({
            "nome": nome_cidade,
            "estado": estado,
            "uf": SIGLAS_UF.get(estado),
            "latitude": lat,
            "longitude": lon,
        })
        if len(cidades) == MAX_SUGESTOES:
            break
    return {"cidades": cidades}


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

