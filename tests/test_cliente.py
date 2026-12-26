import asyncio
import time
from collections.abc import Callable

import httpx
import pytest
from conftest import ApiFalsa

from mcp_brasil.cliente import ClienteBrasilAPI
from mcp_brasil.erros import ErroConsulta, NaoEncontrado, ServicoIndisponivel

pytestmark = pytest.mark.anyio
CriarApi = Callable[..., ApiFalsa]


async def test_devolve_o_json(criar_api: CriarApi) -> None:
    api = criar_api(httpx.Response(200, json={"ok": True}))
    assert await api.cliente().buscar("banks/v1") == {"ok": True}
    assert api.chamadas == ["/api/banks/v1"]


@pytest.mark.parametrize(
    "falha",
    [
        httpx.Response(500),
        httpx.Response(429),
        httpx.ConnectError("sem rede"),
        httpx.ReadTimeout("demorou"),
    ],
)
async def test_erro_temporario_seguido_de_sucesso(
    criar_api: CriarApi, falha: httpx.Response | Exception
) -> None:
    api = criar_api(falha, httpx.Response(200, json="certo"))
    assert await api.cliente().buscar("x") == "certo"
    assert len(api.chamadas) == 2


async def test_desiste_depois_de_tres_tentativas(criar_api: CriarApi) -> None:
    api = criar_api(httpx.Response(503))
    with pytest.raises(ServicoIndisponivel, match="3 tentativas.*503"):
        await api.cliente().buscar("x")
    assert len(api.chamadas) == 3


async def test_404_nao_tem_nova_tentativa(criar_api: CriarApi) -> None:
    api = criar_api(httpx.Response(404))
    with pytest.raises(NaoEncontrado):
        await api.cliente().buscar("x")
    assert len(api.chamadas) == 1


@pytest.mark.parametrize(
    "resposta", [httpx.Response(400), httpx.Response(302), httpx.Response(200, text="<html>")]
)
async def test_resposta_inesperada_nao_tem_nova_tentativa(
    criar_api: CriarApi, resposta: httpx.Response
) -> None:
    api = criar_api(resposta)
    with pytest.raises(ErroConsulta):
        await api.cliente().buscar("x")
    assert len(api.chamadas) == 1


async def test_respeita_o_tempo_maximo_total() -> None:
    async def lento(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(5)
        return httpx.Response(200)

    cliente = ClienteBrasilAPI(
        httpx.MockTransport(lento), tempo_maximo=0.01, intervalo=0, espera_inicial=0
    )
    with pytest.raises(ServicoIndisponivel, match="segundos"):
        await cliente.buscar("x")


async def test_respeita_o_retry_after(criar_api: CriarApi) -> None:
    api = criar_api(
        httpx.Response(429, headers={"Retry-After": "1"}), httpx.Response(200, json="certo")
    )
    inicio = time.monotonic()
    assert await api.cliente().buscar("x") == "certo"
    assert time.monotonic() - inicio >= 0.95


async def test_limita_a_frequencia_de_chamadas_simultaneas(criar_api: CriarApi) -> None:
    api = criar_api(httpx.Response(200, json=1))
    cliente = ClienteBrasilAPI(httpx.MockTransport(api), intervalo=0.05)
    inicio = time.monotonic()
    await asyncio.gather(*(cliente.buscar("x") for _ in range(3)))
    assert time.monotonic() - inicio >= 0.09
