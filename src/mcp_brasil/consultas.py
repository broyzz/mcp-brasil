"""Regras das consultas: valida a entrada, chama a API e guarda só os campos necessários."""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from mcp_brasil.cliente import ClienteBrasilAPI
from mcp_brasil.erros import ErroConsulta, NaoEncontrado
from mcp_brasil.modelos import (
    Banco,
    BancosEncontrados,
    Empresa,
    Endereco,
    Feriado,
    FeriadosDoAno,
    Resposta,
)
from mcp_brasil.validacao import (
    formatar_cnpj,
    normalizar_cep,
    normalizar_cnpj,
    normalizar_termo_de_banco,
    simplificar_texto,
    validar_ano,
)

MAXIMO_DE_BANCOS = 10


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
        with _conferir_formato():
            empresa = _ler_empresa(formatado, bruto)
        return Resposta(encontrado=True, mensagem="Empresa encontrada.", dados=empresa)

    async def endereco(self, cep: str) -> Resposta[Endereco]:
        numero = normalizar_cep(cep)
        formatado = f"{numero[:5]}-{numero[5:]}"
        try:
            bruto = await self._cliente.buscar(f"cep/v1/{numero}")
        except NaoEncontrado:
            return Resposta(
                encontrado=False,
                mensagem=f"O CEP {formatado} não foi encontrado. Confira o número com o usuário.",
            )
        with _conferir_formato():
            endereco = Endereco(
                cep=formatado,
                rua=bruto["street"] or None,
                bairro=bruto["neighborhood"] or None,
                cidade=bruto["city"],
                estado=bruto["state"],
            )
        return Resposta(encontrado=True, mensagem="CEP encontrado.", dados=endereco)

    async def bancos(self, termo: str) -> Resposta[BancosEncontrados]:
        procurado = normalizar_termo_de_banco(termo)
        achados = _filtrar_bancos(await self._listar_bancos(), procurado)
        if not achados:
            return Resposta(
                encontrado=False,
                mensagem=f"Nenhum banco encontrado para '{termo}'. A lista usa a razão social, que "
                "pode ser diferente da marca. Tente o código ou outra parte do nome.",
            )
        mensagem = f"{len(achados)} encontrado(s)."
        if len(achados) > MAXIMO_DE_BANCOS:
            mensagem += f" Listando os {MAXIMO_DE_BANCOS} primeiros; use um termo mais específico."
        dados = BancosEncontrados(total=len(achados), bancos=achados[:MAXIMO_DE_BANCOS])
        return Resposta(encontrado=True, mensagem=mensagem, dados=dados)

    async def feriados(self, ano: int) -> Resposta[FeriadosDoAno]:
        bruto = await self._cliente.buscar(f"feriados/v1/{validar_ano(ano)}")
        with _conferir_formato():
            feriados = [
                Feriado(data=item["date"], dia_da_semana=item["weekday"], nome=item["name"])
                for item in bruto
            ]
        return Resposta(
            encontrado=True,
            mensagem="A lista não inclui feriados estaduais e municipais. Carnaval e Corpus "
            "Christi aparecem nela, mas costumam ser ponto facultativo.",
            dados=FeriadosDoAno(ano=ano, feriados=feriados),
        )

    async def _listar_bancos(self) -> list[Banco]:
        bruto = await self._cliente.buscar("banks/v1")
        with _conferir_formato():
            return [
                Banco(
                    codigo=None if item["code"] is None else f"{item['code']:03d}",
                    nome=item["name"],
                    nome_completo=item["fullName"],
                )
                for item in bruto
            ]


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


def _filtrar_bancos(bancos: list[Banco], procurado: str) -> list[Banco]:
    """Busca por código exato ou por parte do nome, com palavras inteiras primeiro."""
    if procurado.isdigit():
        return [banco for banco in bancos if banco.codigo == procurado]
    nomes = [(simplificar_texto(f"{banco.nome} {banco.nome_completo}"), banco) for banco in bancos]
    achados = [(nome, banco) for nome, banco in nomes if procurado in nome]
    palavra_inteira = re.compile(rf"\b{re.escape(procurado)}\b")
    achados.sort(key=lambda item: palavra_inteira.search(item[0]) is None)
    return [banco for _, banco in achados]


@contextmanager
def _conferir_formato() -> Iterator[None]:
    """Transforma um campo ausente ou de outro tipo em uma mensagem clara."""
    try:
        yield
    except (KeyError, TypeError, ValueError) as erro:
        raise ErroConsulta(
            "A BrasilAPI respondeu em um formato inesperado. O serviço pode ter mudado, "
            "e repetir a consulta não vai resolver."
        ) from erro
