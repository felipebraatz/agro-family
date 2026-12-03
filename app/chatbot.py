"""Chatbot do Agro Family (Gemini).

Rota:
    POST /api/chat   {"pergunta": "...", "lat": -15.6, "lon": -56.1, "produto": "tomate"}

Como funciona:
    1. junta os dados do app (clima, solo, preço e guia de venda);
    2. manda a pergunta e os dados para o Gemini, com regras rígidas;
    3. confere a resposta: número ou nome que não está nos dados -> resposta de segurança;
    4. garante que a resposta termina com a recomendação de procurar um técnico.
Nenhuma pergunta ou resposta é salva no servidor.
"""

import json
import re
import unicodedata

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import config
from app.ferramentas import (
    GUIA_VENDA,
    ferramenta_clima,
    ferramenta_preco,
    ferramenta_solo,
    produtos_na_pergunta,
)
from app.precos import PrecosIndisponiveis, listar_produtos

# Nome do modelo conferido na documentação do Gemini (ai.google.dev) em dez/2026.
# Pode ser trocado sem mexer no código: GEMINI_MODELO=... no .env.
MODELO_PADRAO = "gemini-3.8-flash"
MODELO_GEMINI = config.obter("GEMINI_MODELO") or MODELO_PADRAO
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
TEMPO_LIMITE_SEGUNDOS = 20

LINHA_TECNICO = "Procure um técnico antes de plantar, colher ou aplicar qualquer produto."
RESPOSTA_SEGURANCA = "Não tenho essa informação. Procure um técnico ou a Emater."
MENSAGEM_SEM_CHAVE = "O chat ainda não está disponível neste momento."
AVISO_CHAT = "As respostas são uma estimativa feita com os dados do app. Não substituem a análise de laboratório nem o técnico."

PROMPT_SISTEMA = f"""Você é o assistente do Agro Family, um app para o agricultor familiar brasileiro.
Regras obrigatórias:
1. Responda só com os dados fornecidos na mensagem, na seção DADOS. Não use nenhum outro conhecimento.
2. Se a resposta não estiver nos dados, responda exatamente: "Não tenho essa informação."
3. Não invente números, nomes de produtos, marcas, doses ou datas.
4. Escreva em português do Brasil, simples, para quem não estudou agronomia. Frases curtas, de ação. No máximo 5 frases.
5. Não use markdown, listas ou emojis.
6. Preço da Ceasa é de atacado: deixe claro que não é o que o produtor recebe.
7. Escreva os números com algarismos (14 °C, 8,6 mm), nunca por extenso.
8. Fale dos dias pelo nome do campo "dia" (ex.: "sexta-feira, 4/12"), nunca no formato 2026-12-04.
9. Frio ou calor: responda com as temperaturas mínima e máxima da seção "temperaturas" e diga em que dia.
10. "Vale plantar agora?" ou parecido: diga como estão a chuva da semana, o risco de geada e o solo, usando os dados.
    Não indique cultura, dose nem data de plantio; diga que a decisão deve ser feita com o técnico.
11. Preço sem dizer o produto: liste os produtos de "produtos_com_preco" e peça para escrever o nome do produto.
12. Termine sempre com a frase: "{LINHA_TECNICO}"
"""

# Palavras com maiúscula que podem aparecer mesmo sem estar nos dados.
NOMES_PERMITIDOS = {
    "procure", "emater", "agro", "family", "ceasa", "ceasas", "conab", "brasil", "não", "sim", "celsius",
    # Dias e meses costumam vir com maiúscula mesmo no meio da frase.
    "hoje", "amanhã", "segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo", "feira",
    "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
}
# Números pequenos de contagem ("2 dias", "1 vez").
NUMEROS_PERMITIDOS = {str(n) for n in range(1, 8)}

# Usado pelos testes para simular a rede. Em uso normal fica None (rede real).
TRANSPORTE_HTTP = None

router = APIRouter(prefix="/api", tags=["chat"])


class PerguntaChat(BaseModel):
    pergunta: str = Field(..., min_length=1, max_length=1000)
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    produto: str | None = Field(None, max_length=60)


# ---------- dados ----------

def juntar_dados(pergunta: str, lat: float | None, lon: float | None, produto: str | None) -> dict:
    """Chama as ferramentas disponíveis. Uma ferramenta que falha fica de fora, sem quebrar o chat."""
    dados: dict = {"venda": GUIA_VENDA}
    if lat is not None and lon is not None:
        for nome, ferramenta in (("clima", ferramenta_clima), ("solo", ferramenta_solo)):
            try:
                dados[nome] = ferramenta(lat, lon)
            except Exception:  # noqa: BLE001 - qualquer falha externa só tira o dado
                pass
    produtos = produtos_na_pergunta(pergunta)
    if produto and produto not in produtos:
        produtos.append(produto)
    precos = []
    for item in produtos:
        try:
            precos.append(ferramenta_preco(item))
        except Exception:  # noqa: BLE001
            pass
    if precos:
        dados["precos"] = precos
    elif re.search(r"\b(preco|vale|valor|vend|pag)", _sem_acento(pergunta)):
        try:
            dados["produtos_com_preco"] = listar_produtos()
        except PrecosIndisponiveis:
            pass
    return dados


# ---------- validação ----------

def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii").lower()


def _canonico(numero: float) -> str:
    return str(int(numero)) if float(numero).is_integer() else f"{numero:g}"


def _numeros(texto: str) -> list[float]:
    return [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", texto)]


def _numeros_aceitos(texto_dados: str) -> set[str]:
    aceitos = set(NUMEROS_PERMITIDOS)
    for n in _numeros(texto_dados):
        aceitos |= {_canonico(n), _canonico(round(n)), _canonico(round(n, 1))}
    return aceitos


def _nomes_proprios(texto: str) -> list[str]:
    """Palavras com maiúscula no meio da frase (possíveis nomes, marcas ou lugares)."""
    nomes = []
    for frase in re.split(r"[.!?:\n]+", texto):
        palavras = re.findall(r"[A-Za-zÀ-ÿ][\wÀ-ÿ'-]*", frase)
        nomes += [p for p in palavras[1:] if p[0].isupper() and len(p) > 2]
    return nomes


def resposta_confiavel(resposta: str, texto_dados: str, pergunta: str) -> bool:
    """Falso se a resposta trouxer número ou nome que não está nos dados nem na pergunta."""
    base = f"{texto_dados} {pergunta} {PROMPT_SISTEMA}"
    aceitos = _numeros_aceitos(base)
    if any(_canonico(n) not in aceitos for n in _numeros(resposta)):
        return False
    base_sem_acento = _sem_acento(base)
    permitidos = {_sem_acento(n) for n in NOMES_PERMITIDOS}
    for nome in _nomes_proprios(resposta):
        limpo = _sem_acento(nome)
        if limpo not in permitidos and limpo not in base_sem_acento:
            return False
    return True


def finalizar(texto: str) -> str:
    """Garante uma única linha do técnico, no fim."""
    corpo = texto.replace(LINHA_TECNICO, "").strip()
    return f"{corpo}\n\n{LINHA_TECNICO}" if corpo else LINHA_TECNICO


def resposta_segura() -> str:
    return finalizar(RESPOSTA_SEGURANCA)


# ---------- Gemini ----------

def chamar_gemini(chave: str, pergunta: str, texto_dados: str) -> str | None:
    """Devolve o texto do Gemini, ou None em qualquer erro ou demora."""
    corpo = {
        "system_instruction": {"parts": [{"text": PROMPT_SISTEMA}]},
        "contents": [{"role": "user", "parts": [{"text": f"DADOS:\n{texto_dados}\n\nPERGUNTA DO AGRICULTOR:\n{pergunta}"}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1024},
    }
    try:
        with httpx.Client(timeout=TEMPO_LIMITE_SEGUNDOS, transport=TRANSPORTE_HTTP) as cliente:
            resposta = cliente.post(
                GEMINI_URL.format(modelo=MODELO_GEMINI),
                headers={"x-goog-api-key": chave},
                json=corpo,
            )
            resposta.raise_for_status()
            partes = resposta.json()["candidates"][0]["content"]["parts"]
            texto = "".join(p.get("text", "") for p in partes).strip()
            return texto or None
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        return None


TENTATIVAS = 2  # o Gemini varia a resposta; uma segunda tentativa costuma passar


def responder(pergunta: str, dados: dict, chave: str) -> str:
    texto_dados = json.dumps(dados, ensure_ascii=False)
    for _ in range(TENTATIVAS):
        texto = chamar_gemini(chave, pergunta, texto_dados)
        if not texto or "nao tenho essa informacao" in _sem_acento(texto):
            continue
        if resposta_confiavel(texto.replace(LINHA_TECNICO, ""), texto_dados, pergunta):
            return finalizar(texto)
    return resposta_segura()


@router.post("/chat", summary="Pergunta ao assistente (responde só com os dados do app)")
def rota_chat(entrada: PerguntaChat) -> dict:
    chave = config.obter("GEMINI_API_KEY")
    if not chave:
        raise HTTPException(status_code=503, detail=MENSAGEM_SEM_CHAVE)
    pergunta = entrada.pergunta.strip()
    if not pergunta:
        raise HTTPException(status_code=422, detail="Escreva a sua pergunta.")
    dados = juntar_dados(pergunta, entrada.lat, entrada.lon, entrada.produto)
    return {
        "resposta": responder(pergunta, dados, chave),
        "fontes": sorted(dados),
        "aviso": AVISO_CHAT,
    }
