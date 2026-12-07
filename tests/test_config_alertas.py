import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config_alertas
from app.main import app

client = TestClient(app)

URL_N8N = "https://n8n.exemplo/webhook/iniciar-vinculo"

PEDIDO_OK = {
    "perfil_id": "a1b2c3d4e5f60718",
    "cidade": "Cuiabá",
    "uf": "MT",
    "latitude": -15.6,
    "longitude": -56.1,
    "tipos": ["geada", "chuva_forte", "geada"],
}

RESPOSTA_N8N = {
    "token": "abc",
    "link": "https://t.me/AgroFamilyBot?start=abc",
    "expira_em": "2026-12-08T10:00:00.000Z",
    "vinculado": False,
}


@pytest.fixture
def n8n(monkeypatch):
    """Configura o endereço do n8n e troca a rede por uma função falsa."""
    monkeypatch.setattr(config_alertas.config, "obter", lambda nome: URL_N8N if nome == "N8N_ALERTAS_URL" else None)
    pedidos = []

    def instalar(status=200, corpo=RESPOSTA_N8N, erro=None):
        def handler(request: httpx.Request) -> httpx.Response:
            pedidos.append(request)
            if erro:
                raise erro
            return httpx.Response(status, json=corpo)
        monkeypatch.setattr(config_alertas, "TRANSPORTE_HTTP", httpx.MockTransport(handler))
        return pedidos

    return instalar


def test_salva_config_e_devolve_link_do_telegram(n8n):
    pedidos = n8n()

    resposta = client.post("/api/alertas/config", json=PEDIDO_OK)

    assert resposta.status_code == 200
    assert resposta.json() == {
        "link": "https://t.me/AgroFamilyBot?start=abc",
        "expira_em": "2026-12-08T10:00:00.000Z",
        "vinculado": False,
    }
    enviado = json.loads(pedidos[0].content)
    assert str(pedidos[0].url) == URL_N8N
    assert enviado["tipos"] == ["chuva_forte", "geada"]   # sem repetição, em ordem
    assert enviado["cidade"] == "Cuiabá" and enviado["uf"] == "MT"
    assert enviado["latitude"] == -15.6 and enviado["longitude"] == -56.1


def test_informa_quando_o_telegram_ja_esta_conectado(n8n):
    n8n(corpo={**RESPOSTA_N8N, "vinculado": True})

    assert client.post("/api/alertas/config", json=PEDIDO_OK).json()["vinculado"] is True


def test_sem_endereco_do_n8n_responde_503(monkeypatch):
    monkeypatch.setattr(config_alertas.config, "obter", lambda nome: None)

    resposta = client.post("/api/alertas/config", json=PEDIDO_OK)

    assert resposta.status_code == 503
    assert resposta.json()["detail"] == config_alertas.MENSAGEM_SEM_CONFIG


def test_n8n_fora_do_ar_responde_503(n8n):
    n8n(erro=httpx.ConnectError("sem rede"))

    resposta = client.post("/api/alertas/config", json=PEDIDO_OK)

    assert resposta.status_code == 503
    assert resposta.json()["detail"] == config_alertas.MENSAGEM_FORA_DO_AR


def test_n8n_com_erro_responde_503(n8n):
    n8n(status=500, corpo={"erro": "x"})

    assert client.post("/api/alertas/config", json=PEDIDO_OK).status_code == 503


def test_recusa_link_que_nao_e_do_telegram(n8n):
    n8n(corpo={**RESPOSTA_N8N, "link": "https://site-estranho.exemplo/abc"})

    assert client.post("/api/alertas/config", json=PEDIDO_OK).status_code == 502


@pytest.mark.parametrize("campo, valor", [
    ("tipos", []),
    ("tipos", ["granizo"]),
    ("perfil_id", "curto"),
    ("perfil_id", "tem espaço e símbolo!"),
    ("latitude", 91),
    ("cidade", "x"),
])
def test_recusa_pedido_invalido_sem_chamar_o_n8n(n8n, campo, valor):
    pedidos = n8n()

    resposta = client.post("/api/alertas/config", json={**PEDIDO_OK, campo: valor})

    assert resposta.status_code == 422
    assert pedidos == []


def test_tela_de_alertas_abre():
    resposta = client.get("/alertas")

    assert resposta.status_code == 200
    assert "/cidade.js" in resposta.text
    assert 'class="aviso"' not in resposta.text
