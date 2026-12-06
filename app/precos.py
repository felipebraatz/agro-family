"""Preços de atacado das Ceasas (Conab Prohort) e calculadora de valor.

Lê dados/limpos/precos.csv, com os preços das planilhas
"Tabelas de Dados - Boletim Hortigranjeiro" da Conab em dados/brutos/. O preço é a média
mensal (R$/kg) de cada Ceasa; a calculadora usa a média das Ceasas no mês mais recente.

Rotas:
    GET /api/precos?produto=&quantidade=&unidade=kg   valor estimado da venda
    GET /api/precos/produtos                          produtos disponíveis
"""

import csv
import re
import unicodedata
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query


ARQUIVO_PRECOS = Path(__file__).resolve().parent.parent / "dados" / "limpos" / "precos.csv"
FATOR_KG = {"kg": 1.0, "t": 1000.0}


def padronizar(texto) -> str:
    """'  Abóbora  SÃO ' -> 'abobora sao'."""
    sem_acento = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", sem_acento).strip().lower()


# O CSV guarda o nome sem acento (para comparar); estes são mostrados ao produtor.
NOMES = {"maca": "maçã", "mamao": "mamão"}
FONTE = "Conab, Boletim Hortigranjeiro (preço médio mensal no atacado das Ceasas)"

AVISO_PRECO = (
    "Este é o preço de atacado na Ceasa. Não é o que o produtor recebe: "
    "frete, perdas e o atravessador diminuem o valor. É uma estimativa. "
    "Procure um técnico ou a Emater."
)

router = APIRouter(prefix="/api", tags=["preços"])


class ProdutoNaoEncontrado(Exception):
    pass


class PrecosIndisponiveis(Exception):
    pass


def carregar() -> list[dict]:
    try:
        with open(ARQUIVO_PRECOS, encoding="utf-8", newline="") as arquivo:
            return [{**l, "preco": float(l["preco"])} for l in csv.DictReader(arquivo)]
    except (OSError, KeyError, ValueError) as erro:
        raise PrecosIndisponiveis(str(erro))


def listar_produtos() -> list[str]:
    return sorted({l["produto"] for l in carregar()})


def nome_produto(produto: str) -> str:
    return NOMES.get(produto, produto)


def calcular_valor(produto: str, quantidade: float, unidade: str = "kg") -> dict:
    """Valor estimado = quantidade em kg x média dos preços por kg da data mais recente."""
    fator = FATOR_KG.get(padronizar(unidade))
    if fator is None:
        raise ValueError("Unidade não aceita. Use kg ou t.")
    nome = padronizar(produto)
    linhas = [l for l in carregar() if l["produto"] == nome and l["unidade"] == "kg"]
    if not linhas:
        raise ProdutoNaoEncontrado(nome)
    data = max(l["data"] for l in linhas)
    recentes = [l for l in linhas if l["data"] == data]
    media = round(sum(l["preco"] for l in recentes) / len(recentes), 2)
    quilos = quantidade * fator
    return {
        "produto": nome,
        "nome": nome_produto(nome),
        "quantidade": quantidade,
        "unidade": padronizar(unidade),
        "preco_medio_kg": media,
        "valor_total": round(media * quilos, 2),
        "data": data,
        "ceasas": sorted({l["ceasa"] for l in recentes}),
        "fonte": FONTE,
        "aviso": AVISO_PRECO,
    }


@router.get("/precos", summary="Valor estimado de venda pelo preço de atacado das Ceasas")
def rota_precos(
    produto: str = Query(..., min_length=2, max_length=60),
    quantidade: float = Query(..., gt=0, le=1_000_000),
    unidade: str = Query("kg", description="kg ou t"),
) -> dict:
    try:
        return calcular_valor(produto, quantidade, unidade)
    except PrecosIndisponiveis:
        raise HTTPException(status_code=503, detail="Os preços ainda não estão disponíveis.")
    except ProdutoNaoEncontrado:
        raise HTTPException(status_code=404, detail="Não temos preço para esse produto.")
    except ValueError as erro:
        raise HTTPException(status_code=422, detail=str(erro))


@router.get("/precos/produtos", summary="Produtos com preço disponível")
def rota_produtos() -> dict:
    try:
        produtos = listar_produtos()
        return {"produtos": produtos, "nomes": {p: nome_produto(p) for p in produtos}}
    except PrecosIndisponiveis:
        raise HTTPException(status_code=503, detail="Os preços ainda não estão disponíveis.")
