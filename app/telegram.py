"""Envio de mensagem pelo Telegram (Bot API).

No MVP este envio NÃO é chamado no fluxo do app. Só roda pelo script
`scripts/checar_alertas.py --enviar`. Os testes usam rede simulada.
"""

import httpx

from app import config

URL_BOT_API = "https://api.telegram.org/bot{token}/sendMessage"
TEMPO_LIMITE_SEGUNDOS = 10.0

# Usado pelos testes para simular a rede. Em uso normal fica None (rede real).
TRANSPORTE_HTTP = None


class TelegramIndisponivel(Exception):
    """Falta o TELEGRAM_TOKEN no .env."""


def enviar_mensagem(chat_id: str, texto: str) -> bool:
    """Envia o texto para o chat. Devolve True se o Telegram aceitou."""
    token = config.obter("TELEGRAM_TOKEN")
    if not token:
        raise TelegramIndisponivel("Falta TELEGRAM_TOKEN no arquivo .env.")
    try:
        with httpx.Client(timeout=TEMPO_LIMITE_SEGUNDOS, transport=TRANSPORTE_HTTP) as cliente:
            resposta = cliente.post(URL_BOT_API.format(token=token), json={"chat_id": chat_id, "text": texto})
            return resposta.status_code == 200 and bool(resposta.json().get("ok"))
    except (httpx.HTTPError, ValueError):
        return False
