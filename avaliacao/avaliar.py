"""Mede se o modelo escolhe a ferramenta e os argumentos certos.

Uso: uv run python -m avaliacao.avaliar   (precisa de GEMINI_API_KEY no .env)

O modelo recebe as descrições reais do servidor MCP. As ferramentas não são executadas:
só a primeira decisão do modelo é avaliada.

As perguntas vão uma por vez, dentro do limite por minuto. Se a cota do dia acabar ou o Gemini
sair do ar, as respostas obtidas ficam guardadas e o mesmo comando continua de onde parou.
"""

import asyncio
import io
import json
import re
import sys
import time
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from mcp import Client
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from tenacity import (
    AsyncRetrying,
    RetryCallState,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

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
PROGRESSO = PASTA / ".progresso.json"
ENDERECO = "https://generativelanguage.googleapis.com/v1beta/interactions"
META = 27
SEM_FERRAMENTA = "nenhuma"
TENTATIVAS = 6
ESPERA_MAXIMA = 60.0

# Códigos de https://aistudio.google.com/docs/api-errors
COTA_DO_DIA = "quota_exceeded"
ERROS_DO_MODELO = {
    "malformed_function_call",
    "malformed_tool_call",
    "unexpected_tool_call",
    "too_many_tool_calls",
}
BLOQUEIOS = {
    "safety",
    "recitation",
    "language",
    "prohibited_content",
    "spii",
    "blocklist",
    "content_blocked",
}

# O argumento de cada ferramenta e como igualar formas diferentes do mesmo valor.
ARGUMENTOS: dict[str, tuple[str, Callable[[Any], Any]]] = {
    "consultar_cnpj": ("cnpj", normalizar_cnpj),
    "consultar_cep": ("cep", normalizar_cep),
    "buscar_banco": ("termo", normalizar_termo_de_banco),
    "listar_feriados": ("ano", validar_ano),
}


class Configuracao(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8-sig", extra="ignore"
    )

    gemini_api_key: str = ""
    gemini_model: str = "gemini-helium"
    gemini_por_minuto: int = Field(default=10, gt=0)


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
    erro_do_modelo: str | None = None
    falha: str | None = None
    momento: datetime | None = None


class Progresso(BaseModel):
    """Respostas já obtidas. Só valem para o mesmo modelo e as mesmas ferramentas."""

    modelo: str
    ferramentas: list[dict[str, Any]]
    resultados: list[Resultado] = []


class FalhaDaPergunta(Exception):
    """Esta pergunta ficou sem resposta, mas as outras podem funcionar."""


class FalhaGeral(Exception):
    """As próximas perguntas falhariam também: chave, cota, modelo ou serviço fora do ar."""


class ErroDoModelo(Exception):
    """O modelo respondeu com uma chamada de ferramenta defeituosa. Conta como erro dele."""


class _FalhaTemporaria(Exception):
    def __init__(self, motivo: str, esperar: float = 0) -> None:
        super().__init__(motivo)
        self.esperar = esperar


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


class Gemini:
    def __init__(
        self,
        http: httpx.AsyncClient,
        configuracao: Configuracao,
        dormir: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._http = http
        self._configuracao = configuracao
        self._dormir = dormir
        self._intervalo = 60 / configuracao.gemini_por_minuto
        self._proxima_chamada = 0.0
        self._espera = wait_exponential(multiplier=5, max=ESPERA_MAXIMA)

    async def escolher(self, pergunta: str, ferramentas: list[dict[str, Any]]) -> list[Chamada]:
        tentativas = AsyncRetrying(
            stop=stop_after_attempt(TENTATIVAS),
            wait=self._calcular_espera,
            retry=retry_if_exception_type(_FalhaTemporaria),
            sleep=self._dormir,
            reraise=True,
        )
        try:
            return await tentativas(self._chamar, pergunta, ferramentas)
        except _FalhaTemporaria as falha:
            raise FalhaGeral(f"{falha}, mesmo após {TENTATIVAS} tentativas") from falha

    async def _chamar(self, pergunta: str, ferramentas: list[dict[str, Any]]) -> list[Chamada]:
        await self._respeitar_limite()
        try:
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
        except httpx.TransportError as erro:
            raise _FalhaTemporaria(f"falha de conexão ({type(erro).__name__})") from erro
        if not resposta.is_success:
            raise _interpretar_erro(resposta)
        return _ler_chamadas(resposta)

    async def _respeitar_limite(self) -> None:
        espera = self._proxima_chamada - time.monotonic()
        if espera > 0:
            await self._dormir(espera)
        self._proxima_chamada = time.monotonic() + self._intervalo

    def _calcular_espera(self, estado: RetryCallState) -> float:
        falha = estado.outcome.exception() if estado.outcome else None
        pedida = falha.esperar if isinstance(falha, _FalhaTemporaria) else 0
        return max(self._espera(estado), min(pedida, ESPERA_MAXIMA))


def _interpretar_erro(resposta: httpx.Response) -> Exception:
    """Decide se vale repetir, pular a pergunta ou parar a avaliação.

    Há dois formatos: o documentado e o geral do Google, que chega dentro de uma lista, com o
    status HTTP no lugar do código e os detalhes da cota à parte.
    """
    try:
        corpo = resposta.json()
        erro = (corpo[0] if isinstance(corpo, list) else corpo)["error"]
        codigo, mensagem = str(erro["code"]), str(erro["message"])
    except (LookupError, TypeError, ValueError):
        codigo, mensagem = "", ""
    motivo = f"erro {resposta.status_code} do Gemini" + (f" ({codigo})" if codigo else "")
    if codigo in ERROS_DO_MODELO:
        return ErroDoModelo(codigo)
    if codigo in BLOQUEIOS:
        return FalhaDaPergunta(motivo)
    if codigo == COTA_DO_DIA or (resposta.status_code == 429 and "PerDay" in resposta.text):
        return FalhaGeral(f"{motivo}: a cota do dia acabou e volta à meia-noite do Pacífico")
    if resposta.status_code in (408, 429) or resposta.is_server_error:
        return _FalhaTemporaria(motivo, _ler_espera_pedida(resposta))
    return FalhaGeral(f"{motivo}: {mensagem}" if mensagem else motivo)


def _ler_espera_pedida(resposta: httpx.Response) -> float:
    """Segundos pedidos no cabeçalho Retry-After ou no campo retryDelay. Zero se não houver."""
    cabecalho = re.fullmatch(r"[0-9]+", resposta.headers.get("Retry-After", ""))
    corpo = re.search(r'"retryDelay":\s*"([0-9.]+)s"', resposta.text)
    if cabecalho:
        return float(cabecalho[0])
    return float(corpo[1]) if corpo else 0


def _ler_chamadas(resposta: httpx.Response) -> list[Chamada]:
    """Uma resposta vazia ou interrompida é falha. Não pode contar como "não usou ferramenta"."""
    try:
        corpo = resposta.json()
        situacao = corpo.get("status", "completed")
        passos = corpo.get("steps", [])
        tipos = {passo["type"] for passo in passos}
        chamadas = [Chamada(**passo) for passo in passos if passo["type"] == "function_call"]
    except (AttributeError, KeyError, TypeError, ValueError) as erro:
        raise FalhaDaPergunta("resposta do Gemini em formato inesperado") from erro
    if situacao not in ("completed", "requires_action"):
        raise FalhaDaPergunta(f"o Gemini não concluiu a resposta (status {situacao})")
    if not tipos & {"function_call", "model_output"}:
        raise FalhaDaPergunta("resposta vazia do Gemini")
    return chamadas


def ler_progresso(arquivo: Path, modelo: str, ferramentas: list[dict[str, Any]]) -> Progresso:
    novo = Progresso(modelo=modelo, ferramentas=ferramentas)
    try:
        salvo = Progresso.model_validate_json(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return novo
    mesma_avaliacao = (salvo.modelo, salvo.ferramentas) == (modelo, ferramentas)
    return salvo if mesma_avaliacao else novo


def _salvar_progresso(arquivo: Path, progresso: Progresso) -> None:
    temporario = arquivo.with_suffix(".tmp")
    temporario.write_text(progresso.model_dump_json(), encoding="utf-8")
    temporario.replace(arquivo)  # uma interrupção não deixa o arquivo pela metade


async def avaliar(
    gemini: Gemini, perguntas: list[Pergunta], modelo: str, arquivo: Path = PROGRESSO
) -> list[Resultado]:
    ferramentas = await descrever_ferramentas()
    progresso = ler_progresso(arquivo, modelo, ferramentas)
    resultados = []
    parada: str | None = None
    for numero, pergunta in enumerate(perguntas, start=1):
        # Respostas erradas também são reaproveitadas: repetir até acertar falsearia o resultado.
        resultado = next((r for r in progresso.resultados if r.pergunta == pergunta), None)
        if resultado is None and parada is None:
            try:
                resultado = corrigir(
                    pergunta, await gemini.escolher(pergunta.pergunta, ferramentas)
                )
            except ErroDoModelo as erro:
                resultado = Resultado(pergunta=pergunta, erro_do_modelo=str(erro))
            except FalhaDaPergunta as erro:
                resultado = Resultado(pergunta=pergunta, falha=str(erro))
            except FalhaGeral as erro:
                parada = str(erro)
                resultado = Resultado(pergunta=pergunta, falha=parada)
            if resultado.falha is None:
                resultado.momento = datetime.now()
                progresso.resultados.append(resultado)
                _salvar_progresso(arquivo, progresso)
            print(f"[{numero}/{len(perguntas)}] {resultado.falha or 'respondida'}", file=sys.stderr)
        resultados.append(resultado or Resultado(pergunta=pergunta, falha="não enviada"))
    return resultados


def montar_relatorio(
    resultados: list[Resultado], modelo: str, revisao: str, momento: datetime
) -> str:
    falhas = [resultado for resultado in resultados if resultado.falha]
    certos = sum(resultado.tudo_certo for resultado in resultados)
    momentos = [resultado.momento for resultado in resultados if resultado.momento]
    inicio = min(momentos, default=momento)
    linhas = [
        "# Avaliação da escolha de ferramentas",
        "",
        f"- Data: {momento:%d/%m/%Y %H:%M}",
        f"- Primeira resposta: {inicio:%d/%m/%Y %H:%M}",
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
    obtido = resultado.falha or resultado.erro_do_modelo or ", ".join(chamadas) or SEM_FERRAMENTA
    return f"- {resultado.pergunta.pergunta} Esperado: `{esperado}`. Obtido: `{obtido}`."


async def main() -> None:
    for saida in (sys.stdout, sys.stderr):
        if isinstance(saida, io.TextIOWrapper):
            saida.reconfigure(errors="replace")  # o terminal do Windows pode não ter o caractere
    configuracao = Configuracao()
    modelo = configuracao.gemini_model
    if not configuracao.gemini_api_key:
        sys.exit("Falta GEMINI_API_KEY no .env. Crie a chave em https://aistudio.google.com/apikey")
    conjunto = ler_perguntas()
    async with httpx.AsyncClient(timeout=60) as http:
        resultados = await avaliar(
            Gemini(http, configuracao), conjunto.perguntas, modelo, PROGRESSO
        )
    momento = datetime.now()
    relatorio = montar_relatorio(resultados, modelo, conjunto.revisao, momento)
    print(relatorio)
    if any(resultado.falha for resultado in resultados):
        sys.exit(
            "Avaliação incompleta, relatório não salvo. As respostas obtidas estão guardadas: "
            "rode o mesmo comando de novo para continuar."
        )
    arquivo = PASTA / "resultados" / f"{momento:%Y-%m-%d-%H%M}-{Path(modelo).name}.md"
    arquivo.write_text(relatorio, encoding="utf-8")
    PROGRESSO.unlink(missing_ok=True)
    print(f"Relatório salvo em {arquivo}")


if __name__ == "__main__":
    asyncio.run(main())
