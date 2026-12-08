# Automações do n8n

Dois workflows ligados à tela **Alertas** do app (`/alertas`).

## Vínculo sem login (`vinculo-sem-login.workflow.json`)

1. O app envia cidade, coordenadas e tipos de alerta para `POST /webhook/iniciar-vinculo`.
2. O workflow cria o perfil (ou atualiza), gera um token de 24 horas de uso único e devolve o link `t.me/AgroFamilyAlertasBot?start=TOKEN`.
3. O produtor toca em **Iniciar** no bot. O workflow liga o chat do Telegram ao perfil e confirma.
4. `/parar` desliga o perfil.

O `perfil_id` é gerado no celular e guardado no navegador. Não há nome, telefone nem senha.

## Alertas diários (`alertas-diarios.workflow.json`)

Todo dia às 7h (horário de Brasília):

1. Lê os perfis com `vinculo_ativo = true`.
2. Consulta a previsão de 7 dias no Open-Meteo para cada cidade.
3. Envia pelo Telegram os alertas escolhidos. Os limites são 50 mm de chuva, 3 °C de mínima e 60 km/h de rajada, os mesmos de `app/alertas.py`.

Se mudar os limites ou os textos em `app/alertas.py`, mude também o nó **Montar alertas**.

## Alertas ligados à conta

Quando a pessoa está logada no app, o pedido de `/api/alertas/config` leva `conta_ref`: um identificador da conta (sha256, não é o id do banco). O vínculo grava esse valor na coluna `conta_ref` da Data Table `perfis`. Dois webhooks mantêm esses perfis em dia:

- `POST /webhook/atualizar-cidade` (`atualizar-cidade.workflow.json`): quando a cidade muda na conta, atualiza cidade, estado e coordenadas dos perfis com aquele `conta_ref`. Não gera token nem mexe no Telegram. Variável no `.env`: `N8N_ATUALIZAR_CIDADE_URL`.
- `POST /webhook/desvincular-conta` (`desvincular-conta.workflow.json`): quando a conta é excluída, marca `vinculo_ativo = false` nos perfis com aquele `conta_ref`. Variável no `.env`: `N8N_DESVINCULAR_CONTA_URL`.

O app chama os dois em modo best-effort: se o n8n estiver fora, a troca de cidade e a exclusão da conta são salvas do mesmo jeito, e só o log do app registra a falha.

Se a pessoa sair da conta sem apagá-la, o perfil mantém o `conta_ref` que já tinha: o pedido sem login manda `null` e o vínculo não apaga o valor gravado.

## Data Tables

- `vinculo_tokens`: `token`, `perfil_id`, `cidade`, `estado`, `expira_em`, `usado`.
- `perfis`: `perfil_id`, `cidade`, `estado`, `latitude`, `longitude`, `tipos`, `telegram_chat_id`, `telegram_user_id`, `telegram_username`, `data_vinculo`, `data_desvinculo`, `vinculo_ativo`, `conta_ref`.

A coluna `conta_ref` (texto, até 64 caracteres) foi acrescentada à Data Table `perfis`. **Crie essa coluna manualmente no n8n** antes de usar os workflows. Sem ela, o vínculo falha ao gravar o perfil.

`tipos` é uma lista separada por vírgula, por exemplo `chuva_forte,geada`.

## Ao importar em outro n8n

- Crie a credencial **Telegram API** e selecione-a nos nós do Telegram.
- Crie as duas Data Tables com as colunas acima e troque os ids nos nós `[ARMAZENAMENTO]`.
- Coloque a URL do webhook no `.env` do app, em `N8N_ALERTAS_URL`.
- Crie a coluna `conta_ref` na Data Table `perfis`.
- Importe `atualizar-cidade.workflow.json` e `desvincular-conta.workflow.json`, troque o id da Data Table `perfis` se ele mudar, ative os dois e coloque as URLs em `N8N_ATUALIZAR_CIDADE_URL` e `N8N_DESVINCULAR_CONTA_URL`.

## Envios

A confirmação do vínculo e o envio dos alertas estão ligados. Respostas para link inválido e para `/parar` estão desativadas. Para desativar qualquer um, abra o nó e marque **Disable**.
