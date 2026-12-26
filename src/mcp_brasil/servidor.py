"""Servidor MCP: descreve as ferramentas para o modelo e entrega as respostas."""

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from importlib.metadata import version
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from mcp_brasil.consultas import Consultas
from mcp_brasil.erros import ErroConsulta
from mcp_brasil.modelos import BancosEncontrados, Empresa, Endereco, FeriadosDoAno, Resposta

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
        "mcp-brasil",
        instructions=INSTRUCOES,
        version=version("mcp-brasil-consultas"),
        lifespan=ciclo_de_vida,
        log_level=None,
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

    @servidor.tool(title="Consultar CEP", annotations=SOMENTE_LEITURA)
    async def consultar_cep(
        cep: Annotated[
            str, Field(description="CEP com 8 números, com ou sem hífen. Exemplo: 01001-000")
        ],
    ) -> Resposta[Endereco]:
        """Consulta o endereço de um CEP brasileiro.

        Devolve rua, bairro, cidade e estado. Não descobre o CEP a partir de um endereço.
        """
        with _explicar_erros():
            return await consultas.endereco(cep)

    @servidor.tool(title="Buscar banco", annotations=SOMENTE_LEITURA)
    async def buscar_banco(
        termo: Annotated[
            str,
            Field(
                description="Código do banco, como 001, ou parte do nome, como Bradesco. "
                "Informe só o código ou só o nome."
            ),
        ],
    ) -> Resposta[BancosEncontrados]:
        """Busca bancos e instituições de pagamento do Brasil por código ou por parte do nome.

        Devolve o código usado em transferências e o nome. Não consulta agências nem contas.
        """
        with _explicar_erros():
            return await consultas.bancos(termo)

    @servidor.tool(title="Listar feriados", annotations=SOMENTE_LEITURA)
    async def listar_feriados(
        ano: Annotated[int, Field(description="Ano com 4 números, de 1900 a 2199. Exemplo: 2026")],
    ) -> Resposta[FeriadosDoAno]:
        """Lista os feriados nacionais do Brasil em um ano, com data e dia da semana.

        Não inclui feriados estaduais nem municipais.
        """
        with _explicar_erros():
            return await consultas.feriados(ano)

    return servidor


@contextmanager
def _explicar_erros() -> Iterator[None]:
    """O ToolError leva a mensagem até o modelo. Outros erros chegariam sem explicação."""
    try:
        yield
    except ErroConsulta as erro:
        raise ToolError(str(erro)) from erro
