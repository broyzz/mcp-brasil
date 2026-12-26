from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from conftest import ApiFalsa

from mcp_brasil.cache import Cache
from mcp_brasil.consultas import TRINTA_DIAS, UM_DIA, Consultas
from mcp_brasil.erros import ServicoIndisponivel

pytestmark = pytest.mark.anyio
CriarApi = Callable[..., ApiFalsa]

RESPOSTAS: dict[str, Any] = {
    "empresa": {
        "cnpj": "00000000000191",
        "razao_social": "BANCO DO BRASIL SA",
        "descricao_situacao_cadastral": "ATIVA",
        "cnae_fiscal_descricao": "Bancos múltiplos",
        "municipio": "BRASILIA",
        "uf": "DF",
        "qsa": [{"nome_socio": "FULANA DE TAL"}],
    },
    "endereco": {
        "cep": "01001000",
        "state": "SP",
        "city": "São Paulo",
        "neighborhood": "Sé",
        "street": "Praça da Sé",
    },
    "bancos": [{"code": 1, "name": "BCO DO BRASIL S.A.", "fullName": "Banco do Brasil S.A."}],
    "feriados": [{"date": "2026-12-25", "name": "Natal", "weekday": "sexta-feira"}],
}
CASOS = [
    ("empresa", "00000000000191", UM_DIA),
    ("endereco", "01001000", TRINTA_DIAS),
    ("bancos", "001", TRINTA_DIAS),
    ("feriados", 2026, TRINTA_DIAS),
]


class Relogio:
    agora = 1000.0

    def __call__(self) -> float:
        return self.agora


@pytest.mark.parametrize(("consulta", "entrada", "validade"), CASOS)
async def test_so_a_primeira_consulta_chama_a_api_ate_vencer(
    criar_api: CriarApi, tmp_path: Path, consulta: str, entrada: Any, validade: float
) -> None:
    api = criar_api(httpx.Response(200, json=RESPOSTAS[consulta]))
    relogio = Relogio()
    consultar = getattr(Consultas(api.cliente(), Cache(tmp_path / "cache.db", relogio)), consulta)

    primeira = await consultar(entrada)
    relogio.agora += validade - 1
    assert await consultar(entrada) == primeira
    assert len(api.chamadas) == 1

    relogio.agora += 1
    assert await consultar(entrada) == primeira
    assert len(api.chamadas) == 2


async def test_cache_vale_depois_de_reiniciar(criar_api: CriarApi, tmp_path: Path) -> None:
    api = criar_api(httpx.Response(200, json=RESPOSTAS["empresa"]))
    for cnpj in ("00.000.000/0001-91", "00000000000191"):
        await Consultas(api.cliente(), Cache(tmp_path / "cache.db")).empresa(cnpj)
    assert len(api.chamadas) == 1


async def test_nao_guarda_socios_no_disco(criar_api: CriarApi, tmp_path: Path) -> None:
    api = criar_api(httpx.Response(200, json=RESPOSTAS["empresa"]))
    await Consultas(api.cliente(), Cache(tmp_path / "cache.db")).empresa("00000000000191")
    assert b"FULANA" not in (tmp_path / "cache.db").read_bytes()


async def test_nao_guarda_falha(criar_api: CriarApi, tmp_path: Path) -> None:
    falhas = [httpx.Response(500)] * 3
    api = criar_api(*falhas, httpx.Response(200, json=RESPOSTAS["endereco"]))
    consultas = Consultas(api.cliente(), Cache(tmp_path / "cache.db"))
    with pytest.raises(ServicoIndisponivel):
        await consultas.endereco("01001000")
    assert (await consultas.endereco("01001000")).encontrado


async def test_ignora_cache_de_outra_versao(criar_api: CriarApi, tmp_path: Path) -> None:
    cache = Cache(tmp_path / "cache.db")
    cache.gravar("cep/v1/01001000", '{"formato": "antigo"}', 60)
    api = criar_api(httpx.Response(200, json=RESPOSTAS["endereco"]))
    assert (await Consultas(api.cliente(), cache).endereco("01001000")).encontrado
    assert len(api.chamadas) == 1


async def test_arquivo_estragado_nao_impede_a_consulta(criar_api: CriarApi, tmp_path: Path) -> None:
    (tmp_path / "cache.db").write_bytes(b"isto nao e um banco sqlite" * 100)
    api = criar_api(httpx.Response(200, json=RESPOSTAS["endereco"]))
    consultas = Consultas(api.cliente(), Cache(tmp_path / "cache.db"))
    assert (await consultas.endereco("01001000")).encontrado
