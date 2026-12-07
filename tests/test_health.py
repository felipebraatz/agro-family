from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_responde_ok():
    resposta = client.get("/health")
    assert resposta.status_code == 200
    assert resposta.json()["status"] == "ok"


def test_pagina_inicial_entrega_html():
    resposta = client.get("/")
    assert resposta.status_code == 200
    assert "Agro Family" in resposta.text


def test_pagina_vender_tem_canais_e_checklist():
    resposta = client.get("/vender")
    assert resposta.status_code == 200
    texto = resposta.text
    for canal in ("Feira", "Venda direta", "Cooperativa", "PAA", "PNAE"):
        assert canal in texto
    assert "localStorage" in texto
    # Todo estado tem o órgão público de assistência técnica cadastrado.
    ufs = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()
    for uf in ufs:
        assert f'{uf}: ["' in texto, uf
    # Nota fiscal: regra nacional e caminho próprio dos estados sem a NFF do produtor rural.
    assert "Desde 5 de janeiro de 2026" in texto
    assert "dfe-portal.svrs.rs.gov.br/Nff" in texto
    bloco_nota = texto[texto.index("const NOTA_ESTADO"):]
    for uf in ("AL", "MS", "PE", "PI", "TO"):
        assert f'{uf}: ["' in bloco_nota, uf
    # Limite do PNAE e Selo Arte confirmados (nada mais "a confirmar").
    assert "R$ 40 mil por ano" in texto
    assert "Selo Arte" in texto
    assert "a confirmar" not in texto


def test_pagina_inicial_pede_a_cidade():
    texto = client.get("/").text
    assert 'id="cidade"' in texto
    assert "/cidade.js" in texto


def test_menu_tem_links_para_todas_as_telas():
    texto = client.get("/menu").text
    for rota in ('href="/tempo-e-solo"', 'href="/chat"', 'href="/vender"', 'href="/alertas"'):
        assert rota in texto
    for rota in ('href="/clima"', 'href="/solo"'):
        assert rota not in texto
    assert "O que você quer ver hoje?" not in texto


def test_todas_as_telas_abrem():
    for rota in ("/", "/menu", "/tempo-e-solo", "/chat", "/vender"):
        resposta = client.get(rota)
        assert resposta.status_code == 200, rota
        assert 'class="aviso"' not in resposta.text, rota


def test_pagina_de_documentacao_das_apis_fica_escondida():
    for rota in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(rota).status_code == 404, rota
