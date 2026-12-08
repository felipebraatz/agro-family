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
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

Depois abra http://127.0.0.1:8000. A primeira tela é o login: entre ou crie uma conta (a cidade é escolhida no cadastro). Quem não quer conta toca em **Continuar sem conta** e escolhe a cidade.

## Telas

- `/`: login e cadastro
- `/cidade`: escolha da cidade sem conta
- `/menu`: entrada das telas do app
- `/chat`: assistente (Gemini, só com os dados do app)
- `/tempo-e-solo`: previsão de 7 dias e solo da região
- `/vender`: canais de venda, documentos e calculadora de preço
- `/alertas`: alertas do tempo pelo Telegram
- `/conta`: cidade, culturas, senha e exclusão da conta

## Contas e alertas

A conta tem usuário, senha (mínimo de 8 caracteres) e cidade. A sessão dura 14 dias e fica em um cookie. A senha é guardada só como hash.

Os alertas funcionam com e sem conta. Sem login, ficam ligados ao celular. Com login, ficam ligados à conta: trocar a cidade e excluir a conta valem para eles também. O fluxo fica no n8n, documentado em [n8n/README.md](n8n/README.md).

## Chaves e configuração

Copie `.env.example` para `.env` e preencha:

- `GEMINI_API_KEY`: chave do Gemini para o chat. Sem ela, o chat responde que não está disponível.
- `N8N_ALERTAS_URL`, `N8N_ATUALIZAR_CIDADE_URL` e `N8N_DESVINCULAR_CONTA_URL`: webhooks do n8n para os alertas e para as contas.
- `COOKIE_SEGURO=1`: use só em produção, com HTTPS. Sem ele, o cookie de sessão não é marcado como `Secure`.

O `.env` nunca vai para o repositório (está no `.gitignore`).

## Análise exploratória do clima (EDA)

```powershell
pip install -r requirements-eda.txt
```

Os dados de Cuiabá já estão em `dados/brutos/historico_cuiaba.csv`. Depois abra `notebooks/eda_clima.ipynb` e rode tudo.

## Estrutura

```
app/
  main.py            ponto de entrada do FastAPI e rotas das páginas
  config.py          leitura do .env
  clima.py           previsão de 7 dias e busca de cidade (Open-Meteo)
  solo.py            solo do ponto escolhido (SoilGrids)
  precos.py          preços de atacado das Ceasas (Conab) e calculadora
  alertas.py         gatilhos de chuva forte, geada e vento
  config_alertas.py  pedido de alertas ao n8n (vínculo com o Telegram)
  conta.py           contas, sessão, cidade e culturas (SQLite)
  chatbot.py         chat com o Gemini, só com dados do app
  ferramentas.py     dados que o chatbot pode usar
  static/            páginas mobile first
n8n/                 workflows: vínculo do Telegram, alertas diários, cidade da conta e desligar conta
notebooks/           EDA do clima
dados/               planilhas brutas e limpas; o banco de contas (dados/agro.sqlite3) fica fora do git
```
