# Segurança das chaves

O app usa duas chaves:

- `GEMINI_API_KEY`: a chave que faz o chat funcionar.
- `TELEGRAM_TOKEN`: o código do bot do Telegram, para mandar alertas.

Quem tem a chave consegue usar a conta em nome do projeto. Por isso ela não pode vazar.

## O que está protegido

- As chaves são lidas só da variável de ambiente ou do arquivo `.env` (veja `app/config.py`). Elas não estão escritas no código.
- O `.env` está no `.gitignore`, então não entra no Git.
- O histórico do Git foi conferido e não tem nenhuma chave.
- A chave do Gemini vai no cabeçalho da chamada, e não no endereço. Assim ela não aparece em registros de acesso.
- Quando o chat dá erro, a mensagem para a pessoa não mostra a chave.

## O que não está protegido

- **Quem roda o servidor consegue ler a chave.** O servidor precisa da chave em texto para chamar o Gemini. Se a chave fosse guardada criptografada no disco, a senha para abrir essa criptografia teria que ficar no mesmo servidor. Quem tem acesso ao servidor teria as duas coisas. Por isso a criptografia no disco não resolve, e este projeto não usa.
- **Um computador invadido.** Se alguém entrar no servidor, pode ler o `.env`. Nesse caso, troque as chaves.
- **Cópias fora do Git.** Se o `.env` for mandado por mensagem, e-mail ou ficar numa pasta compartilhada, o `.gitignore` não ajuda.

O que protege de verdade é: guardar a chave só no `.env` ou na variável de ambiente, nunca colocar no Git, limitar o que a chave pode fazer, deixar o `.env` só para o dono e trocar a chave se ela vazar.

## Passo a passo para o responsável

### 1. Criar o `.env`

Na pasta principal do projeto (a mesma do `README.md`), crie um arquivo chamado `.env` com estas linhas:

```
GEMINI_API_KEY=cole_aqui_a_chave
TELEGRAM_TOKEN=cole_aqui_o_token_do_bot
```

Sem espaço antes ou depois do `=`. Não precisa de aspas.

Se preferir, defina as duas como variáveis de ambiente no servidor. A variável de ambiente vale mais que o `.env`.

### 2. Conferir que o `.env` não vai para o Git

```
git check-ignore -v .env
```

Tem que aparecer uma linha com `.gitignore` e `.env`. Se não aparecer nada, **não faça commit** e avise a equipe.

Antes de cada commit, olhe o `git status`. O `.env` não pode estar na lista.

### 3. Deixar o `.env` só para o dono

No Linux ou no Mac:

```
chmod 600 .env
```

No Windows, clique com o botão direito no `.env`, vá em Propriedades > Segurança e deixe só o seu usuário com acesso.

### 4. Limitar a chave do Gemini

A chave criada no Google AI Studio fica num projeto do Google Cloud. Os limites são colocados no console do Google Cloud:

1. No Google AI Studio, abra a página das chaves e veja em qual projeto a chave está.
2. No console do Google Cloud, escolha esse projeto e vá em **APIs e serviços > Credenciais**.
3. Clique na chave. Em **Restrições de API**, marque **Restringir chave** e escolha só **Generative Language API**. Salve.
4. Se o servidor tem um endereço IP fixo, em **Restrições de aplicativo** escolha **Endereços IP** e coloque só o IP do servidor.
5. Em **APIs e serviços > Generative Language API > Cotas**, baixe o limite de pedidos por dia para um número perto do uso real.
6. Se o projeto tem cobrança ativa, crie um alerta de orçamento em **Faturamento > Orçamentos e alertas**.

Use uma chave só para este app. Não reaproveite a chave de outro projeto.

### 5. Contas dos agricultores

- As contas ficam no arquivo `dados/agro.sqlite3`, que não entra no Git. Ele guarda só o hash das senhas, nunca a senha. Deixe esse arquivo só para o dono, como o `.env`.
- Quando o app estiver no ar com `https`, coloque `COOKIE_SEGURO=1` no `.env`. Assim o navegador só manda o cookie de login por conexão segura.

### 6. Se a chave vazar

Vazou é: apareceu no Git, numa mensagem, num print, num registro, ou num computador que não é seu.

**Chave do Gemini:**

1. Crie uma chave nova no Google AI Studio e aplique os limites do passo 4.
2. Troque a chave no `.env` do servidor e reinicie o app.
3. Apague a chave antiga no Google AI Studio (ou em **Credenciais** no console do Google Cloud).
4. Olhe o uso do projeto no console do Google Cloud para ver se houve uso estranho.

**Token do Telegram:**

1. No Telegram, abra o @BotFather, mande `/revoke` e escolha o bot. Ele gera um token novo e o antigo para de funcionar.
2. Troque o token no `.env` e reinicie o app.

**Se a chave foi parar no Git:** apagar o arquivo num commit novo não basta, porque ela continua no histórico e em quem já baixou o repositório. O que resolve é trocar a chave (passos acima). Depois disso, a chave velha no histórico não serve para mais nada.
