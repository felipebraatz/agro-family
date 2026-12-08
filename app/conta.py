"""Conta do agricultor: cadastro, entrar, sair, cidade e culturas (SQLite, sem biblioteca extra).

Rotas:
    POST   /api/conta/cadastro        cria a conta {usuario, senha, cidade?}
    POST   /api/conta/entrar          confere usuario e senha e devolve o cookie "sessao"
    POST   /api/conta/sair            apaga a sessão e o cookie
    GET    /api/conta                 dados da conta: usuario, cidade e culturas
    PUT    /api/conta                 troca a cidade e/ou a senha
    DELETE /api/conta                 apaga a conta (pede a senha)
    GET    /api/conta/culturas        lista as culturas da conta
    POST   /api/conta/culturas        adiciona uma cultura {nome, area_ha?}
    DELETE /api/conta/culturas/{id}   apaga uma cultura da própria conta

A senha nunca é guardada pura: guardamos só o hash scrypt com sal aleatório.
O token da sessão também não: no banco fica só o sha256 dele.

Variável de ambiente (ou .env):
    COOKIE_SEGURO=1   marca o cookie como Secure (só vai por HTTPS). Use em produção.
                      Sem ela o cookie funciona em http://127.0.0.1 para testar.
    N8N_ATUALIZAR_CIDADE_URL     webhook do n8n que troca a cidade do perfil de alertas da conta.
    N8N_DESVINCULAR_CONTA_URL    webhook do n8n que desliga os alertas da conta excluída.

Proteções: limite de tentativas por usuário e por IP (entrar) e por IP (cadastro),
e conferência do cabeçalho Origin em POST/PUT/DELETE (contra CSRF).
"""

import hashlib
import hmac
import logging
import re
import secrets
import sqlite3
import time
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.config import obter

logger = logging.getLogger(__name__)

# Os testes trocam este caminho por um banco temporário.
CAMINHO_BANCO = Path(__file__).resolve().parent.parent / "dados" / "agro.sqlite3"

NOME_COOKIE = "sessao"
DIAS_SESSAO = 14
SENHA_MINIMA = 8
USUARIO_VALIDO = re.compile(r"[a-z0-9._-]{3,20}")
# scrypt: n=2**17 usa 128 MB de memória por hash; maxmem precisa ficar acima disso.
SCRYPT = {"n": 2**17, "r": 8, "p": 1, "maxmem": 256 * 1024 * 1024}

JANELA_ERROS_SEGUNDOS = 10 * 60
MAX_ERROS_USUARIO = 5  # erros de senha para o mesmo usuário em 10 minutos
MAX_ERROS_IP = 20  # erros de senha vindos do mesmo IP em 10 minutos
JANELA_CADASTRO_SEGUNDOS = 60 * 60
MAX_CADASTROS_IP = 10  # contas novas do mesmo IP em 1 hora

MENSAGEM_SEM_LOGIN = "Entre na sua conta."
MENSAGEM_LOGIN_ERRADO = "Usuário ou senha errados."

MENSAGEM_MUITAS_TENTATIVAS = "Muitas tentativas. Espere 10 minutos."

# Contagem de tentativas: {chave: [horários]}. Chaves: "usuario:joao", "ip:1.2.3.4", "cadastro:1.2.3.4".
# ponytail: fica na memória do processo; some ao reiniciar e não vale entre vários workers.
# Atrás de proxy, request.client.host é o IP do proxy: ajuste para X-Forwarded-For se for o caso.
_tentativas: dict[str, list[float]] = {}


def _recentes(chave: str, janela: float) -> list[float]:
    """Horários da chave dentro da janela. Aproveita para apagar o que já venceu de todas as chaves."""
    agora = time.time()
    for k in list(_tentativas):
        # A maior janela é a do cadastro; nada mais velho que ela importa.
        vivos = [t for t in _tentativas[k] if agora - t < JANELA_CADASTRO_SEGUNDOS]
        if vivos:
            _tentativas[k] = vivos
        else:
            del _tentativas[k]
    return [t for t in _tentativas.get(chave, []) if agora - t < janela]


def _anotar(chave: str) -> None:
    _tentativas.setdefault(chave, []).append(time.time())


def _ip(request: Request) -> str:
    return request.client.host if request.client else "desconhecido"


def _conferir_origem(request: Request) -> None:
    """Contra CSRF: em POST/PUT/DELETE, se vier Origin, ele tem que ser o próprio site."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    origem = request.headers.get("origin")
    if origem is None:
        return  # chamada do mesmo site sem Origin (ou fora do navegador)
    if urlsplit(origem).netloc != request.headers.get("host"):
        raise HTTPException(status_code=403, detail="Pedido de outro endereço não é aceito.")


router = APIRouter(prefix="/api/conta", tags=["conta"], dependencies=[Depends(_conferir_origem)])

TABELAS = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY,
    usuario TEXT NOT NULL UNIQUE,
    senha_hash TEXT NOT NULL,
    cidade_nome TEXT,
    cidade_uf TEXT,
    cidade_lat REAL,
    cidade_lon REAL,
    criado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS culturas (
    id INTEGER PRIMARY KEY,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    nome TEXT NOT NULL,
    area_ha REAL
);
CREATE TABLE IF NOT EXISTS sessoes (
    token TEXT PRIMARY KEY,  -- sha256 do token do cookie, nunca o token puro
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    criado_em TEXT NOT NULL,
    expira_em TEXT NOT NULL
);
"""


# ---------- modelos do corpo das requisições ----------

class Cidade(BaseModel):
    nome: str = Field(min_length=1, max_length=100)
    uf: str = Field(min_length=2, max_length=2)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class Cadastro(BaseModel):
    usuario: str = Field(max_length=40)
    senha: str = Field(max_length=200)
    cidade: Cidade | None = None


class Entrar(BaseModel):
    usuario: str = Field(max_length=40)
    senha: str = Field(max_length=200)


class Edicao(BaseModel):
    cidade: Cidade | None = None
    senha_atual: str | None = Field(default=None, max_length=200)
    nova_senha: str | None = Field(default=None, max_length=200)


class Exclusao(BaseModel):
    senha: str = Field(max_length=200)


class NovaCultura(BaseModel):
    nome: str = Field(min_length=1, max_length=60)
    area_ha: float | None = Field(default=None, gt=0)


# ---------- banco ----------

@contextmanager
def conectar() -> Iterator[sqlite3.Connection]:
    """Abre o banco (cria a pasta e as tabelas se faltarem), salva se deu tudo certo e fecha."""
    CAMINHO_BANCO.parent.mkdir(parents=True, exist_ok=True)
    banco = sqlite3.connect(CAMINHO_BANCO)
    try:
        banco.row_factory = sqlite3.Row
        banco.execute("PRAGMA foreign_keys = ON")
        banco.executescript(TABELAS)
        with banco:  # commit no fim, rollback se der erro
            yield banco
    finally:
        banco.close()


def _agora() -> datetime:
    return datetime.now(timezone.utc)


# ---------- senha ----------

def gerar_hash(senha: str) -> str:
    """Hash scrypt com sal aleatório. Formato guardado: "sal_hex$hash_hex"."""
    sal = secrets.token_bytes(16)
    resumo = hashlib.scrypt(senha.encode("utf-8"), salt=sal, **SCRYPT)
    return f"{sal.hex()}${resumo.hex()}"


def senha_confere(senha: str, guardado: str) -> bool:
    sal_hex, resumo_hex = guardado.split("$", 1)
    resumo = hashlib.scrypt(senha.encode("utf-8"), salt=bytes.fromhex(sal_hex), **SCRYPT)
    return hmac.compare_digest(resumo.hex(), resumo_hex)


# Hash falso para gastar o mesmo tempo quando o usuário não existe.
_HASH_FALSO = gerar_hash("senha-que-nao-existe")


def _checar_senha_nova(senha: str) -> None:
    if len(senha) < SENHA_MINIMA:
        raise HTTPException(status_code=400, detail=f"A senha precisa ter pelo menos {SENHA_MINIMA} caracteres.")


# ---------- sessão ----------

def _hash_token(token: str) -> str:
    """No banco fica só o sha256 do token: quem ler o banco não consegue entrar."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _usuario_logado(banco: sqlite3.Connection, token: str | None) -> sqlite3.Row:
    """Devolve a linha do usuário dono do cookie, ou 401."""
    if not token:
        raise HTTPException(status_code=401, detail=MENSAGEM_SEM_LOGIN)
    linha = banco.execute(
        "SELECT u.* FROM sessoes s JOIN usuarios u ON u.id = s.usuario_id "
        "WHERE s.token = ? AND s.expira_em > ?",
        (_hash_token(token), _agora().isoformat()),
    ).fetchone()
    if linha is None:
        raise HTTPException(status_code=401, detail=MENSAGEM_SEM_LOGIN)
    return linha


def _conta_ref(usuario_id: int, criado_em: str) -> str:
    """Identificador da conta que o n8n guarda no perfil de alertas.

    Não é o id do banco: o id pode ser reaproveitado por uma conta nova, então entra também a data de criação.
    """
    return hashlib.sha256(f"conta:{usuario_id}:{criado_em}".encode("utf-8")).hexdigest()


def conta_ref_do_cookie(token: str | None) -> str | None:
    """Devolve o conta_ref da sessão válida, ou None se não houver login. Nunca levanta 401."""
    if not token:
        return None
    try:
        with conectar() as banco:
            linha = _usuario_logado(banco, token)
    except HTTPException:
        return None
    return _conta_ref(linha["id"], linha["criado_em"])


def _cidade(linha: sqlite3.Row) -> dict | None:
    if linha["cidade_nome"] is None:
        return None
    return {
        "nome": linha["cidade_nome"],
        "uf": linha["cidade_uf"],
        "lat": linha["cidade_lat"],
        "lon": linha["cidade_lon"],
    }


def _culturas(banco: sqlite3.Connection, usuario_id: int) -> list[dict]:
    linhas = banco.execute(
        "SELECT id, nome, area_ha FROM culturas WHERE usuario_id = ? ORDER BY id", (usuario_id,)
    ).fetchall()
    return [dict(linha) for linha in linhas]


# ---------- avisos ao n8n (alertas ligados à conta) ----------

TEMPO_LIMITE_N8N_SEGUNDOS = 10.0


def _avisar_n8n(variavel: str, dados: dict) -> None:
    """Chama um webhook do n8n. É best-effort: se falhar, só registra no log, sem dados pessoais."""
    url = obter(variavel)
    if not url:
        logger.warning("%s não está no .env: o n8n não foi avisado.", variavel)
        return
    try:
        with httpx.Client(timeout=TEMPO_LIMITE_N8N_SEGUNDOS) as cliente:
            cliente.post(url, json=dados).raise_for_status()
    except Exception as erro:  # rede, tempo esgotado ou resposta de erro: a conta segue normal
        logger.warning("Falha ao avisar o n8n (%s): %s", variavel, type(erro).__name__)


# ---------- rotas ----------

@router.post("/cadastro", status_code=201)
def cadastro(dados: Cadastro, request: Request) -> dict:
    usuario = dados.usuario.strip().lower()
    if not USUARIO_VALIDO.fullmatch(usuario):
        raise HTTPException(
            status_code=400,
            detail="O nome de usuário precisa ter de 3 a 20 caracteres: letras sem acento, números, ponto, hífen ou _.",
        )
    _checar_senha_nova(dados.senha)
    chave_ip = f"cadastro:{_ip(request)}"
    if len(_recentes(chave_ip, JANELA_CADASTRO_SEGUNDOS)) >= MAX_CADASTROS_IP:
        raise HTTPException(status_code=429, detail="Muitas contas criadas daqui. Tente mais tarde.")
    cidade = dados.cidade
    with conectar() as banco:
        try:
            banco.execute(
                "INSERT INTO usuarios (usuario, senha_hash, cidade_nome, cidade_uf, cidade_lat, cidade_lon, criado_em) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    usuario,
                    gerar_hash(dados.senha),
                    cidade.nome if cidade else None,
                    cidade.uf.upper() if cidade else None,
                    cidade.lat if cidade else None,
                    cidade.lon if cidade else None,
                    _agora().isoformat(),
                ),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="Esse nome de usuário já existe.")
    _anotar(chave_ip)
    resposta_cidade = None
    if cidade:
        resposta_cidade = {"nome": cidade.nome, "uf": cidade.uf.upper(), "lat": cidade.lat, "lon": cidade.lon}
    return {"usuario": usuario, "cidade": resposta_cidade}


@router.post("/entrar")
def entrar(dados: Entrar, request: Request, response: Response) -> dict:
    usuario = dados.usuario.strip().lower()
    chave_usuario = f"usuario:{usuario}"
    chave_ip = f"ip:{_ip(request)}"
    if (
        len(_recentes(chave_usuario, JANELA_ERROS_SEGUNDOS)) >= MAX_ERROS_USUARIO
        or len(_recentes(chave_ip, JANELA_ERROS_SEGUNDOS)) >= MAX_ERROS_IP
    ):
        raise HTTPException(status_code=429, detail=MENSAGEM_MUITAS_TENTATIVAS)

    with conectar() as banco:
        linha = banco.execute("SELECT * FROM usuarios WHERE usuario = ?", (usuario,)).fetchone()
        certo = senha_confere(dados.senha, linha["senha_hash"] if linha else _HASH_FALSO)
        if linha is None or not certo:
            _anotar(chave_usuario)
            _anotar(chave_ip)
            raise HTTPException(status_code=401, detail=MENSAGEM_LOGIN_ERRADO)

        _tentativas.pop(chave_usuario, None)
        banco.execute("DELETE FROM sessoes WHERE expira_em <= ?", (_agora().isoformat(),))
        token = secrets.token_urlsafe(32)
        banco.execute(
            "INSERT INTO sessoes (token, usuario_id, criado_em, expira_em) VALUES (?, ?, ?, ?)",
            (_hash_token(token), linha["id"], _agora().isoformat(), (_agora() + timedelta(days=DIAS_SESSAO)).isoformat()),
        )
    response.set_cookie(
        NOME_COOKIE,
        token,
        max_age=DIAS_SESSAO * 24 * 60 * 60,
        path="/",
        httponly=True,
        samesite="lax",
        secure=obter("COOKIE_SEGURO") == "1",
    )
    return {"usuario": usuario, "cidade": _cidade(linha)}


@router.post("/sair")
def sair(response: Response, sessao: str | None = Cookie(default=None)) -> dict:
    if sessao:
        with conectar() as banco:
            banco.execute("DELETE FROM sessoes WHERE token = ?", (_hash_token(sessao),))
    response.delete_cookie(NOME_COOKIE, path="/")
    return {"ok": True}


@router.get("")
def ver_conta(sessao: str | None = Cookie(default=None)) -> dict:
    with conectar() as banco:
        linha = _usuario_logado(banco, sessao)
        return {"usuario": linha["usuario"], "cidade": _cidade(linha), "culturas": _culturas(banco, linha["id"])}


@router.put("")
def editar_conta(dados: Edicao, sessao: str | None = Cookie(default=None)) -> dict:
    with conectar() as banco:
        linha = _usuario_logado(banco, sessao)
        ref = _conta_ref(linha["id"], linha["criado_em"])

        if dados.nova_senha is not None:
            if not dados.senha_atual or not senha_confere(dados.senha_atual, linha["senha_hash"]):
                raise HTTPException(status_code=401, detail="A senha atual está errada.")
            _checar_senha_nova(dados.nova_senha)
            banco.execute("UPDATE usuarios SET senha_hash = ? WHERE id = ?", (gerar_hash(dados.nova_senha), linha["id"]))
            # Quem estava logado em outro aparelho precisa entrar de novo.
            banco.execute("DELETE FROM sessoes WHERE usuario_id = ? AND token != ?", (linha["id"], _hash_token(sessao)))

        # "cidade": null no corpo apaga a cidade; sem o campo, ela fica como está.
        if "cidade" in dados.model_fields_set:
            c = dados.cidade
            banco.execute(
                "UPDATE usuarios SET cidade_nome = ?, cidade_uf = ?, cidade_lat = ?, cidade_lon = ? WHERE id = ?",
                (c.nome if c else None, c.uf.upper() if c else None, c.lat if c else None, c.lon if c else None, linha["id"]),
            )

        linha = banco.execute("SELECT * FROM usuarios WHERE id = ?", (linha["id"],)).fetchone()
        resposta = {"usuario": linha["usuario"], "cidade": _cidade(linha), "culturas": _culturas(banco, linha["id"])}

    # Cidade nova na conta: o perfil de alertas ligado à conta acompanha. Cidade apagada não mexe nos alertas.
    if dados.cidade is not None:
        _avisar_n8n("N8N_ATUALIZAR_CIDADE_URL", {
            "conta_ref": ref,
            "cidade": dados.cidade.nome,
            "estado": dados.cidade.uf.upper(),
            "latitude": dados.cidade.lat,
            "longitude": dados.cidade.lon,
        })
    return resposta


@router.delete("")
def excluir_conta(dados: Exclusao, response: Response, sessao: str | None = Cookie(default=None)) -> dict:
    with conectar() as banco:
        linha = _usuario_logado(banco, sessao)
        if not senha_confere(dados.senha, linha["senha_hash"]):
            raise HTTPException(status_code=401, detail="Senha errada.")
        # Calculado antes de apagar: depois não há mais a linha para conferir.
        ref = _conta_ref(linha["id"], linha["criado_em"])
        # As culturas e sessões caem junto (ON DELETE CASCADE).
        banco.execute("DELETE FROM usuarios WHERE id = ?", (linha["id"],))
    # Desliga os alertas ligados à conta. Se o n8n falhar, a conta já foi apagada e isso não muda.
    _avisar_n8n("N8N_DESVINCULAR_CONTA_URL", {"conta_ref": ref})
    response.delete_cookie(NOME_COOKIE, path="/")
    return {"ok": True}


@router.get("/culturas")
def listar_culturas(sessao: str | None = Cookie(default=None)) -> list[dict]:
    with conectar() as banco:
        linha = _usuario_logado(banco, sessao)
        return _culturas(banco, linha["id"])


def _chave_cultura(nome: str) -> str:
    """Nome para comparar: sem acento, sem espaços nas pontas e em minúsculas."""
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return sem_acento.strip().casefold()


@router.post("/culturas", status_code=201)
def adicionar_cultura(dados: NovaCultura, sessao: str | None = Cookie(default=None)) -> dict:
    nome = dados.nome.strip()
    if not nome:
        raise HTTPException(status_code=400, detail="Escreva o nome da cultura.")
    with conectar() as banco:
        linha = _usuario_logado(banco, sessao)
        if any(_chave_cultura(c["nome"]) == _chave_cultura(nome) for c in _culturas(banco, linha["id"])):
            raise HTTPException(status_code=409, detail="Essa cultura já está na sua conta.")
        cursor = banco.execute(
            "INSERT INTO culturas (usuario_id, nome, area_ha) VALUES (?, ?, ?)", (linha["id"], nome, dados.area_ha)
        )
        return {"id": cursor.lastrowid, "nome": nome, "area_ha": dados.area_ha}


@router.delete("/culturas/{cultura_id}")
def apagar_cultura(cultura_id: int, sessao: str | None = Cookie(default=None)) -> dict:
    with conectar() as banco:
        linha = _usuario_logado(banco, sessao)
        cursor = banco.execute("DELETE FROM culturas WHERE id = ? AND usuario_id = ?", (cultura_id, linha["id"]))
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Cultura não encontrada.")
    return {"ok": True}
