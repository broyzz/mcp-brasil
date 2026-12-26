"""Regras das consultas: valida a entrada, procura no cache, chama a API e separa os campos."""

import logging
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from pydantic import TypeAdapter, ValidationError

from mcp_brasil.cache import Cache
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
    formatar_cep,
    formatar_cnpj,
    normalizar_cep,
    normalizar_cnpj,
    normalizar_termo_de_banco,
    simplificar_texto,
    validar_ano,
)

MAXIMO_DE_BANCOS = 10
UM_DIA = 24 * 60 * 60
TRINTA_DIAS = 30 * UM_DIA

logger = logging.getLogger(__name__)


class Consultas:
    def __init__(self, cliente: ClienteBrasilAPI, cache: Cache | None = None) -> None:
        self._cliente = cliente
        self._cache = cache

    async def fechar(self) -> None:
        await self._cliente.fechar()

    async def empresa(self, cnpj: str) -> Resposta[Empresa]:
        numero = normalizar_cnpj(cnpj)
        formatado = formatar_cnpj(numero)
        try:
            empresa = await self._obter(f"cnpj/v1/{numero}", UM_DIA, Empresa, _ler_empresa)
        except NaoEncontrado:
            return Resposta(
                encontrado=False,
                mensagem=f"O CNPJ {formatado} tem formato válido, mas não foi encontrado na base "
                "consultada. Empresas abertas há pouco tempo podem ainda não aparecer.",
            )
        return Resposta(encontrado=True, mensagem="Empresa encontrada.", dados=empresa)

    async def endereco(self, cep: str) -> Resposta[Endereco]:
        numero = normalizar_cep(cep)
        formatado = formatar_cep(numero)
        try:
            endereco = await self._obter(f"cep/v1/{numero}", TRINTA_DIAS, Endereco, _ler_endereco)
        except NaoEncontrado:
            return Resposta(
                encontrado=False,
                mensagem=f"O CEP {formatado} não foi encontrado. Confira o número com o usuário.",
            )
        return Resposta(encontrado=True, mensagem="CEP encontrado.", dados=endereco)

    async def bancos(self, termo: str) -> Resposta[BancosEncontrados]:
        procurado = normalizar_termo_de_banco(termo)
        bancos = await self._obter("banks/v1", TRINTA_DIAS, list[Banco], _ler_bancos)
        achados = _filtrar_bancos(bancos, procurado)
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
        caminho = f"feriados/v1/{validar_ano(ano)}"
        feriados = await self._obter(caminho, TRINTA_DIAS, list[Feriado], _ler_feriados)
        return Resposta(
            encontrado=True,
            mensagem="A lista não inclui feriados estaduais e municipais. Carnaval e Corpus "
            "Christi aparecem nela, mas costumam ser ponto facultativo.",
            dados=FeriadosDoAno(ano=ano, feriados=feriados),
        )

    async def _obter[Dados](
        self, caminho: str, validade: float, tipo: type[Dados], ler: Callable[[Any], Dados]
    ) -> Dados:
        """Busca no cache e, se não houver, na API. Só os campos usados são guardados."""
        formato = TypeAdapter(tipo)
        guardado = self._cache.ler(caminho) if self._cache else None
        if guardado is not None:
            try:
                return formato.validate_json(guardado)
            except ValidationError:
                logger.warning("Cache de outra versão ignorado: %s", caminho.split("/")[0])
        bruto = await self._cliente.buscar(caminho)
        with _conferir_formato():
            dados = ler(bruto)
        if self._cache:
            self._cache.gravar(caminho, formato.dump_json(dados).decode(), validade)
        return dados


def _ler_empresa(bruto: Any) -> Empresa:
    return Empresa(
        cnpj=formatar_cnpj(bruto["cnpj"]),
        razao_social=_ocultar_cpf(bruto["razao_social"]),
        situacao=bruto["descricao_situacao_cadastral"],
        atividade_principal=bruto["cnae_fiscal_descricao"],
        cidade=bruto["municipio"],
        estado=bruto["uf"],
    )


def _ler_endereco(bruto: Any) -> Endereco:
    return Endereco(
        cep=formatar_cep(bruto["cep"]),
        rua=bruto["street"] or None,
        bairro=bruto["neighborhood"] or None,
        cidade=bruto["city"],
        estado=bruto["state"],
    )


def _ler_bancos(bruto: Any) -> list[Banco]:
    return [
        Banco(
            codigo=None if item["code"] is None else f"{item['code']:03d}",
            nome=item["name"],
            nome_completo=item["fullName"],
        )
        for item in bruto
    ]


def _ler_feriados(bruto: Any) -> list[Feriado]:
    return [
        Feriado(data=item["date"], dia_da_semana=item["weekday"], nome=item["name"])
        for item in bruto
    ]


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
