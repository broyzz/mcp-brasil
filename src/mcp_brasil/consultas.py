"""Regras das consultas: valida a entrada, chama a API e guarda só os campos necessários."""

import re
from typing import Any

from mcp_brasil.cliente import ClienteBrasilAPI
from mcp_brasil.erros import ErroConsulta, NaoEncontrado
from mcp_brasil.modelos import Empresa, Resposta
from mcp_brasil.validacao import formatar_cnpj, normalizar_cnpj


class Consultas:
    def __init__(self, cliente: ClienteBrasilAPI) -> None:
        self._cliente = cliente

    async def fechar(self) -> None:
        await self._cliente.fechar()

    async def empresa(self, cnpj: str) -> Resposta[Empresa]:
        numero = normalizar_cnpj(cnpj)
        formatado = formatar_cnpj(numero)
        try:
            bruto = await self._cliente.buscar(f"cnpj/v1/{numero}")
        except NaoEncontrado:
            return Resposta(
                encontrado=False,
                mensagem=f"O CNPJ {formatado} tem formato válido, mas não foi encontrado na base "
                "consultada. Empresas abertas há pouco tempo podem ainda não aparecer.",
            )
        try:
            empresa = _ler_empresa(formatado, bruto)
        except (KeyError, TypeError, ValueError) as erro:
            raise _formato_inesperado() from erro
        return Resposta(encontrado=True, mensagem="Empresa encontrada.", dados=empresa)


def _ler_empresa(cnpj: str, bruto: dict[str, Any]) -> Empresa:
    return Empresa(
        cnpj=cnpj,
        razao_social=_ocultar_cpf(bruto["razao_social"]),
        situacao=bruto["descricao_situacao_cadastral"],
        atividade_principal=bruto["cnae_fiscal_descricao"],
        cidade=bruto["municipio"],
        estado=bruto["uf"],
    )


def _ocultar_cpf(razao_social: str) -> str:
    """A razão social de um MEI pode terminar com o CPF do dono, que não deve ser exposto."""
    return re.sub(r"\s*\b(\d{11}|\d{3}\.\d{3}\.\d{3}-\d{2})\b", "", razao_social)


def _formato_inesperado() -> ErroConsulta:
    return ErroConsulta(
        "A BrasilAPI respondeu em um formato inesperado. O serviço pode ter mudado, "
        "e repetir a consulta não vai resolver."
    )
