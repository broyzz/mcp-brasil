"""Testa a correção e o relatório com o Gemini simulado. Não prova que a integração funciona."""

import json
from collections import Counter
from datetime import datetime
from typing import Any

import httpx
import pytest

from avaliacao.avaliar import (
    ARGUMENTOS,
    Chamada,
    Configuracao,
    Gemini,
    Pergunta,
    avaliar,
    corrigir,
    ler_perguntas,
    montar_relatorio,
)

CEP = Pergunta(pergunta="CEP?", ferramenta="consultar_cep", aceitos=["01001000"])
NENHUMA = Pergunta(pergunta="Oi", ferramenta=None, aceitos=[])


def test_conjunto_tem_30_perguntas_validas() -> None:
    perguntas = ler_perguntas().perguntas
    assert len(perguntas) == len({pergunta.pergunta for pergunta in perguntas}) == 30
    assert set(Counter(pergunta.ferramenta for pergunta in perguntas)) == {*ARGUMENTOS, None}
    for pergunta in perguntas:
        if pergunta.ferramenta:
            _, normalizar = ARGUMENTOS[pergunta.ferramenta]
            assert [normalizar(aceito) for aceito in pergunta.aceitos] == pergunta.aceitos
            assert pergunta.aceitos


@pytest.mark.parametrize(
    ("pergunta", "chamadas", "ferramenta_certa", "tudo_certo"),
    [
        (CEP, [("consultar_cep", {"cep": "01001-000"})], True, True),
        (CEP, [("consultar_cep", {"cep": "01001-001"})], True, False),
        (CEP, [("consultar_cep", {"cep": 1001000})], True, False),
        (CEP, [("consultar_cep", {})], True, False),
        (CEP, [("consultar_cnpj", {"cnpj": "1"})], False, False),
        (CEP, [("consultar_cep", {"cep": "01001000"})] * 2, False, False),
        (CEP, [], False, False),
        (NENHUMA, [], True, True),
        (NENHUMA, [("listar_feriados", {"ano": 2026})], False, False),
    ],
)
def test_corrige(
    pergunta: Pergunta,
    chamadas: list[tuple[str, dict[str, Any]]],
    ferramenta_certa: bool,
    tudo_certo: bool,
) -> None:
    resultado = corrigir(pergunta, [Chamada(name=n, arguments=a) for n, a in chamadas])
    assert (resultado.ferramenta_certa, resultado.tudo_certo) == (ferramenta_certa, tudo_certo)


@pytest.mark.anyio
async def test_avaliacao_completa_com_gemini_simulado() -> None:
    def gemini_simulado(pedido: httpx.Request) -> httpx.Response:
        corpo = json.loads(pedido.content)
        assert {ferramenta["name"] for ferramenta in corpo["tools"]} == set(ARGUMENTOS)
        if corpo["input"] == "Falha":
            return httpx.Response(400)
        if corpo["input"] == "Oi":
            return httpx.Response(200, json={"steps": [{"type": "model_output", "content": []}]})
        chamada = {"name": "consultar_cep", "arguments": {"cep": "01001-000"}}
        return httpx.Response(
            200, json={"steps": [{"type": "function_call", "id": "1", **chamada}]}
        )

    falha = Pergunta(pergunta="Falha", ferramenta="buscar_banco", aceitos=["001"])
    async with httpx.AsyncClient(transport=httpx.MockTransport(gemini_simulado)) as http:
        resultados = await avaliar(Gemini(http, Configuracao()), [CEP, NENHUMA, falha])

    relatorio = montar_relatorio(resultados, "simulado", "teste", datetime(2026, 1, 1))
    assert "**2 de 3**" in relatorio
    assert "| consultar_cep | 1 | 1 | 1 |" in relatorio
    assert "Avaliação incompleta" in relatorio
    assert "erro 400 do Gemini" in relatorio
