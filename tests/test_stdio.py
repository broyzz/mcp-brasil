"""Inicia o servidor em outro processo, como o Claude Code e o VS Code fazem. Sem internet."""

import sys

import pytest
from mcp import Client, StdioServerParameters

FERRAMENTAS = {"consultar_cnpj", "consultar_cep", "buscar_banco", "listar_feriados"}


@pytest.mark.anyio
async def test_servidor_responde_por_stdio() -> None:
    comando = StdioServerParameters(command=sys.executable, args=["-m", "mcp_brasil.main"])
    async with Client(comando, read_timeout_seconds=30) as cliente:
        ferramentas = (await cliente.list_tools()).tools
        resultado = await cliente.call_tool("consultar_cnpj", {"cnpj": "123"})
    assert {ferramenta.name for ferramenta in ferramentas} == FERRAMENTAS
    assert resultado.is_error
