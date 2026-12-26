"""Mede se o modelo escolhe a ferramenta e os argumentos certos.

Uso: uv run python -m avaliacao.avaliar   (precisa de GEMINI_API_KEY no .env)

O modelo recebe as descrições reais do servidor MCP. As ferramentas não são executadas:
só a primeira decisão do modelo é avaliada.
"""

import asyncio
import json
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from mcp import Client
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from mcp_brasil.cliente import ClienteBrasilAPI
from mcp_brasil.consultas import Consultas
from mcp_brasil.erros import EntradaInvalida
from mcp_brasil.servidor import criar_servidor
from mcp_brasil.validacao import (
    normalizar_cep,
    normalizar_cnpj,
    normalizar_termo_de_banco,
    validar_ano,
)

PASTA = Path(__file__).parent
ENDERECO = "https://generativelanguage.googleapis.com/v1beta/interactions"
META = 27
SEM_FERRAMENTA = "nenhuma"

# O argumento de cada ferramenta e como igualar formas diferentes do mesmo valor.
ARGUMENTOS: dict[str, tuple[str, Callable[[Any], Any]]] = {
    "consultar_cnpj": ("cnpj", normalizar_cnpj),
    "consultar_cep": ("cep", normalizar_cep),
    "buscar_banco": ("termo", normalizar_termo_de_banco),
    "listar_feriados": ("ano", validar_ano),
}


class Configuracao(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gemini_api_key: str = ""
    gemini_model: str = "gemini-helium"
    gemini_simultaneas: int = 5


class Pergunta(BaseModel):
    pergunta: str
    ferramenta: str | None
    aceitos: list[str | int]


class Conjunto(BaseModel):
    revisao: str
    perguntas: list[Pergunta]


class Chamada(BaseModel):
    name: str
    arguments: dict[str, Any]


class Resultado(BaseModel):
    pergunta: Pergunta
    chamadas: list[Chamada] = []
    ferramenta_certa: bool = False
    tudo_certo: bool = False
    falha: str | None = None


def ler_perguntas() -> Conjunto:
    return Conjunto.model_validate_json((PASTA / "perguntas.json").read_text(encoding="utf-8"))


def corrigir(pergunta: Pergunta, chamadas: list[Chamada]) -> Resultado:
    """Certo é chamar só a ferramenta esperada, uma vez, ou nenhuma quando não precisa."""
    esperadas = [pergunta.ferramenta] if pergunta.ferramenta else []
    ferramenta_certa = [chamada.name for chamada in chamadas] == esperadas
    return Resultado(
        pergunta=pergunta,
        chamadas=chamadas,
        ferramenta_certa=ferramenta_certa,
        tudo_certo=ferramenta_certa
        and all(_argumento_certo(chamada, pergunta.aceitos) for chamada in chamadas),
    )


def _argumento_certo(chamada: Chamada, aceitos: list[str | int]) -> bool:
    nome, normalizar = ARGUMENTOS[chamada.name]
    if set(chamada.arguments) != {nome}:
        return False
    try:
        return normalizar(chamada.arguments[nome]) in aceitos
    except (EntradaInvalida, TypeError):
        return False


async def descrever_ferramentas() -> list[dict[str, Any]]:
    """Pergunta ao próprio servidor MCP quais são as ferramentas."""
    async with Client(criar_servidor(Consultas(ClienteBrasilAPI()))) as cliente:
        ferramentas = (await cliente.list_tools()).tools
    return [
        {
            "type": "function",
            "name": ferramenta.name,
            "description": ferramenta.description,
            "parameters": ferramenta.input_schema,
        }
        for ferramenta in ferramentas
    ]


def _e_temporario(erro: BaseException) -> bool:
    if isinstance(erro, httpx.HTTPStatusError):
        return erro.response.status_code == 429 or erro.response.is_server_error
    return isinstance(erro, httpx.TransportError)


class Gemini:
    def __init__(self, http: httpx.AsyncClient, configuracao: Configuracao) -> None:
        self._http = http
        self._configuracao = configuracao
        self._vagas = asyncio.Semaphore(configuracao.gemini_simultaneas)

    @retry(
        retry=retry_if_exception(_e_temporario),
        stop=stop_after_attempt(6),
        wait=wait_exponential(multiplier=2, max=30),
        reraise=True,
    )
    async def escolher(self, pergunta: str, ferramentas: list[dict[str, Any]]) -> list[Chamada]:
        async with self._vagas:
            resposta = await self._http.post(
                ENDERECO,
                headers={"x-goog-api-key": self._configuracao.gemini_api_key},
                json={
                    "model": self._configuracao.gemini_model,
                    "store": False,
                    "input": pergunta,
                    "tools": ferramentas,
                },
            )
        resposta.raise_for_status()
        passos = resposta.json()["steps"]
        return [Chamada(**passo) for passo in passos if passo["type"] == "function_call"]


async def avaliar(gemini: Gemini, perguntas: list[Pergunta]) -> list[Resultado]:
    ferramentas = await descrever_ferramentas()

    async def avaliar_uma(pergunta: Pergunta) -> Resultado:
        try:
            return corrigir(pergunta, await gemini.escolher(pergunta.pergunta, ferramentas))
        except httpx.HTTPStatusError as erro:
            motivo = f"erro {erro.response.status_code} do Gemini"
        except (httpx.TransportError, KeyError, ValueError) as erro:
            motivo = type(erro).__name__
        return Resultado(pergunta=pergunta, falha=motivo)

    return await asyncio.gather(*(avaliar_uma(pergunta) for pergunta in perguntas))


def montar_relatorio(
    resultados: list[Resultado], modelo: str, revisao: str, momento: datetime
) -> str:
    falhas = [resultado for resultado in resultados if resultado.falha]
    certos = sum(resultado.tudo_certo for resultado in resultados)
    linhas = [
        "# Avaliação da escolha de ferramentas",
        "",
        f"- Data: {momento:%d/%m/%Y %H:%M}",
        f"- Modelo: `{modelo}`",
        f"- Perguntas: {len(resultados)} ({revisao})",
        f"- Ferramenta e argumentos certos: **{certos} de {len(resultados)}** (meta: {META})",
    ]
    if falhas:
        linhas.append(
            f"- **Avaliação incompleta:** {len(falhas)} pergunta(s) sem resposta do modelo."
        )
    linhas += [
        "",
        "## Acertos por ferramenta",
        "",
        "| Ferramenta esperada | Perguntas | Ferramenta certa | Ferramenta e argumentos certos |",
        "| --- | --- | --- | --- |",
    ]
    for ferramenta in [*ARGUMENTOS, None]:
        grupo = [r for r in resultados if r.pergunta.ferramenta == ferramenta]
        linhas.append(
            f"| {ferramenta or SEM_FERRAMENTA} | {len(grupo)} "
            f"| {sum(r.ferramenta_certa for r in grupo)} | {sum(r.tudo_certo for r in grupo)} |"
        )
    linhas += ["", "## Erros", ""]
    erros = [resultado for resultado in resultados if not resultado.tudo_certo]
    linhas += [_descrever_erro(resultado) for resultado in erros] or ["Nenhum."]
    return "\n".join(linhas) + "\n"


def _descrever_erro(resultado: Resultado) -> str:
    esperado = resultado.pergunta.ferramenta or SEM_FERRAMENTA
    chamadas = [
        f"{chamada.name}({json.dumps(chamada.arguments, ensure_ascii=False)})"
        for chamada in resultado.chamadas
    ]
    obtido = resultado.falha or ", ".join(chamadas) or SEM_FERRAMENTA
    return f"- {resultado.pergunta.pergunta} Esperado: `{esperado}`. Obtido: `{obtido}`."


async def main() -> None:
    configuracao = Configuracao()
    if not configuracao.gemini_api_key:
        sys.exit("Falta GEMINI_API_KEY no .env. Crie a chave em https://aistudio.google.com/apikey")
    conjunto = ler_perguntas()
    async with httpx.AsyncClient(timeout=60) as http:
        resultados = await avaliar(Gemini(http, configuracao), conjunto.perguntas)
    momento = datetime.now()
    relatorio = montar_relatorio(resultados, configuracao.gemini_model, conjunto.revisao, momento)
    arquivo = (
        PASTA / "resultados" / f"{momento:%Y-%m-%d-%H%M}-{Path(configuracao.gemini_model).name}.md"
    )
    arquivo.write_text(relatorio, encoding="utf-8")
    print(relatorio)
    print(f"Relatório salvo em {arquivo}")
    if any(resultado.falha for resultado in resultados):
        sys.exit("Avaliação incompleta: não publique este resultado. Rode de novo.")


if __name__ == "__main__":
    asyncio.run(main())
