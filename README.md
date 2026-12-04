# Agro Family

Informação de grande produtor, de graça, no bolso do agricultor familiar.

App mobile first (acessível pelo navegador do celular e do computador) feito para o desafio final da trilha de IA e Dados, pelo método CBL.

**Documentação completa** (Big Idea, Essential Questions, Challenge, APIs, decisões e roteiro do pitch): Google Docs compartilhado com o grupo e o professor. Ela é atualizada a cada mudança.

## Como rodar

Na pasta do projeto, no PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Depois abra:

- http://127.0.0.1:8000 (escolha da cidade e, depois, o menu com chat, tempo e solo e venda)

## Como testar

```powershell
pytest
```

Os testes não usam internet: todas as chamadas externas são simuladas.

## Análise exploratória do clima (EDA)

```powershell
pip install -r requirements-eda.txt
python -m scripts.baixar_historico --lat -15.60 --lon -56.10 --cidade cuiaba
```

Depois abra `notebooks/eda_clima.ipynb` e rode tudo.

## Estrutura

```
app/
  main.py          ponto de entrada do FastAPI e rotas das páginas
  clima.py         previsão de 7 dias e busca de cidade (Open-Meteo)
  solo.py          solo do ponto escolhido (SoilGrids)
  precos.py        preços de atacado das Ceasas (Conab) e calculadora
  alertas.py       gatilhos de chuva forte, geada e vento
  telegram.py      envio pelo Telegram (não usado no MVP)
  chatbot.py       chat com o Gemini, só com dados do app
  ferramentas.py   dados que o chatbot pode usar
  static/          páginas mobile first (escolha da cidade, menu, chat, tempo e solo, vender)
docs/              padrão de interface e registro de mudanças das telas
scripts/           limpeza de preços, alertas e download do histórico
notebooks/         EDA do clima
dados/             planilhas brutas e limpas
tests/             testes automatizados
```

## Interface

Antes de criar ou mudar uma tela, leia o [padrão de interface](docs/PADRAO-DE-INTERFACE.md). O que mudou nas telas fica em [docs/MUDANCAS-INTERFACE.md](docs/MUDANCAS-INTERFACE.md).

## Chaves e segredos

As chaves do Gemini e do Telegram ficam no arquivo `.env`, que nunca vai para o repositório (está no `.gitignore`).
Para começar, copie `.env.example` para `.env` e preencha a `GEMINI_API_KEY` (crie em https://aistudio.google.com/apikey). Sem ela o chat responde "O chat ainda não está disponível neste momento."
