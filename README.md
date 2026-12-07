# Agro Family

Informação de grande produtor, de graça, no bolso do agricultor familiar.

## Big Idea

Grandes produtores pagam por consultoria, análise e informação de mercado. O agricultor familiar, na maioria das vezes, decide só com a experiência e com o que ouve na vizinhança. Este projeto quer levar a ele, de graça e no celular, a mesma base de informação: o que a terra e o tempo permitem, quanto a produção vale na Ceasa e para quem vender. Assim ele decide com dados, junto com o técnico, e não sozinho.

## Essential Questions

### Por que o solo importa e onde obter dados de graça?

pH, argila, areia e carbono orgânico influenciam o que plantar e o que precisa de correção. Os dados vêm do SoilGrids (ISRIC), gratuito. São uma estimativa regional, não uma análise do terreno.

### Como o clima ajuda a decidir plantio e colheita?

A chuva prevista e as temperaturas máxima e mínima dos próximos 7 dias indicam quando adiar a colheita, regar ou proteger mudas do frio. O histórico de 2015 a 2024 mostra quais meses costumam ser chuvosos ou secos.

## Challenge

- Mostrar o solo e o clima do ponto onde o agricultor está.
- Transformar esses números em orientação prática.
- Ensinar a vender: canais, documentos e preço.

## Guiding Questions

### Como proteger a privacidade na localização?

Sem conta. A cidade é escolhida pelo nome e fica só no celular. O app nunca pede a localização do aparelho. As coordenadas da cidade são arredondadas para 2 casas (cerca de 1 km) e não são guardadas no servidor. Não há cadastro nem coleta de dados pessoais. Com a conta opcional prevista na ideia, a conta guardaria nome, senha e cidade; a senha seria guardada como hash scrypt, um código que não permite ler a senha original.

### Como transformar números em orientação?

Com regras simples: cada limite vira uma frase de ação, por exemplo "solo ácido: converse com o técnico sobre calagem". Toda orientação vem com o aviso para procurar um técnico.

### Quais são os canais de venda e as exigências?

Feiras, venda direta, cooperativas e compras públicas (PAA e PNAE). Para algumas delas costuma ser preciso o CAF (antigo DAP), que se obtém com a Emater ou o sindicato rural. Alguns pontos dependem de conferência: o teto anual do PNAE por CAF, a regra de nota fiscal eletrônica (NF-e), que varia por estado, e a regra do Selo Arte em cada estado.

### Quais são os limites da solução?

- O solo é uma estimativa regional, não uma medida do terreno.
- O preço da Ceasa previsto na ideia seria de atacado, mensal, e cobriria só 10 produtos. Não é o valor que o produtor recebe.
- O chatbot com IA previsto na ideia pode errar.
- Nada substitui a análise de solo em laboratório nem o acompanhamento do técnico.

### Como saber se funciona?

Testando no navegador com cidades conhecidas, conferindo se a tela mostra dados e se as frases batem com os números, e comparando com as fontes oficiais.

App mobile first (acessível pelo navegador do celular e do computador), feito para o desafio final da trilha de IA e Dados, pelo método CBL.

## O app

Primeiro você escolhe a sua cidade. Depois, o menu leva a três telas:

- **Chat:** faça perguntas simples sobre tempo, solo e preços. O chat responde só com os dados do próprio app.
- **Tempo e solo:** previsão dos próximos 7 dias, alertas de chuva forte, geada e vento, e o solo do ponto escolhido.
- **Vender:** preço de atacado das Ceasas e calculadora de venda.

## Como rodar

Na pasta do projeto, no PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Depois abra http://127.0.0.1:8000.

## Chave do chat

Crie um arquivo `.env` na pasta do projeto com a linha `GEMINI_API_KEY=` e a sua chave. A chave é gratuita e pode ser criada em https://aistudio.google.com/apikey. Sem ela, o chat mostra que está indisponível, e as outras telas continuam funcionando.

## Automação (n8n)

Planejada, ainda não ligada ao app. O fluxo de vínculo liga o Telegram de um produtor ao seu perfil, sem login. O envio de alertas diários está preparado, mas o envio ainda está desativado.

![Fluxo de vínculo do Telegram no n8n](docs/imagens/fluxo-vinculo.png)

*Fluxo de vínculo: o app pede o link, o produtor toca no link no Telegram e o perfil recebe o chat.*

## Dados

| Dado | Fonte | Período | Onde fica |
|---|---|---|---|
| Preços de atacado (R$/kg) de 10 produtos em 13 Ceasas | Conab, Boletim Hortigranjeiro (Prohort) | maio de 2021 a outubro de 2026 | `dados/limpos/precos.csv` |
| Planilhas originais dos preços | Conab | junho de 2023, dezembro de 2024, dezembro de 2025, outubro de 2026 e novembro de 2026 | `dados/brutos/` |

Colunas de `precos.csv`: `data` (mês de referência), `ceasa`, `produto`, `unidade` e `preco`.

Regras aplicadas: células sem preço são removidas, meses repetidos entre planilhas são conferidos e preços fora de faixa são descartados. Os avisos que a própria Conab publica nas planilhas também são sinalizados.

## Análise do clima de Cuiabá

Análise exploratória do clima diário de Cuiabá (MT), de 2015 a 2024, com dados do Open-Meteo. O notebook `notebooks/eda_clima.ipynb` responde três perguntas:

1. Quais meses são mais chuvosos e mais secos?
2. Quantos dias de geada por ano? (temperatura mínima abaixo de 3 °C)
3. Quantos dias de chuva forte por ano? (mais de 50 mm em um dia)

Os dados estão em `dados/brutos/historico_cuiaba.csv`. Os dois limites usados são os mesmos dos alertas do app.

Os dados são de um modelo em grade (cerca de 10 km), não de uma estação no terreno. Use as respostas como estimativa e procure um técnico antes de decidir o plantio.
