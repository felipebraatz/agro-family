"""Ponto de entrada do app Agro Family (FastAPI).

Rodar localmente:
    uvicorn app.main:app --reload
Depois abrir http://127.0.0.1:8000 e http://127.0.0.1:8000/docs
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="Agro Family",
    description="Informacao de grande produtor, de graca, no bolso do agricultor familiar.",
    version="0.1.0",
)


@app.get("/", include_in_schema=False)
def pagina_inicial() -> FileResponse:
    """Entrega a pagina inicial mobile first."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health", summary="Verifica se o app esta no ar")
def health() -> dict[str, str]:
    """Usado pelos testes e para conferir se o servidor subiu."""
    return {"status": "ok", "app": "Agro Family", "versao": app.version}
