"""Testes da conta: cadastro, entrar, sair, editar, culturas e excluir (banco temporário)."""

import pytest
from fastapi.testclient import TestClient

from app import conta
from app.main import app

CIDADE = {"nome": "Cuiabá", "uf": "MT", "lat": -15.6, "lon": -56.1}


@pytest.fixture(autouse=True)
def banco_temporario(tmp_path, monkeypatch):
    monkeypatch.setattr(conta, "CAMINHO_BANCO", tmp_path / "teste.sqlite3")
    monkeypatch.setattr(conta, "_tentativas", {})


def novo_cliente() -> TestClient:
    return TestClient(app)


def cadastrar_e_entrar(usuario="joao", senha="segredo1") -> TestClient:
    cliente = novo_cliente()
    assert cliente.post("/api/conta/cadastro", json={"usuario": usuario, "senha": senha}).status_code == 201
    assert cliente.post("/api/conta/entrar", json={"usuario": usuario, "senha": senha}).status_code == 200
    return cliente


def test_cadastro_e_repetido():
    cliente = novo_cliente()
    r = cliente.post("/api/conta/cadastro", json={"usuario": "Maria", "senha": "segredo1", "cidade": CIDADE})
    assert r.status_code == 201
    assert r.json() == {"usuario": "maria", "cidade": CIDADE}

    r = cliente.post("/api/conta/cadastro", json={"usuario": "MARIA", "senha": "outra123"})
    assert r.status_code == 409
    assert r.json()["detail"] == "Esse nome de usuário já existe."


def test_senha_curta_e_nao_guardada_pura():
    cliente = novo_cliente()
    assert cliente.post("/api/conta/cadastro", json={"usuario": "ana", "senha": "123"}).status_code == 400
    cliente.post("/api/conta/cadastro", json={"usuario": "ana", "senha": "segredo1"})
    with conta.conectar() as banco:
        guardado = banco.execute("SELECT senha_hash FROM usuarios").fetchone()[0]
    assert "segredo1" not in guardado


def test_entrar_certo_e_errado():
    cliente = novo_cliente()
    cliente.post("/api/conta/cadastro", json={"usuario": "joao", "senha": "segredo1"})

    r = cliente.post("/api/conta/entrar", json={"usuario": "joao", "senha": "errada99"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Usuário ou senha errados."
    assert cliente.post("/api/conta/entrar", json={"usuario": "ninguem", "senha": "segredo1"}).status_code == 401

    r = cliente.post("/api/conta/entrar", json={"usuario": "JOAO", "senha": "segredo1"})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "sessao=" in cookie and "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie
    assert cliente.get("/api/conta").json()["usuario"] == "joao"


def test_bloqueio_depois_de_5_erros():
    cliente = novo_cliente()
    cliente.post("/api/conta/cadastro", json={"usuario": "joao", "senha": "segredo1"})
    for _ in range(5):
        assert cliente.post("/api/conta/entrar", json={"usuario": "joao", "senha": "errada99"}).status_code == 401
    # Até a senha certa fica bloqueada por 10 minutos.
    r = cliente.post("/api/conta/entrar", json={"usuario": "joao", "senha": "segredo1"})
    assert r.status_code == 429
    assert r.json()["detail"] == "Muitas tentativas. Espere 10 minutos."


def test_ver_sem_login_e_sair():
    r = novo_cliente().get("/api/conta")
    assert r.status_code == 401
    assert r.json()["detail"] == "Entre na sua conta."

    cliente = cadastrar_e_entrar()
    assert cliente.get("/api/conta").status_code == 200
    assert cliente.post("/api/conta/sair").status_code == 200
    assert cliente.get("/api/conta").status_code == 401


def test_editar_cidade():
    cliente = cadastrar_e_entrar()
    r = cliente.put("/api/conta", json={"cidade": CIDADE})
    assert r.status_code == 200
    assert cliente.get("/api/conta").json()["cidade"] == CIDADE


def test_trocar_senha():
    cliente = cadastrar_e_entrar()
    r = cliente.put("/api/conta", json={"senha_atual": "errada99", "nova_senha": "novasenha"})
    assert r.status_code == 401
    assert cliente.put("/api/conta", json={"senha_atual": "segredo1", "nova_senha": "novasenha"}).status_code == 200

    outro = novo_cliente()
    assert outro.post("/api/conta/entrar", json={"usuario": "joao", "senha": "segredo1"}).status_code == 401
    assert outro.post("/api/conta/entrar", json={"usuario": "joao", "senha": "novasenha"}).status_code == 200


def test_culturas_e_de_outra_conta_da_404():
    joao = cadastrar_e_entrar("joao")
    maria = cadastrar_e_entrar("maria")

    r = joao.post("/api/conta/culturas", json={"nome": "Milho", "area_ha": 2.5})
    assert r.status_code == 201
    id_milho = r.json()["id"]
    assert joao.get("/api/conta/culturas").json() == [{"id": id_milho, "nome": "Milho", "area_ha": 2.5}]
    assert maria.get("/api/conta/culturas").json() == []

    assert maria.delete(f"/api/conta/culturas/{id_milho}").status_code == 404
    assert joao.delete(f"/api/conta/culturas/{id_milho}").status_code == 200
    assert joao.get("/api/conta/culturas").json() == []


def test_excluir_conta():
    cliente = cadastrar_e_entrar()
    cliente.post("/api/conta/culturas", json={"nome": "Feijão"})

    assert cliente.request("DELETE", "/api/conta", json={"senha": "errada99"}).status_code == 401
    assert cliente.request("DELETE", "/api/conta", json={"senha": "segredo1"}).status_code == 200
    assert cliente.get("/api/conta").status_code == 401

    with conta.conectar() as banco:
        for tabela in ("usuarios", "culturas", "sessoes"):
            assert banco.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0] == 0


def test_nome_de_usuario_invalido():
    cliente = novo_cliente()
    for nome in ("ab", "joão", "nome com espaço", "a" * 21, "maria@roca"):
        assert cliente.post("/api/conta/cadastro", json={"usuario": nome, "senha": "segredo1"}).status_code == 400
    assert cliente.post("/api/conta/cadastro", json={"usuario": "ze.da-roca_2", "senha": "segredo1"}).status_code == 201


def test_senha_de_7_caracteres_nao_vale():
    r = novo_cliente().post("/api/conta/cadastro", json={"usuario": "ana", "senha": "1234567"})
    assert r.status_code == 400


def test_banco_guarda_so_hash_do_token():
    cliente = cadastrar_e_entrar()
    token = cliente.cookies.get("sessao")
    with conta.conectar() as banco:
        guardado = banco.execute("SELECT token FROM sessoes").fetchone()[0]
    assert guardado != token
    assert guardado == conta._hash_token(token)


def test_sessao_vencida_some_ao_entrar():
    cliente = cadastrar_e_entrar()
    with conta.conectar() as banco:
        banco.execute("UPDATE sessoes SET expira_em = '2000-01-01T00:00:00+00:00'")
    assert cliente.get("/api/conta").status_code == 401
    cliente.post("/api/conta/entrar", json={"usuario": "joao", "senha": "segredo1"})
    with conta.conectar() as banco:
        assert banco.execute("SELECT COUNT(*) FROM sessoes").fetchone()[0] == 1


def test_origin_de_outro_site_da_403():
    cliente = novo_cliente()
    corpo = {"usuario": "joao", "senha": "segredo1"}
    r = cliente.post("/api/conta/cadastro", json=corpo, headers={"Origin": "https://site-ruim.com"})
    assert r.status_code == 403
    r = cliente.post("/api/conta/cadastro", json=corpo, headers={"Origin": "http://testserver"})
    assert r.status_code == 201


def test_limite_por_ip_no_entrar_e_no_cadastro(monkeypatch):
    monkeypatch.setattr(conta, "MAX_ERROS_IP", 3)
    monkeypatch.setattr(conta, "MAX_CADASTROS_IP", 2)
    cliente = novo_cliente()
    assert cliente.post("/api/conta/cadastro", json={"usuario": "joao", "senha": "segredo1"}).status_code == 201
    assert cliente.post("/api/conta/cadastro", json={"usuario": "maria", "senha": "segredo1"}).status_code == 201
    assert cliente.post("/api/conta/cadastro", json={"usuario": "pedro", "senha": "segredo1"}).status_code == 429

    # Erros em usuários diferentes, mesmo IP: o IP é bloqueado.
    for nome in ("a1", "b22", "c333"):
        assert cliente.post("/api/conta/entrar", json={"usuario": nome, "senha": "errada99"}).status_code == 401
    assert cliente.post("/api/conta/entrar", json={"usuario": "joao", "senha": "segredo1"}).status_code == 429


def test_tentativas_vencidas_sao_apagadas():
    conta._tentativas["ip:velho"] = [0.0]
    conta._recentes("ip:novo", conta.JANELA_ERROS_SEGUNDOS)
    assert "ip:velho" not in conta._tentativas
