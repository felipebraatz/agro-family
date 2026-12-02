# Agro Family

Informacao de grande produtor, de graca, no bolso do agricultor familiar.

App mobile first (acessivel pelo navegador do celular e do computador) feito para o desafio final da trilha de IA e Dados, pelo metodo CBL.

**Documentacao completa** (Big Idea, Essential Questions, Challenge, APIs, decisoes e roteiro do pitch): Google Docs compartilhado com o grupo e o professor. Ela e atualizada a cada mudanca.

## Como rodar

Na pasta do projeto, no PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Depois abra:

- http://127.0.0.1:8000 (pagina inicial)
- http://127.0.0.1:8000/docs (APIs do app)

## Como testar

```powershell
pytest
```

## Estrutura

```
app/
  main.py          ponto de entrada do FastAPI
  static/          paginas mobile first (HTML, CSS, JS)
tests/             testes automatizados
requirements.txt   dependencias
```

## Chaves e segredos

As chaves do Gemini e do Telegram ficam no arquivo `.env`, que nunca vai para o repositorio (esta no `.gitignore`).
