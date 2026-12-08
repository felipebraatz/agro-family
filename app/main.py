"""Ponto de entrada do app Agro Family (FastAPI).

Rodar localmente:
    uvicorn app.main:app --reload
Depois abrir http://127.0.0.1:8000
A página de documentação das APIs (/docs) fica desligada: o app é público.
"""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.chatbot import router as chat_router
from app.clima import router as clima_router
from app.conta import router as conta_router
from app.config_alertas import router as alertas_router
from app.precos import router as precos_router
from app.solo import router as solo_router

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="Agro Family",
    description="Informacao de grande produtor, de graca, no bolso do agricultor familiar.",
    version="0.1.0",
    # Sem /docs, /redoc e /openapi.json: não expõe a lista das APIs para quem acessa o site.
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.exception_handler(RequestValidationError)
def corpo_invalido(request: Request, erro: RequestValidationError) -> JSONResponse:
    """Não devolve o valor enviado (pode ser a senha) nem a mensagem em inglês."""
    return JSONResponse(status_code=400, content={"detail": "Confira os dados enviados e tente de novo."})


app.include_router(clima_router)
app.include_router(precos_router)
app.include_router(solo_router)
app.include_router(chat_router)
app.include_router(conta_router)
app.include_router(alertas_router)
# Imagens do site (logo): tudo que estiver em static/imagens fica em /imagens/...
app.mount("/imagens", StaticFiles(directory=STATIC_DIR / "imagens"), name="imagens")
# Arquivos de fonte pedidos pelo estilo.css.
app.mount("/fontes", StaticFiles(directory=STATIC_DIR / "fontes"), name="fontes")


@app.get("/", include_in_schema=False)
def pagina_inicial() -> FileResponse:
    """Primeira tela: entrar na conta ou criar uma (com a cidade)."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/cidade", include_in_schema=False)
def pagina_cidade() -> FileResponse:
    """Escolher a cidade sem conta: ela fica salva só neste celular."""
    return FileResponse(STATIC_DIR / "escolher-cidade.html")


@app.get("/menu", include_in_schema=False)
def pagina_menu() -> FileResponse:
    """Menu com as telas do app."""
    return FileResponse(STATIC_DIR / "menu.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> Response:
    icone = STATIC_DIR / "imagens" / "logo-icone.png"
    if not icone.exists():
        return Response(status_code=204)
    return FileResponse(icone, media_type="image/png")


@app.get("/estilo.css", include_in_schema=False)
def estilo() -> FileResponse:
    """CSS compartilhado pelas telas."""
    return FileResponse(STATIC_DIR / "estilo.css", media_type="text/css")


@app.get("/cidade.js", include_in_schema=False)
def script_cidade() -> FileResponse:
    """Campo de cidade com sugestões, usado pelas telas."""
    return FileResponse(STATIC_DIR / "cidade.js", media_type="text/javascript")


@app.get("/efeitos.js", include_in_schema=False)
def script_efeitos() -> FileResponse:
    """Efeitos de toque compartilhados pelas telas."""
    return FileResponse(STATIC_DIR / "efeitos.js", media_type="text/javascript")


@app.get("/acessibilidade.js", include_in_schema=False)
def script_acessibilidade() -> FileResponse:
    """Botão de acessibilidade (animações, texto e contraste) presente em todas as telas."""
    return FileResponse(STATIC_DIR / "acessibilidade.js", media_type="text/javascript")


@app.get("/tempo-e-solo", include_in_schema=False)
def pagina_tempo_e_solo() -> FileResponse:
    """Tela que junta a previsão da semana e o solo da região."""
    return FileResponse(STATIC_DIR / "tempo-e-solo.html")


@app.get("/chat", include_in_schema=False)
def pagina_chat() -> FileResponse:
    """Tela do chat com o assistente."""
    return FileResponse(STATIC_DIR / "chat.html")


@app.get("/vender", include_in_schema=False)
def pagina_vender() -> FileResponse:
    """Tela de comercialização: canais de venda, documentos e calculadora."""
    return FileResponse(STATIC_DIR / "vender.html")


@app.get("/conta", include_in_schema=False)
def pagina_conta() -> FileResponse:
    """Tela Minha conta: entrar, cadastro, cidade e culturas."""
    return FileResponse(STATIC_DIR / "conta.html")


@app.get("/conta.js", include_in_schema=False)
def script_conta() -> FileResponse:
    """Script da tela Minha conta."""
    return FileResponse(STATIC_DIR / "conta.js", media_type="text/javascript")


@app.get("/alertas", include_in_schema=False)
def pagina_alertas() -> FileResponse:
    """Tela para escolher os alertas do tempo e conectar o Telegram."""
    return FileResponse(STATIC_DIR / "alertas.html")


@app.get("/health", summary="Verifica se o app esta no ar")
def health() -> dict[str, str]:
    """Usado pelos testes e para conferir se o servidor subiu."""
    return {"status": "ok", "app": "Agro Family", "versao": app.version}
