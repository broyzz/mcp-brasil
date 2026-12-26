"""Cliente da BrasilAPI, com tempo máximo, novas tentativas e limite de frequência."""

import asyncio
import logging
import time
from typing import Any

import httpx
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    before_sleep_log,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from mcp_brasil.erros import ErroConsulta, NaoEncontrado, ServicoIndisponivel

ENDERECO = "https://brasilapi.com.br/api"
TEMPO_MAXIMO = 10.0
TENTATIVAS = 3
INTERVALO_ENTRE_CHAMADAS = 1.0
ESPERA_MAXIMA = 10.0

logger = logging.getLogger(__name__)


class _FalhaTemporaria(Exception):
    """Uma nova tentativa pode resolver: erro 5xx, 429, demora ou queda de conexão."""

    def __init__(self, motivo: str, esperar: float = 0) -> None:
        super().__init__(motivo)
        self.esperar = esperar


class ClienteBrasilAPI:
    def __init__(
        self,
        transporte: httpx.AsyncBaseTransport | None = None,
        tempo_maximo: float = TEMPO_MAXIMO,
        intervalo: float = INTERVALO_ENTRE_CHAMADAS,
        espera_inicial: float = 1.0,
    ) -> None:
        self._http = httpx.AsyncClient(
            transport=transporte, timeout=tempo_maximo, headers={"User-Agent": "mcp-brasil"}
        )
        self._tempo_maximo = tempo_maximo
        self._intervalo = intervalo
        self._espera = wait_exponential(multiplier=espera_inicial, max=ESPERA_MAXIMA)
        self._fila = asyncio.Lock()
        self._proxima_chamada = 0.0

    async def fechar(self) -> None:
        await self._http.aclose()

    async def buscar(self, caminho: str) -> Any:
        """Devolve o JSON do caminho pedido, ou lança um ErroConsulta com a explicação."""
        tentativas = AsyncRetrying(
            stop=stop_after_attempt(TENTATIVAS),
            wait=self._calcular_espera,
            retry=retry_if_exception_type(_FalhaTemporaria),
            before_sleep=before_sleep_log(logger, logging.WARNING),
            reraise=True,
        )
        try:
            return await tentativas(self._chamar, caminho)
        except _FalhaTemporaria as falha:
            raise ServicoIndisponivel(
                f"A BrasilAPI não respondeu direito após {TENTATIVAS} tentativas ({falha}). "
                "O dado informado pode estar certo. Sugira ao usuário tentar de novo mais tarde."
            ) from falha

    async def _chamar(self, caminho: str) -> Any:
        await self._respeitar_frequencia()
        try:
            async with asyncio.timeout(self._tempo_maximo):
                resposta = await self._http.get(f"{ENDERECO}/{caminho}")
        except (TimeoutError, httpx.TimeoutException) as erro:
            raise _FalhaTemporaria(f"passou de {self._tempo_maximo:g} segundos") from erro
        except httpx.TransportError as erro:
            raise _FalhaTemporaria("falha de conexão") from erro

        if resposta.status_code == 429 or resposta.is_server_error:
            raise _FalhaTemporaria(f"erro {resposta.status_code}", _ler_retry_after(resposta))
        if resposta.status_code == 404:
            raise NaoEncontrado("O dado não foi encontrado na BrasilAPI.")
        if not resposta.is_success:
            raise ErroConsulta(
                f"A BrasilAPI recusou a consulta (código {resposta.status_code}). "
                "Repetir a mesma consulta não vai resolver."
            )
        try:
            return resposta.json()
        except ValueError as erro:
            raise ErroConsulta("A BrasilAPI devolveu uma resposta que não é JSON.") from erro

    async def _respeitar_frequencia(self) -> None:
        """Mantém um intervalo mínimo entre chamadas, mesmo quando chegam juntas."""
        async with self._fila:
            espera = self._proxima_chamada - time.monotonic()
            if espera > 0:
                await asyncio.sleep(espera)
            self._proxima_chamada = time.monotonic() + self._intervalo

    def _calcular_espera(self, estado: RetryCallState) -> float:
        falha = estado.outcome.exception() if estado.outcome else None
        pedida = falha.esperar if isinstance(falha, _FalhaTemporaria) else 0
        return max(self._espera(estado), min(pedida, ESPERA_MAXIMA))


def _ler_retry_after(resposta: httpx.Response) -> float:
    """Lê os segundos de espera pedidos pelo servidor. Zero se não houver ou se for data."""
    valor = resposta.headers.get("Retry-After", "")
    return float(valor) if valor.isascii() and valor.isdigit() else 0
