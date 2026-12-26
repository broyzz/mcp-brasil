from collections.abc import Callable

import httpx
import pytest

from mcp_brasil.cliente import ClienteBrasilAPI

Resposta = httpx.Response | Exception


class ApiFalsa:
    """Substitui a BrasilAPI: devolve as respostas em ordem e guarda os caminhos chamados.

    A última resposta se repete se houver mais chamadas do que respostas.
    """

    def __init__(self, *respostas: Resposta) -> None:
        self.respostas = list(respostas)
        self.chamadas: list[str] = []

    def __call__(self, pedido: httpx.Request) -> httpx.Response:
        self.chamadas.append(pedido.url.path)
        resposta = self.respostas[min(len(self.chamadas), len(self.respostas)) - 1]
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    def cliente(self) -> ClienteBrasilAPI:
        """Cliente real, sem internet e sem esperas."""
        return ClienteBrasilAPI(httpx.MockTransport(self), intervalo=0, espera_inicial=0)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def criar_api() -> Callable[..., ApiFalsa]:
    return ApiFalsa
