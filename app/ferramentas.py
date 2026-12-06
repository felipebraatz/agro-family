"""Ferramentas do chatbot: buscam dados do próprio app e devolvem um dicionário pequeno.

O chatbot só pode responder com o que estas funções devolvem.
"""

import re
from datetime import date

from app.alertas import LIMITE_CHUVA_MM, LIMITE_GEADA_C, LIMITE_RAJADA_KMH, gerar_alertas
from app.clima import buscar_previsao
from app.precos import PrecosIndisponiveis, calcular_valor, listar_produtos, padronizar
from app.solo import buscar_solo

# Guia de venda: só fatos com fonte oficial (mesmo conteúdo da tela /vender).
GUIA_VENDA = {
    "canais": {
        "feira": "Venda direta ao consumidor na feira da cidade. Converse com a prefeitura sobre o espaço.",
        "venda_direta": "Venda na porta da propriedade, por encomenda ou entrega. O dinheiro fica todo com o produtor.",
        "cooperativa": "Juntar a produção com outros produtores para vender mais e negociar melhor preço.",
        "compras_publicas": (
            "A prefeitura e o governo compram da agricultura familiar pelo PAA (Programa de Aquisição de Alimentos) "
            "e pelo PNAE (merenda escolar). Desde 2026, pelo menos 45% do dinheiro federal da merenda escolar deve ser usado "
            "para comprar da agricultura familiar (Lei 11.947/2009, art. 14, com a redação da Lei 15.226/2025). "
            "No PNAE, cada agricultor familiar, identificado pelo CAF, pode vender até R$ 40 mil por ano para cada "
            "prefeitura ou estado que compra, e pelo menos 50% do valor vendido por família deve estar em notas no nome "
            "de uma mulher da família que conste no CAF, com o CPF dela (Resolução CD/FNDE nº 4/2026, com a redação da "
            "nº 17/2026, art. 29, § 3º, e art. 38)."
        ),
    },
    "documento_principal": "CAF (Cadastro Nacional da Agricultura Familiar), que substituiu a DAP.",
    "onde_conseguir": "Emater ou sindicato rural do seu município.",
    "regras_por_estado": "Cada estado tem um órgão público de assistência técnica (Emater ou parecido). A tela Vender mostra o nome, o telefone e o site do órgão do seu estado. Nota fiscal: desde 05/01/2026 todo produtor rural usa a nota fiscal eletrônica (NF-e); o talão de papel (modelo 4) não vale mais (Ajuste SINIEF 10/2022, alterado pelo 27/2024). Para emitir, precisa da inscrição estadual de produtor rural na Secretaria da Fazenda (Sefaz). Na maioria dos estados dá para emitir de graça pelo aplicativo Nota Fiscal Fácil (NFF); em AL, MS, PE, PI e TO, pelo site da Sefaz. A tela Vender mostra o caminho de cada estado.",
    "selo_arte": (
        "Queijo, mel, linguiça e outros produtos artesanais de origem animal precisam de registro no serviço de inspeção "
        "(SIM, SIE ou SIF). Com o Selo Arte ou o Selo Queijo Artesanal, podem ser vendidos em todo o Brasil. O selo é pedido "
        "ao órgão de agricultura do município, do estado ou ao Ministério da Agricultura (Lei 13.680/2018 e Decreto 11.099/2022)."
    ),
}


DIAS_DA_SEMANA = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")


def _nome_do_dia(iso: str, indice: int) -> str:
    """'2026-12-04' -> 'sexta-feira, 4/12'. O primeiro dia da previsão é 'hoje'."""
    try:
        d = date.fromisoformat(iso)
    except (TypeError, ValueError):
        return str(iso)
    nome = "hoje" if indice == 0 else DIAS_DA_SEMANA[d.weekday()]
    return f"{nome}, {d.day}/{d.month}"


def _resumo_temperatura(dias: list[dict]) -> dict:
    """Mínima e máxima da semana, para perguntas de frio e calor."""
    resumo = {}
    for chave, nome, escolher in (("temperatura_minima", "minima_da_semana", min), ("temperatura_maxima", "maxima_da_semana", max)):
        valores = [(d[chave], d["dia"]) for d in dias if isinstance(d.get(chave), (int, float))]
        if valores:
            valor, dia = escolher(valores)
            resumo[nome] = {"graus_celsius": valor, "dia": dia}
    return resumo


def ferramenta_clima(lat: float, lon: float) -> dict:
    previsao = buscar_previsao(lat, lon)
    dias = []
    for i, dia in enumerate(previsao["dias"]):
        item = {"dia": _nome_do_dia(dia.get("data"), i)}
        item.update({chave: dia.get(chave) for chave in ("data", "temperatura_maxima", "temperatura_minima", "chuva_mm", "rajada_kmh") if chave in dia})
        dias.append(item)
    alertas = [{"data": a["data"], "tipo": a["tipo"]} for a in gerar_alertas(previsao)]
    return {
        "dias": dias,
        "temperaturas": _resumo_temperatura(dias),
        "alertas": alertas,
        "riscos": _resumo_riscos(alertas),
        "fonte": "Open-Meteo, previsão de 7 dias",
    }


# Sem esta frase explícita, o chat não pode concluir "não vai gear" a partir da ausência de alerta.
_RISCOS = (
    ("geada", "geada", f"nenhuma mínima abaixo de {LIMITE_GEADA_C:g} °C"),
    ("chuva_forte", "chuva forte", f"nenhum dia com mais de {LIMITE_CHUVA_MM:g} mm de chuva"),
    ("vento_forte", "vento forte", f"nenhuma rajada acima de {LIMITE_RAJADA_KMH:g} km/h"),
)


def _resumo_riscos(alertas: list[dict]) -> dict:
    resumo = {}
    for tipo, nome, criterio in _RISCOS:
        datas = [a["data"] for a in alertas if a["tipo"] == tipo]
        if datas:
            resumo[tipo] = f"Risco de {nome} nos dias: {', '.join(datas)}."
        else:
            resumo[tipo] = f"Sem risco de {nome} nos próximos 7 dias ({criterio})."
    return resumo


def ferramenta_solo(lat: float, lon: float) -> dict:
    solo = buscar_solo(lat, lon)
    return {"valores": solo["valores"], "frases": solo["frases"], "fonte": solo["fonte"], "observacao": "estimativa regional, não é análise do terreno"}


MESES = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
         "agosto", "setembro", "outubro", "novembro", "dezembro")


def _nome_do_mes(aaaa_mm: str) -> str:
    """'2026-10' -> 'outubro de 2026'."""
    try:
        ano, mes = (int(x) for x in str(aaaa_mm).split("-")[:2])
        return f"{MESES[mes - 1]} de {ano}"
    except (ValueError, IndexError):
        return str(aaaa_mm)


def ferramenta_preco(produto: str) -> dict:
    preco = calcular_valor(produto, 1, "kg")
    return {
        "produto": preco["nome"],
        "preco_medio_kg_atacado": preco["preco_medio_kg"],
        "mes": _nome_do_mes(preco["data"]),
        "ceasas": preco["ceasas"],
        "fonte": preco["fonte"],
        "observacao": "média do mês nas Ceasas; preço de atacado, não é o que o produtor recebe",
    }


def produtos_na_pergunta(texto: str) -> list[str]:
    """Acha, na pergunta, os produtos que têm preço. Ex.: 'meu tomate' -> ['tomate']."""
    try:
        produtos = listar_produtos()
    except PrecosIndisponiveis:
        return []
    pergunta = " " + " ".join(re.sub(r"[^a-z0-9 ]", " ", padronizar(texto)).split()) + " "
    achados = []
    for p in produtos:
        posicoes = [pergunta.find(f" {p}{fim} ") for fim in ("", "s") if f" {p}{fim} " in pergunta]
        if posicoes:
            achados.append((min(posicoes), p))
    return [p for _, p in sorted(achados)]  # na ordem em que aparecem na pergunta
