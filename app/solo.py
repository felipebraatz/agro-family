"""Solo do ponto escolhido: pH, argila, areia e carbono orgânico (SoilGrids / ISRIC, sem chave).

Rota:
    GET /api/solo?lat=&lon=

Os valores são uma estimativa regional por mapa (resolução de 250 m), média de 0 a 30 cm.
Não substituem a análise de solo em laboratório.
"""

import json
import math
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException, Query

# Serviço de mapas (WMS) do SoilGrids: ~1 s por pedido. A API REST (rest.isric.org) é beta,
# limitada a 5 chamadas por minuto e levava 40 s ou mais por ponto.
SOILGRIDS_WMS_URL = "https://maps.isric.org/mapserv"
PROPRIEDADES = ["phh2o", "clay", "sand", "soc"]
# Camadas de 0 a 30 cm e a espessura de cada uma (para a média ponderada).
CAMADAS = {"0-5cm": 5, "5-15cm": 10, "15-30cm": 15}
TEMPO_LIMITE_SEGUNDOS = 10.0
PASTA_CACHE = Path(__file__).resolve().parent.parent / "dados" / "cache_solo"
# Anéis de busca quando o ponto não tem dado (cidade ou água): ~5, ~11 e ~22 km.
RAIOS_BUSCA_GRAUS = (0.05, 0.1, 0.2)

# Limites de interpretação.
# pH em água: classes da "5ª Aproximação" (CFSEMG, Recomendações para o uso de
# corretivos e fertilizantes em Minas Gerais, 1999).
PH_MUITO_ACIDO = 4.5   # abaixo: acidez muito alta
PH_ACIDO = 5.5         # abaixo: acidez alta
PH_BOM_ATE = 6.0       # de 5,5 a 6,0: faixa boa para a maioria das culturas
PH_NEUTRO_ATE = 7.0    # de 6,1 a 7,0: acidez fraca; acima: alcalino
# Textura: grupos texturais da Embrapa (Sistema Brasileiro de Classificação de Solos).
ARGILA_MUITO_ARGILOSO = 60.0   # % de argila acima disso
ARGILA_ARGILOSO = 35.0         # % de argila a partir disso
AREIA_MENOS_ARGILA_ARENOSO = 70.0  # areia - argila acima disso: textura arenosa
# Carbono orgânico (g/kg) = matéria orgânica / 1,724. Classes de matéria orgânica
# da 5ª Aproximação: baixa até 2,0 dag/kg e média até 4,0 dag/kg.
CARBONO_BAIXO = 11.6   # 20 g/kg de matéria orgânica
CARBONO_MEDIO = 23.2   # 40 g/kg de matéria orgânica

AVISO_SOLO = (
    "Estimativa regional, não é análise do terreno. Os dados vêm de um mapa mundial (SoilGrids). "
    "Faça a análise de solo em laboratório. Procure um técnico antes de plantar, colher ou aplicar qualquer produto."
)
MENSAGEM_ERRO = "Não foi possível buscar os dados do solo agora. Tente de novo em alguns minutos."

# Usado pelos testes para simular a rede. Em uso normal fica None (rede real).
TRANSPORTE_HTTP = None

router = APIRouter(prefix="/api", tags=["solo"])


def interpretar_solo(ph, argila, areia, carbono) -> dict[str, str]:
    """Função pura: transforma os números em uma frase de ação para cada resultado."""
    frases = {}

    if ph is None:
        frases["ph"] = "Sem dado de pH para este ponto. Peça a análise de solo ao técnico."
    elif ph < PH_MUITO_ACIDO:
        frases["ph"] = "Solo muito ácido: converse com o técnico sobre calagem antes de plantar."
    elif ph < PH_ACIDO:
        frases["ph"] = "Solo ácido: converse com o técnico sobre calagem."
    elif ph <= PH_BOM_ATE:
        frases["ph"] = "pH bom para a maioria das culturas. Confirme com a análise e o técnico."
    elif ph <= PH_NEUTRO_ATE:
        frases["ph"] = "Solo pouco ácido, quase neutro. Não costuma precisar de calcário; confirme com o técnico."
    else:
        frases["ph"] = "Solo alcalino: não use calcário. Converse com o técnico."

    if argila is None or areia is None:
        frases["textura"] = "Sem dado de textura para este ponto. Peça a análise de solo ao técnico."
    elif argila > ARGILA_MUITO_ARGILOSO:
        frases["textura"] = "Solo muito argiloso: segura água, mas encharca e endurece. Cuidado com máquina no solo molhado. Fale com o técnico."
    elif argila >= ARGILA_ARGILOSO:
        frases["textura"] = "Solo argiloso: segura bem água e adubo. Evite mexer na terra muito molhada. Fale com o técnico."
    elif areia - argila > AREIA_MENOS_ARGILA_ARENOSO:
        frases["textura"] = "Solo arenoso: a água e o adubo escorrem rápido. Divida a adubação e cubra o solo com palha. Fale com o técnico."
    else:
        frases["textura"] = "Solo médio, nem arenoso nem argiloso: bom equilíbrio entre água e ar. Fale com o técnico sobre o manejo."

    if carbono is None:
        frases["carbono"] = "Sem dado de matéria orgânica para este ponto. Peça a análise de solo ao técnico."
    elif carbono < CARBONO_BAIXO:
        frases["carbono"] = "Pouca matéria orgânica: use esterco, composto ou adubo verde. Fale com o técnico."
    elif carbono < CARBONO_MEDIO:
        frases["carbono"] = "Matéria orgânica média: mantenha a palhada e o composto. Fale com o técnico."
    else:
        frases["carbono"] = "Matéria orgânica boa: continue cuidando da cobertura do solo. Fale com o técnico."

    return frases


def _arquivo_cache(lat: float, lon: float) -> Path:
    return PASTA_CACHE / f"{lat:.2f}_{lon:.2f}.json"


def _valor_no_mapa(cliente: httpx.Client, propriedade: str, camada: str, lat: float, lon: float) -> int | float | None:
    """Valor de uma propriedade numa camada, pelo serviço de mapas (WMS GetFeatureInfo).
    Pede um quadrado de 3x3 pixels em volta do ponto e lê o pixel do meio (I=1, J=1).
    None quando o mapa não tem dado ali (cidade, água)."""
    nome = f"{propriedade}_{camada}_mean"
    params = {
        "map": f"/map/{propriedade}.map",
        "SERVICE": "WMS",
        "VERSION": "1.3.0",
        "REQUEST": "GetFeatureInfo",
        "STYLES": "",
        "CRS": "EPSG:4326",  # no WMS 1.3.0 a ordem da caixa é lat,lon
        "LAYERS": nome,
        "QUERY_LAYERS": nome,
        "BBOX": f"{lat - 0.01:.4f},{lon - 0.01:.4f},{lat + 0.01:.4f},{lon + 0.01:.4f}",
        "WIDTH": 3,
        "HEIGHT": 3,
        "I": 1,
        "J": 1,
        "INFO_FORMAT": "text/html",
    }
    resposta = cliente.get(SOILGRIDS_WMS_URL, params=params)
    resposta.raise_for_status()
    # A resposta é uma página pequena com <span id="value">51</span>.
    achado = re.search(r'id="value">(-?\d+(?:\.\d+)?)<', resposta.text)
    if not achado:
        return None
    valor = float(achado.group(1))
    if valor < 0:  # negativo é o código de "sem dado"
        return None
    return int(valor) if valor.is_integer() else valor


def _baixar_soilgrids(lat: float, lon: float) -> dict:
    """Busca as propriedades no serviço de mapas e monta o mesmo formato da API REST
    (properties.layers), que é o que extrair_valores lê. O pH de 0-5 cm vai primeiro:
    se não há dado ali, o ponto é cidade ou água e não vale pedir o resto (a busca
    em anéis fica barata). Senão os outros pedidos vão todos ao mesmo tempo."""
    with httpx.Client(timeout=TEMPO_LIMITE_SEGUNDOS, transport=TRANSPORTE_HTTP) as cliente:
        primeira_camada = next(iter(CAMADAS))
        valores = {(PROPRIEDADES[0], primeira_camada): _valor_no_mapa(cliente, PROPRIEDADES[0], primeira_camada, lat, lon)}
        if valores[(PROPRIEDADES[0], primeira_camada)] is not None:
            faltam = [(p, c) for p in PROPRIEDADES for c in CAMADAS if (p, c) not in valores]
            with ThreadPoolExecutor(max_workers=len(faltam)) as executor:
                resultados = executor.map(lambda pc: _valor_no_mapa(cliente, pc[0], pc[1], lat, lon), faltam)
                valores.update(zip(faltam, resultados))
    camadas = [
        {
            "name": propriedade,
            "unit_measure": {"d_factor": 10},
            "depths": [{"label": c, "values": {"mean": valores.get((propriedade, c))}} for c in CAMADAS],
        }
        for propriedade in PROPRIEDADES
    ]
    return {"properties": {"layers": camadas}, "fonte": "SoilGrids (ISRIC), serviço de mapas WMS"}


def _buscar_soilgrids(lat: float, lon: float) -> dict:
    arquivo = _arquivo_cache(lat, lon)
    if arquivo.exists():
        try:
            return json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    try:
        dados = _baixar_soilgrids(lat, lon)
    except httpx.HTTPError:
        raise HTTPException(status_code=503, detail=MENSAGEM_ERRO)
    try:
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(json.dumps(dados), encoding="utf-8")
    except OSError:
        pass  # sem cache não é problema
    return dados


def _media_0_30(camada: dict) -> float | None:
    """Média ponderada pela espessura, já convertida para a unidade comum."""
    fator = (camada.get("unit_measure") or {}).get("d_factor") or 10
    soma, peso = 0.0, 0
    for profundidade in camada.get("depths") or []:
        espessura = CAMADAS.get(profundidade.get("label"))
        valor = (profundidade.get("values") or {}).get("mean")
        if espessura and isinstance(valor, (int, float)):
            soma += valor / fator * espessura
            peso += espessura
    return round(soma / peso, 1) if peso else None


def extrair_valores(dados: dict) -> dict:
    camadas = {c.get("name"): c for c in (dados.get("properties") or {}).get("layers") or []}
    media = lambda nome: _media_0_30(camadas[nome]) if nome in camadas else None
    return {
        "ph": media("phh2o"),
        "argila_pct": media("clay"),
        "areia_pct": media("sand"),
        "carbono_g_kg": media("soc"),
    }


def _distancia_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância aproximada em km (boa o bastante para poucos km)."""
    dy = (lat2 - lat1) * 111.0
    dx = (lon2 - lon1) * 111.0 * math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot(dx, dy)


def _valores_do_ponto(lat: float, lon: float) -> dict | None:
    """Valores do ponto, ou None se o mapa não tem dado ali. Falha de rede vira HTTPException."""
    valores = extrair_valores(_buscar_soilgrids(lat, lon))
    return None if all(v is None for v in valores.values()) else valores


def _procurar_ao_redor(lat: float, lon: float) -> tuple[float, float, dict] | None:
    """O mapa de solo não cobre área urbana nem água. Como o centro da cidade quase
    sempre é urbano, procura em anéis cada vez maiores o ponto mais perto com dado.
    Os pontos de cada anel são consultados ao mesmo tempo."""
    falhas = 0
    for raio in RAIOS_BUSCA_GRAUS:
        pontos = [
            (round(lat + dy * raio, 2), round(lon + dx * raio, 2))
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))
        ]
        achados = []
        with ThreadPoolExecutor(max_workers=len(pontos)) as executor:
            futuros = {executor.submit(_valores_do_ponto, *p): p for p in pontos}
            for futuro, ponto in futuros.items():
                try:
                    valores = futuro.result()
                except HTTPException:
                    falhas += 1
                    continue
                if valores:
                    achados.append((_distancia_km(lat, lon, *ponto), ponto, valores))
        if achados:
            _, (lat_achado, lon_achado), valores = min(achados, key=lambda a: a[0])
            return lat_achado, lon_achado, valores
    if falhas:
        raise HTTPException(status_code=503, detail=MENSAGEM_ERRO)
    return None


def buscar_solo(lat: float, lon: float) -> dict:
    """Busca, converte e interpreta. Reaproveitada pelo chatbot."""
    lat, lon = round(lat, 2), round(lon, 2)
    lat_usada, lon_usada = lat, lon
    valores = _valores_do_ponto(lat, lon)
    if valores is None:
        achado = _procurar_ao_redor(lat, lon)
        if achado is None:
            raise HTTPException(status_code=404, detail="Não há dado de solo perto deste ponto (pode ser área urbana ou água).")
        lat_usada, lon_usada, valores = achado
    return {
        "localizacao": {"latitude": lat, "longitude": lon},
        "ponto_usado": {
            "latitude": lat_usada,
            "longitude": lon_usada,
            "distancia_km": round(_distancia_km(lat, lon, lat_usada, lon_usada), 1),
        },
        "valores": valores,
        "frases": interpretar_solo(valores["ph"], valores["argila_pct"], valores["areia_pct"], valores["carbono_g_kg"]),
        "aviso": AVISO_SOLO,
        "fonte": "SoilGrids (ISRIC), média de 0 a 30 cm",
    }


@router.get("/solo", summary="Solo do ponto: pH, argila, areia e carbono orgânico (estimativa)")
def rota_solo(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
) -> dict:
    return buscar_solo(lat, lon)
