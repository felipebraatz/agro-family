"""Chatbot do Agro Family (Gemini).

Rota:
    POST /api/chat   {"pergunta": "...", "lat": -15.6, "lon": -56.1, "produto": "tomate"}

Como funciona:
    1. junta os dados do app (clima, solo, preço e guia de venda);
    2. manda a pergunta e os dados para o Gemini, com regras rígidas;
    3. confere a resposta: número ou nome que não está nos dados -> resposta de segurança;
    4. quando o assunto é plantio, solo, colheita ou aplicação, termina com a recomendação de procurar um técnico.
Cumprimentos e agradecimentos ("oi", "valeu") são respondidos direto, sem chamar o Gemini.
O navegador manda as últimas mensagens da conversa (campo "historico") para o assistente entender
perguntas curtas como "e amanhã?". Nenhuma pergunta ou resposta é salva no servidor.
"""

import json
import logging
import re
import time
import unicodedata
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app import config
from app.conta import _conferir_origem
from app.ferramentas import (
    GUIA_VENDA,
    ferramenta_clima,
    ferramenta_preco,
    ferramenta_solo,
    produtos_na_pergunta,
)
from app.precos import PrecosIndisponiveis, listar_produtos

# Flash-Lite é a linha mais rápida e barata do Gemini (menos tokens por resposta).
# Pode ser trocado sem mexer no código: GEMINI_MODELO=... no .env.
MODELO_PADRAO = "gemini-3.5-flash-lite"
MODELO_GEMINI = config.obter("GEMINI_MODELO") or MODELO_PADRAO
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
TEMPO_LIMITE_SEGUNDOS = 20
# Gemini 3.x raciocina antes de responder, e esses tokens saem do maxOutputTokens.
# Com raciocínio livre e limite baixo, a resposta chegava vazia (só raciocínio).
# Pouco raciocínio basta: a resposta é curta e só usa os dados enviados.
RACIOCINIO = (config.obter("GEMINI_RACIOCINIO") or "LOW").upper()
MAX_TOKENS_SAIDA = 2048

LINHA_TECNICO = "Procure um técnico antes de plantar, colher ou aplicar qualquer produto."
O_QUE_SEI = (
    "Posso dizer como vai ficar o tempo e a chuva da semana, se tem risco de geada, como está o solo da sua região, "
    "o preço dos produtos na Ceasa e como vender para a prefeitura."
)
RESPOSTA_SEGURANCA = f"Não tenho essa informação. {O_QUE_SEI} Para outros assuntos, procure um técnico ou a Emater."
MENSAGEM_SEM_CHAVE = "O chat ainda não está disponível neste momento."
MENSAGEM_COTA = "O limite de uso do chat acabou por hoje. Tente de novo amanhã."
MENSAGEM_CHAVE_RECUSADA = "O chat está fora do ar: a chave do Gemini foi recusada. Avise quem cuida do app."
MENSAGEM_MODELO = "O chat está fora do ar: o modelo do Gemini não foi encontrado. Avise quem cuida do app."

log = logging.getLogger("agro_family.chat")
AVISO_CHAT = "As respostas são uma estimativa feita com os dados do app. Não substituem a análise de laboratório nem o técnico."

PROMPT_SISTEMA = """Você é o assistente do Agro Family, um app para o agricultor familiar brasileiro.
Você sabe falar sobre: o tempo e a chuva da semana, risco de geada, frio e calor, o solo da região,
o preço dos produtos na Ceasa e como vender (por exemplo, para a prefeitura e a merenda escolar).
Regras obrigatórias:
1. Conversa (cumprimento, agradecimento, "tudo bem?", "o que você faz?", "quem é você?"): responda com simpatia,
    em 1 ou 2 frases, sem números, e diga em que você pode ajudar, com um exemplo de pergunta.
2. Perguntas sobre tempo, solo, preço ou venda: responda só com os dados da seção DADOS. Não use outro conhecimento.
    Se a resposta não estiver nos dados, responda exatamente: "Não tenho essa informação."
3. Não invente números, nomes de produtos, marcas, doses ou datas.
4. Escreva em português do Brasil, simples, para quem não estudou agronomia. Frases curtas, de ação. No máximo 5 frases.
5. Não use markdown, listas ou emojis.
6. Preço da Ceasa é de atacado: deixe claro que não é o que o produtor recebe.
7. Escreva os números com algarismos (14 °C, 8,6 mm), nunca por extenso.
    Preços sempre com "R$" na frente (R$ 5,00 por kg), nunca só o número.
    Chuva: logo depois de cada valor em mm, coloque entre parênteses a intensidade: (baixa) até 5 mm, (média) de 5 a 20 mm, (alta) acima de 20 mm. Ex.: "domingo, 6/12, com 18,1 mm (média)".
8. Fale dos dias pelo nome do campo "dia" (ex.: "sexta-feira, 4/12"), nunca no formato 2026-12-04.
9. Frio ou calor: responda com as temperaturas mínima e máxima da seção "temperaturas" e diga em que dia.
10. "Vale plantar agora?" ou parecido: diga como estão a chuva da semana, o risco de geada e o solo, usando os dados.
    Não indique cultura, dose nem data de plantio; diga que a decisão deve ser feita com o técnico.
11. Preço sem dizer o produto: liste os produtos de "produtos_com_preco" e peça para escrever o nome do produto.
12. As mensagens anteriores da conversa servem para entender perguntas curtas como "e amanhã?" ou "e o tomate?".
    Os números e fatos da resposta continuam vindo só da seção DADOS.
13. Não termine com recomendação de procurar técnico: o app coloca esse aviso quando precisa.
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


class ErroGemini(Exception):
    """Erro que não adianta tentar de novo (cota, chave ou modelo). Vira 503 com mensagem clara."""

router = APIRouter(prefix="/api", tags=["chat"], dependencies=[Depends(_conferir_origem)])


MAX_HISTORICO = 6  # últimas mensagens da conversa enviadas ao Gemini (3 perguntas e 3 respostas)
MAX_TEXTO_HISTORICO = 800  # corta mensagens longas para não gastar tokens


class MensagemAnterior(BaseModel):
    """Mensagem já trocada na conversa. Vem do navegador a cada pedido; o servidor não guarda nada."""
    papel: Literal["pessoa", "app"]
    texto: str = Field(..., max_length=2000)


class PerguntaChat(BaseModel):
    pergunta: str = Field(..., min_length=1, max_length=1000)
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    produto: str | None = Field(None, max_length=60)
    historico: list[MensagemAnterior] = Field(default_factory=list, max_length=20)


# ---------- dados ----------

def juntar_dados(pergunta: str, lat: float | None, lon: float | None, produto: str | None, contexto: str = "") -> dict:
    """Chama as ferramentas disponíveis. Uma ferramenta que falha fica de fora, sem quebrar o chat.

    `contexto` são as perguntas anteriores da conversa: em "e semana que vem?" depois de
    "quanto vale o tomate?", o preço do tomate continua nos dados.
    """
    dados: dict = {"venda": GUIA_VENDA}
    if lat is not None and lon is not None:
        for nome, ferramenta in (("clima", ferramenta_clima), ("solo", ferramenta_solo)):
            try:
                dados[nome] = ferramenta(lat, lon)
            except Exception:  # noqa: BLE001 - qualquer falha externa só tira o dado
                pass
    produtos = produtos_na_pergunta(pergunta)
    for item in produtos_na_pergunta(contexto) if contexto else []:
        if item not in produtos:
            produtos.append(item)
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
    """Falso se a resposta trouxer número ou nome que não está nos dados nem na pergunta.

    O prompt de sistema não entra na base: os números dele (5, 20, 50...) são exemplos de regra,
    não dados, e aceitá-los deixaria passar números inventados.
    """
    base = f"{texto_dados} {pergunta}"
    aceitos = _numeros_aceitos(base)
    for n in _numeros(resposta):
        if _canonico(n) not in aceitos:
            log.warning("Resposta recusada: número %s não está nos dados", _canonico(n))
            return False
    base_sem_acento = _sem_acento(base)
    permitidos = {_sem_acento(n) for n in NOMES_PERMITIDOS}
    for nome in _nomes_proprios(resposta):
        limpo = _sem_acento(nome)
        if limpo not in permitidos and limpo not in base_sem_acento:
            log.warning("Resposta recusada: nome %r não está nos dados", nome)
            return False
    return True


# Assuntos em que a decisão é do técnico: só nesses a resposta termina com LINHA_TECNICO.
_PEDE_TECNICO = re.compile(
    r"plant|semea|semente|muda|colh|aplic|adub|calcar|calag|\bph\b|solo|terra|veneno|agrotox|defensiv|"
    r"praga|doenc|fung|inset|irrig|\brega|lavoura|cultiv|\bdose|ureia|herbicid"
)


def pede_tecnico(*textos: str) -> bool:
    return any(_PEDE_TECNICO.search(_sem_acento(t)) for t in textos if t)


def finalizar(texto: str, com_tecnico: bool) -> str:
    """Tira a linha do técnico que o modelo tenha escrito e, se o assunto pede, põe uma única, no fim."""
    corpo = texto.replace(LINHA_TECNICO, "").strip()
    if not com_tecnico:
        return corpo
    return f"{corpo}\n\n{LINHA_TECNICO}" if corpo else LINHA_TECNICO


def resposta_segura(com_tecnico: bool) -> str:
    return finalizar(RESPOSTA_SEGURANCA, com_tecnico)


# ---------- conversa simples (sem Gemini) ----------

_PALAVRAS_SAUDACAO = {
    "oi", "oii", "oiii", "ola", "opa", "eai", "e", "ai", "bom", "boa", "dia", "tarde", "noite", "tudo", "td",
    "bem", "beleza", "blz", "como", "vai", "voce", "vc", "esta", "ta", "salve", "hey", "amigo", "amiga",
    "assistente", "pessoal", "ei",
}
_PALAVRAS_AGRADECIMENTO = {"obrigado", "obrigada", "obg", "brigado", "brigada", "valeu", "vlw", "agradeco", "muito", "mto"}
_PALAVRAS_DESPEDIDA = {"tchau", "flw", "falou"}


def resposta_de_conversa(pergunta: str) -> str | None:
    """Responde cumprimento, agradecimento e despedida sem chamar o Gemini (rápido e sem gastar cota).

    Só entra quando a mensagem inteira é conversa ("oi", "bom dia, tudo bem?", "valeu").
    Se tiver qualquer outra palavra ("oi, vai chover?"), devolve None e a pergunta segue para o Gemini.
    """
    texto = " " + " ".join(re.sub(r"[^a-z ]", " ", _sem_acento(pergunta)).split()) + " "
    texto = texto.replace(" ate logo ", " tchau ").replace(" ate mais ", " tchau ")
    palavras = texto.split()
    if not palavras or len(palavras) > 6:
        return None
    vocabulario = _PALAVRAS_SAUDACAO | _PALAVRAS_AGRADECIMENTO | _PALAVRAS_DESPEDIDA
    if any(p not in vocabulario for p in palavras):
        return None
    conjunto = set(palavras)
    if conjunto & (_PALAVRAS_AGRADECIMENTO - {"muito", "mto"}):
        return "De nada! Se tiver outra dúvida sobre o tempo, o solo, os preços ou a venda, é só perguntar."
    if conjunto & _PALAVRAS_DESPEDIDA:
        return "Até logo! Quando precisar, é só voltar aqui."
    texto = " ".join(palavras)
    cumprimento = next(
        (c for c in ("Bom dia", "Boa tarde", "Boa noite") if _sem_acento(c) in texto),
        "Olá",
    )
    tudo_bem = "Tudo bem por aqui! " if "tudo" in conjunto or "como vai" in texto else ""
    return f"{cumprimento}! {tudo_bem}Sou o assistente do Agro Family. {O_QUE_SEI} Por exemplo: Vai chover essa semana?"


# ---------- Gemini ----------

def montar_conversa(historico: list[MensagemAnterior], pergunta: str, texto_dados: str) -> list[dict]:
    """Monta `contents` do Gemini: as últimas mensagens e, no fim, os DADOS com a pergunta atual.

    O Gemini espera a conversa começando pelo usuário e alternando os papéis; mensagens seguidas
    do mesmo papel são juntadas. A linha do técnico sai das respostas antigas para o modelo não copiá-la.
    """
    conversa: list[dict] = []
    for msg in historico[-MAX_HISTORICO:]:
        papel = "user" if msg.papel == "pessoa" else "model"
        texto = msg.texto.replace(LINHA_TECNICO, "").strip()[:MAX_TEXTO_HISTORICO]
        if not texto or (not conversa and papel == "model"):
            continue
        if conversa and conversa[-1]["role"] == papel:
            conversa[-1]["parts"][0]["text"] += f"\n{texto}"
        else:
            conversa.append({"role": papel, "parts": [{"text": texto}]})
    if conversa and conversa[-1]["role"] == "user":
        conversa.pop()  # pergunta sem resposta (deu erro): a pergunta atual entra no lugar dela
    atual = f"DADOS:\n{texto_dados}\n\nPERGUNTA DO AGRICULTOR:\n{pergunta}"
    conversa.append({"role": "user", "parts": [{"text": atual}]})
    return conversa


def chamar_gemini(chave: str, conversa: list[dict], prazo: float) -> str | None:
    """Devolve o texto do Gemini, ou None em qualquer erro ou demora.

    `prazo` é o instante limite (time.monotonic) para o conjunto de chamadas. Cada pedido recebe
    só o tempo que sobrou, para que as repetições não estourem o limite total.
    """
    corpo = {
        "system_instruction": {"parts": [{"text": PROMPT_SISTEMA}]},
        "contents": conversa,
        "generationConfig": {
            "temperature": 0.2,  # ignorado a partir do Gemini 3.6 Flash; vale para modelos antigos
            "maxOutputTokens": MAX_TOKENS_SAIDA,
            "thinkingConfig": {"thinkingLevel": RACIOCINIO},
        },
    }
    def pedir() -> httpx.Response:
        restante = prazo - time.monotonic()
        if restante <= 0:
            raise httpx.ReadTimeout("tempo total do chat esgotado")
        return cliente.post(
            GEMINI_URL.format(modelo=MODELO_GEMINI),
            headers={"x-goog-api-key": chave},
            json=corpo,
            timeout=restante,
        )

    try:
        with httpx.Client(timeout=TEMPO_LIMITE_SEGUNDOS, transport=TRANSPORTE_HTTP) as cliente:
            resposta = pedir()
            if resposta.status_code == 400 and "THINKING" in resposta.text.upper():
                # Modelo que não aceita o nível de raciocínio pedido: tenta de novo sem ele.
                log.warning("Gemini recusou thinkingConfig; repetindo sem ele: %s", resposta.text[:300])
                corpo["generationConfig"].pop("thinkingConfig", None)
                resposta = pedir()
            if resposta.status_code == 429:
                raise ErroGemini(MENSAGEM_COTA)
            if resposta.status_code in (400, 401, 403) and _erro_de_chave(resposta):
                log.error("Gemini recusou a chave: %s", resposta.text[:300])
                raise ErroGemini(MENSAGEM_CHAVE_RECUSADA)
            if resposta.status_code == 404:
                log.error("Modelo %s não encontrado no Gemini: %s", MODELO_GEMINI, resposta.text[:300])
                raise ErroGemini(MENSAGEM_MODELO)
            if resposta.status_code >= 400:
                log.warning("Gemini respondeu %s: %s", resposta.status_code, resposta.text[:300])
            resposta.raise_for_status()
            json_resposta = resposta.json()
            candidato = json_resposta["candidates"][0]
            partes = (candidato.get("content") or {}).get("parts") or []
            # Partes com "thought": true são o raciocínio do modelo, não a resposta.
            texto = "".join(p.get("text", "") for p in partes if not p.get("thought")).strip()
            if not texto:
                log.warning("Gemini não devolveu texto (finishReason=%s)", candidato.get("finishReason"))
            return texto or None
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError) as erro:
        log.warning("Falha ao chamar o Gemini: %r", erro)
        return None


def _erro_de_chave(resposta: httpx.Response) -> bool:
    texto = resposta.text.upper()
    return resposta.status_code in (401, 403) or "API_KEY" in texto or "API KEY" in texto


TENTATIVAS = 2  # o Gemini varia a resposta; uma segunda tentativa costuma passar


def responder(pergunta: str, dados: dict, chave: str, historico: list[MensagemAnterior] | None = None) -> str:
    historico = historico or []
    texto_dados = json.dumps(dados, ensure_ascii=False)
    conversa = montar_conversa(historico, pergunta, texto_dados)
    # Números da conversa anterior também valem (ex.: o agricultor repete "18 mm" que o app disse antes).
    texto_conversa = " ".join(m.texto for m in historico[-MAX_HISTORICO:])
    ultima_pessoa = next((m.texto for m in reversed(historico) if m.papel == "pessoa"), "")
    # "E amanhã?" depois de "vale plantar?" continua sendo assunto de técnico.
    com_tecnico = pede_tecnico(pergunta, ultima_pessoa)
    # Orçamento único para todas as tentativas e repetições: o agricultor não espera mais que TEMPO_LIMITE.
    prazo = time.monotonic() + TEMPO_LIMITE_SEGUNDOS
    for _ in range(TENTATIVAS):
        texto = chamar_gemini(chave, conversa, prazo)
        if not texto:
            continue  # vazio ou erro: vale tentar de novo
        if "nao tenho essa informacao" in _sem_acento(texto):
            break  # resposta honesta do modelo: não repete, vai direto para a segurança
        if resposta_confiavel(texto.replace(LINHA_TECNICO, ""), texto_dados, f"{pergunta} {texto_conversa}"):
            return finalizar(texto, com_tecnico)
        if time.monotonic() >= prazo:
            break
    return resposta_segura(com_tecnico)


# Perguntas que precisam da cidade escolhida (clima e solo). Sem cidade, responde-se direto, sem gastar o Gemini.
_PRECISA_DE_CIDADE = re.compile(r"chuv|chov|frio|calor|geada|tempo|vento|solo|terra|plant|temperatur|\bph\b|lavoura|colh|rega")
MENSAGEM_SEM_CIDADE = "Escolha a sua cidade no app para eu ver o tempo e o solo da sua região."


@router.post("/chat", summary="Pergunta ao assistente (responde só com os dados do app)")
def rota_chat(entrada: PerguntaChat) -> dict:
    chave = config.obter("GEMINI_API_KEY")
    if not chave:
        raise HTTPException(status_code=503, detail=MENSAGEM_SEM_CHAVE)
    pergunta = entrada.pergunta.strip()
    if not pergunta:
        raise HTTPException(status_code=422, detail="Escreva a sua pergunta.")
    conversa_simples = resposta_de_conversa(pergunta)
    if conversa_simples:
        return {"resposta": conversa_simples, "fontes": [], "aviso": AVISO_CHAT}
    if entrada.lat is None and _PRECISA_DE_CIDADE.search(_sem_acento(pergunta)):
        return {"resposta": MENSAGEM_SEM_CIDADE, "fontes": [], "aviso": AVISO_CHAT}
    historico = entrada.historico[-MAX_HISTORICO:]
    contexto = " ".join(m.texto for m in historico if m.papel == "pessoa")
    dados = juntar_dados(pergunta, entrada.lat, entrada.lon, entrada.produto, contexto)
    try:
        texto = responder(pergunta, dados, chave, historico)
    except ErroGemini as erro:
        raise HTTPException(status_code=503, detail=str(erro)) from erro
    return {
        "resposta": texto,
        "fontes": sorted(dados),
        "aviso": AVISO_CHAT,
    }
