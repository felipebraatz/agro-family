"""Alertas do tempo: chuva forte, geada e vento forte na previsão de 7 dias.

Função pura `gerar_alertas(previsao)`: recebe a previsão no formato de /api/clima
e devolve a lista de alertas com texto simples.
"""

LIMITE_CHUVA_MM = 50.0      # acima disso em 24 horas: risco de temporal ou enchente
LIMITE_GEADA_C = 3.0        # mínima abaixo disso: risco de geada
LIMITE_RAJADA_KMH = 60.0    # rajada acima disso: risco de estrago na lavoura

LINHA_TECNICO = "Procure um técnico antes de plantar, colher ou aplicar qualquer produto."


def _numero(valor) -> float | None:
    return float(valor) if isinstance(valor, (int, float)) else None


def _formatar(valor: float) -> str:
    return f"{valor:.0f}" if valor == int(valor) else f"{valor:.1f}".replace(".", ",")


def gerar_alertas(previsao: dict) -> list[dict]:
    """Devolve um alerta para cada gatilho passado em cada dia da previsão."""
    lista = []
    for dia in previsao.get("dias") or []:
        data = dia.get("data")
        chuva = _numero(dia.get("chuva_mm"))
        minima = _numero(dia.get("temperatura_minima"))
        rajada = _numero(dia.get("rajada_kmh"))

        if chuva is not None and chuva > LIMITE_CHUVA_MM:
            lista.append({
                "data": data,
                "tipo": "chuva_forte",
                "texto": f"Chuva forte: {_formatar(chuva)} mm em um dia. Risco de temporal ou enchente. "
                         f"Proteja animais e máquinas e evite aplicar produto. {LINHA_TECNICO}",
            })
        if minima is not None and minima < LIMITE_GEADA_C:
            lista.append({
                "data": data,
                "tipo": "geada",
                "texto": f"Risco de geada: mínima de {_formatar(minima)} °C. "
                         f"Proteja as mudas e a horta. {LINHA_TECNICO}",
            })
        if rajada is not None and rajada > LIMITE_RAJADA_KMH:
            lista.append({
                "data": data,
                "tipo": "vento_forte",
                "texto": f"Vento forte: rajadas de {_formatar(rajada)} km/h. "
                         f"Pode derrubar plantas e estufas. {LINHA_TECNICO}",
            })
    return lista


def montar_mensagem(cidade: str, lista: list[dict]) -> str:
    """Junta os alertas numa mensagem curta, pronta para o Telegram."""
    if not lista:
        return f"Agro Family - {cidade}: nenhum alerta para os próximos 7 dias."
    linhas = [f"Agro Family - Alertas para {cidade}:"]
    linhas += [f"- {a['data']}: {a['texto']}" for a in lista]
    return "\n".join(linhas)
