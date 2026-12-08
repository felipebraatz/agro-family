from fastapi.testclient import TestClient

from app import config, conta, main

FORA = {"Origin": "https://outro-site.com"}


def _cliente(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setattr(conta, "CAMINHO_BANCO", tmp_path / "teste.sqlite3")
    conta._tentativas.clear()
    cliente = TestClient(main.app)
    assert cliente.post("/api/conta/cadastro", json={"usuario": "joao", "senha": "senha-boa-123"}).status_code == 201
    assert cliente.post("/api/conta/entrar", json={"usuario": "joao", "senha": "senha-boa-123"}).status_code == 200
    return cliente


def test_cultura_repetida_da_409(tmp_path, monkeypatch):
    cliente = _cliente(tmp_path, monkeypatch)
    assert cliente.post("/api/conta/culturas", json={"nome": "Feijão"}).status_code == 201
    for nome in ("feijao", "  FEIJÃO  ", "Feijao"):
        r = cliente.post("/api/conta/culturas", json={"nome": nome})
        assert r.status_code == 409
        assert r.json()["detail"] == "Essa cultura já está na sua conta."
    assert cliente.post("/api/conta/culturas", json={"nome": "Milho"}).status_code == 201
    assert len(cliente.get("/api/conta/culturas").json()) == 2


def test_corpo_invalido_da_400_sem_repetir_o_valor():
    cliente = TestClient(main.app)
    senha = "x" * 300
    pedidos = [
        {"usuario": "joao", "senha": senha},
        {"usuario": 123, "senha": ["errado"]},
        {"campo_errado": "valor-secreto"},
    ]
    for corpo in pedidos:
        r = cliente.post("/api/conta/entrar", json=corpo)
        assert r.status_code == 400
        assert r.json() == {"detail": "Confira os dados enviados e tente de novo."}
        assert senha not in r.text and "valor-secreto" not in r.text
    r = cliente.post("/api/conta/culturas", json={"nome": "n" * 100})
    assert r.status_code == 400 and "nnnn" not in r.text


def test_chat_e_alertas_conferem_origem(monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(config, "ARQUIVO_ENV", tmp_path / "sem.env")
    cliente = TestClient(main.app)
    r = cliente.post("/api/chat", json={"pergunta": "oi"}, headers=FORA)
    assert r.status_code == 403
    assert r.json()["detail"] == "Pedido de outro endereço não é aceito."
    assert cliente.post("/api/alertas/config", json={}, headers=FORA).status_code == 403
    # Sem Origin passa da conferência (cai na regra normal da rota).
    assert cliente.post("/api/chat", json={"pergunta": "oi"}).status_code != 403
    mesmo = {"Origin": "http://testserver"}
    assert cliente.post("/api/chat", json={"pergunta": "oi"}, headers=mesmo).status_code != 403


def test_favicon(monkeypatch, tmp_path):
    cliente = TestClient(main.app)
    r = cliente.get("/favicon.ico")
    if (main.STATIC_DIR / "imagens" / "logo-icone.png").exists():
        assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    else:
        assert r.status_code == 204
    monkeypatch.setattr(main, "STATIC_DIR", tmp_path)
    assert cliente.get("/favicon.ico").status_code == 204
    (tmp_path / "imagens").mkdir()
    (tmp_path / "imagens" / "logo-icone.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    r = cliente.get("/favicon.ico")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
