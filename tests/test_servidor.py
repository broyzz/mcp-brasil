"""Testa as ferramentas pelo protocolo MCP, com a BrasilAPI substituída."""

from collections.abc import Callable
from typing import Any

import httpx
import pytest
from conftest import ApiFalsa
from mcp import Client

from mcp_brasil.consultas import Consultas
from mcp_brasil.servidor import criar_servidor

pytestmark = pytest.mark.anyio
CriarApi = Callable[..., ApiFalsa]

EMPRESA = {
    "razao_social": "BANCO DO BRASIL SA",
    "descricao_situacao_cadastral": "ATIVA",
    "cnae_fiscal_descricao": "Bancos múltiplos, com carteira comercial",
    "municipio": "BRASILIA",
    "uf": "DF",
    "qsa": [{"nome_socio": "FULANA DE TAL"}],
}


async def chamar(api: ApiFalsa, ferramenta: str, **argumentos: Any) -> tuple[bool, str, Any]:
    """Devolve: se houve erro, o texto que o modelo lê e o conteúdo estruturado."""
    async with Client(criar_servidor(Consultas(api.cliente()))) as cliente:
        resultado = await cliente.call_tool(ferramenta, argumentos)
    texto = "".join(bloco.text for bloco in resultado.content if bloco.type == "text")
    return bool(resultado.is_error), texto, resultado.structured_content


async def test_cnpj_com_e_sem_pontuacao_da_o_mesmo_resultado(criar_api: CriarApi) -> None:
    api = criar_api(httpx.Response(200, json=EMPRESA))
    com = await chamar(api, "consultar_cnpj", cnpj="00.000.000/0001-91")
    sem = await chamar(api, "consultar_cnpj", cnpj="00000000000191")
    assert com == sem
    assert com[0] is False
    assert com[2]["dados"] == {
        "cnpj": "00.000.000/0001-91",
        "razao_social": "BANCO DO BRASIL SA",
        "situacao": "ATIVA",
        "atividade_principal": "Bancos múltiplos, com carteira comercial",
        "cidade": "BRASILIA",
        "estado": "DF",
    }
    assert api.chamadas == ["/api/cnpj/v1/00000000000191"] * 2


async def test_nao_expoe_socios_nem_cpf(criar_api: CriarApi) -> None:
    api = criar_api(
        httpx.Response(200, json=EMPRESA | {"razao_social": "FULANO DE TAL 12345678901"})
    )
    _, texto, dados = await chamar(api, "consultar_cnpj", cnpj="00000000000191")
    assert dados["dados"]["razao_social"] == "FULANO DE TAL"
    assert "FULANA" not in texto
    assert "12345678901" not in texto


async def test_cnpj_invalido_nao_chama_a_api(criar_api: CriarApi) -> None:
    api = criar_api(httpx.Response(200, json=EMPRESA))
    erro, texto, _ = await chamar(api, "consultar_cnpj", cnpj="00.000.000/0001-92")
    assert erro
    assert "dígitos verificadores não conferem" in texto
    assert api.chamadas == []


async def test_cnpj_inexistente_nao_parece_falha(criar_api: CriarApi) -> None:
    api = criar_api(httpx.Response(404))
    erro, _, dados = await chamar(api, "consultar_cnpj", cnpj="12.ABC.345/01DE-35")
    assert not erro
    assert dados["encontrado"] is False
    assert "não foi encontrado" in dados["mensagem"]


async def test_falha_do_servico_e_explicada_ao_modelo(criar_api: CriarApi) -> None:
    api = criar_api(httpx.Response(500))
    erro, texto, _ = await chamar(api, "consultar_cnpj", cnpj="00000000000191")
    assert erro
    assert "tentar de novo mais tarde" in texto


@pytest.mark.parametrize("corpo", [{}, [], "texto", EMPRESA | {"uf": None}])
async def test_formato_inesperado_e_explicado_ao_modelo(criar_api: CriarApi, corpo: Any) -> None:
    api = criar_api(httpx.Response(200, json=corpo))
    erro, texto, _ = await chamar(api, "consultar_cnpj", cnpj="00000000000191")
    assert erro
    assert "formato inesperado" in texto
