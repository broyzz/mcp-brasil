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
    "cnpj": "00000000000191",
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
    assert "não chegou a ser consultada" in texto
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


ENDERECO = {
    "cep": "01001000",
    "state": "SP",
    "city": "São Paulo",
    "neighborhood": "Sé",
    "street": "Praça da Sé",
}
BANCOS = [
    {"code": 1, "name": "BCO DO BRASIL S.A.", "fullName": "Banco do Brasil S.A."},
    {"code": 9, "name": "INTERMEDIUM", "fullName": "Intermedium"},
    {"code": 77, "name": "BANCO INTER", "fullName": "Banco Inter S.A."},
    {"code": 341, "name": "ITAÚ UNIBANCO S.A.", "fullName": "ITAÚ UNIBANCO S.A."},
    {"code": None, "name": "SELIC", "fullName": "Banco Central do Brasil - Selic"},
]
FERIADOS = [
    {"date": "2026-09-07", "name": "Independência do Brasil", "weekday": "segunda-feira"},
]


async def test_consulta_cep(criar_api: CriarApi) -> None:
    api = criar_api(httpx.Response(200, json=ENDERECO))
    erro, _, dados = await chamar(api, "consultar_cep", cep="01001-000")
    assert not erro
    assert dados["dados"] == {
        "cep": "01001-000",
        "rua": "Praça da Sé",
        "bairro": "Sé",
        "cidade": "São Paulo",
        "estado": "SP",
    }
    assert api.chamadas == ["/api/cep/v1/01001000"]


async def test_cep_da_cidade_inteira_vem_sem_rua(criar_api: CriarApi) -> None:
    api = criar_api(httpx.Response(200, json=ENDERECO | {"street": "", "neighborhood": None}))
    _, _, dados = await chamar(api, "consultar_cep", cep="01001000")
    assert dados["dados"]["rua"] is None
    assert dados["dados"]["bairro"] is None


async def test_cep_inexistente_nao_parece_falha(criar_api: CriarApi) -> None:
    api = criar_api(httpx.Response(404))
    erro, _, dados = await chamar(api, "consultar_cep", cep="00000000")
    assert not erro
    assert dados["mensagem"].startswith("O CEP 00000-000 não foi encontrado.")


@pytest.mark.parametrize(
    ("termo", "codigos"),
    [
        ("001", ["001"]),
        ("1", ["001"]),
        ("banco do brasil", ["001"]),
        ("itau", ["341"]),
        ("inter", ["077", "009"]),  # a palavra inteira vem primeiro
        ("selic", [None]),
    ],
)
async def test_busca_banco(criar_api: CriarApi, termo: str, codigos: list[str | None]) -> None:
    api = criar_api(httpx.Response(200, json=BANCOS))
    _, _, dados = await chamar(api, "buscar_banco", termo=termo)
    assert [banco["codigo"] for banco in dados["dados"]["bancos"]] == codigos


async def test_banco_inexistente(criar_api: CriarApi) -> None:
    api = criar_api(httpx.Response(200, json=BANCOS))
    erro, _, dados = await chamar(api, "buscar_banco", termo="nubank")
    assert not erro
    assert dados["encontrado"] is False


async def test_lista_longa_de_bancos_e_cortada(criar_api: CriarApi) -> None:
    api = criar_api(httpx.Response(200, json=BANCOS[:1] * 12))
    _, _, dados = await chamar(api, "buscar_banco", termo="brasil")
    assert dados["dados"]["total"] == 12
    assert len(dados["dados"]["bancos"]) == 10
    assert "mais específico" in dados["mensagem"]


async def test_lista_feriados(criar_api: CriarApi) -> None:
    api = criar_api(httpx.Response(200, json=FERIADOS))
    _, _, dados = await chamar(api, "listar_feriados", ano=2026)
    assert dados["dados"]["feriados"] == [
        {
            "data": "2026-09-07",
            "dia_da_semana": "segunda-feira",
            "nome": "Independência do Brasil",
        }
    ]


@pytest.mark.parametrize(
    ("ferramenta", "argumentos"),
    [
        ("consultar_cep", {"cep": "123"}),
        ("buscar_banco", {"termo": "x"}),
        ("listar_feriados", {"ano": 1500}),
        ("listar_feriados", {"ano": "ano que vem"}),
    ],
)
async def test_entrada_invalida_nao_chama_a_api(
    criar_api: CriarApi, ferramenta: str, argumentos: dict[str, Any]
) -> None:
    api = criar_api(httpx.Response(200, json=[]))
    erro, _, _ = await chamar(api, ferramenta, **argumentos)
    assert erro
    assert api.chamadas == []
