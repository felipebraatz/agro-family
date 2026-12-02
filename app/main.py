"""Ponto de entrada do app Agro Family (FastAPI).

Rodar localmente:
    uvicorn app.main:app --reload
Depois abrir http://127.0.0.1:8000 e http://127.0.0.1:8000/docs
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.clima import router as clima_router

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="Agro Family",
    description="Informacao de grande produtor, de graca, no bolso do agricultor familiar.",
    version="0.1.0",
)
app.include_router(clima_router)


@app.get("/", include_in_schema=False)
def pagina_inicial() -> FileResponse:
    """Entrega a pagina inicial mobile first."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/clima", include_in_schema=False)
def pagina_clima() -> FileResponse:
    """Tela de previsao do tempo dos proximos 7 dias."""
    return FileResponse(STATIC_DIR / "clima.html")


@app.get("/health", summary="Verifica se o app esta no ar")
def health() -> dict[str, str]:
    """Usado pelos testes e para conferir se o servidor subiu."""
    return {"status": "ok", "app": "Agro Family", "versao": app.version}
