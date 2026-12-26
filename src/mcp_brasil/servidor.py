"""Servidor MCP: descreve as ferramentas para o modelo e entrega as respostas."""

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from mcp_brasil.consultas import Consultas
from mcp_brasil.erros import ErroConsulta
from mcp_brasil.modelos import Empresa, Resposta

INSTRUCOES = (
    "Consulta dados públicos brasileiros atualizados na BrasilAPI. "
    "Se faltar um dado obrigatório, pergunte ao usuário em vez de inventar."
)
SOMENTE_LEITURA = ToolAnnotations(read_only_hint=True, open_world_hint=True)


def criar_servidor(consultas: Consultas) -> MCPServer:
    @asynccontextmanager
    async def ciclo_de_vida(_: MCPServer) -> AsyncIterator[None]:
        try:
            yield
        finally:
            await consultas.fechar()

    servidor = MCPServer(
        "mcp-brasil", instructions=INSTRUCOES, lifespan=ciclo_de_vida, log_level=None
    )

    @servidor.tool(title="Consultar CNPJ", annotations=SOMENTE_LEITURA)
    async def consultar_cnpj(
        cnpj: Annotated[
            str,
            Field(
                description="CNPJ com 14 caracteres, com ou sem pontuação. Pode ter letras. "
                "Exemplo: 00.000.000/0001-91"
            ),
        ],
    ) -> Resposta[Empresa]:
        """Consulta uma empresa brasileira pelo CNPJ.

        Devolve razão social, situação cadastral, atividade principal, cidade e estado.
        Não busca empresa pelo nome e não consulta CPF nem pessoas físicas.
        """
        with _explicar_erros():
            return await consultas.empresa(cnpj)

    return servidor


@contextmanager
def _explicar_erros() -> Iterator[None]:
    """O ToolError leva a mensagem até o modelo. Outros erros chegariam sem explicação."""
    try:
        yield
    except ErroConsulta as erro:
        raise ToolError(str(erro)) from erro
