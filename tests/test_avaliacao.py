"""Testa a correção e o relatório com o Gemini simulado. Não prova que a integração funciona."""

import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
import pytest

from avaliacao import avaliar as modulo
from avaliacao.avaliar import (
    ARGUMENTOS,
    TENTATIVAS,
    Chamada,
    Configuracao,
    Conjunto,
    Gemini,
    Pergunta,
    Resultado,
    avaliar,
    corrigir,
    ler_perguntas,
    montar_relatorio,
)

CEP = Pergunta(pergunta="CEP?", ferramenta="consultar_cep", aceitos=["01001000"])
NENHUMA = Pergunta(pergunta="Oi", ferramenta=None, aceitos=[])


def test_conjunto_tem_30_perguntas_validas() -> None:
    perguntas = ler_perguntas().perguntas
    assert len(perguntas) == len({pergunta.pergunta for pergunta in perguntas}) == 30
    assert set(Counter(pergunta.ferramenta for pergunta in perguntas)) == {*ARGUMENTOS, None}
    for pergunta in perguntas:
        if pergunta.ferramenta:
            _, normalizar = ARGUMENTOS[pergunta.ferramenta]
            assert [normalizar(aceito) for aceito in pergunta.aceitos] == pergunta.aceitos
            assert pergunta.aceitos


@pytest.mark.parametrize(
    ("pergunta", "chamadas", "ferramenta_certa", "tudo_certo"),
    [
        (CEP, [("consultar_cep", {"cep": "01001-000"})], True, True),
        (CEP, [("consultar_cep", {"cep": "01001-001"})], True, False),
        (CEP, [("consultar_cep", {"cep": 1001000})], True, False),
        (CEP, [("consultar_cep", {})], True, False),
        (CEP, [("consultar_cnpj", {"cnpj": "1"})], False, False),
        (CEP, [("consultar_cep", {"cep": "01001000"})] * 2, False, False),
        (CEP, [], False, False),
        (NENHUMA, [], True, True),
        (NENHUMA, [("listar_feriados", {"ano": 2026})], False, False),
    ],
)
def test_corrige(
    pergunta: Pergunta,
    chamadas: list[tuple[str, dict[str, Any]]],
    ferramenta_certa: bool,
    tudo_certo: bool,
) -> None:
    resultado = corrigir(pergunta, [Chamada(name=n, arguments=a) for n, a in chamadas])
    assert (resultado.ferramenta_certa, resultado.tudo_certo) == (ferramenta_certa, tudo_certo)


OUTRO_CEP = Pergunta(pergunta="Outro CEP?", ferramenta="consultar_cep", aceitos=["20040002"])
CHAMADA_CEP = {
    "type": "function_call",
    "id": "1",
    "name": "consultar_cep",
    "arguments": {"cep": "01001-000"},
}
TEXTO = {"type": "model_output", "content": []}


def ok(*passos: dict[str, Any], status: str = "completed") -> httpx.Response:
    return httpx.Response(200, json={"status": status, "steps": passos})


def erro(status: int, codigo: str, **cabecalhos: str) -> httpx.Response:
    corpo = {"error": {"code": codigo, "message": "detalhe"}}
    return httpx.Response(status, json=corpo, headers=cabecalhos)


def erro_geral(status: int, **detalhes: Any) -> httpx.Response:
    """O outro formato de erro, visto na API real com uma chave inválida."""
    corpo = {"code": status, "message": "detalhe", "status": "X", "details": [detalhes]}
    return httpx.Response(status, json=[{"error": corpo}])


class GeminiSimulado:
    """Devolve as respostas na ordem e guarda os pedidos e as pausas, sem esperar de verdade."""

    def __init__(self, *respostas: httpx.Response | Exception, por_minuto: int = 10**9) -> None:
        self.respostas = list(respostas)
        self.pedidos: list[dict[str, Any]] = []
        self.pausas: list[float] = []
        self.por_minuto = por_minuto

    def _responder(self, pedido: httpx.Request) -> httpx.Response:
        self.pedidos.append(json.loads(pedido.content))
        resposta = self.respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    async def _dormir(self, segundos: float) -> None:
        self.pausas.append(segundos)

    async def avaliar(
        self, perguntas: list[Pergunta], arquivo: Path, modelo: str = "simulado"
    ) -> list[Resultado]:
        configuracao = Configuracao(gemini_api_key="teste", gemini_por_minuto=self.por_minuto)
        async with httpx.AsyncClient(transport=httpx.MockTransport(self._responder)) as http:
            gemini = Gemini(http, configuracao, self._dormir)
            return await avaliar(gemini, perguntas, modelo, arquivo)


@pytest.fixture
def progresso(tmp_path: Path) -> Path:
    return tmp_path / "progresso.json"


@pytest.mark.anyio
async def test_avaliacao_completa_com_gemini_simulado(progresso: Path) -> None:
    simulado = GeminiSimulado(ok(CHAMADA_CEP, status="requires_action"), ok(TEXTO), ok(CHAMADA_CEP))
    resultados = await simulado.avaliar([CEP, NENHUMA, OUTRO_CEP], progresso)

    assert {ferramenta["name"] for ferramenta in simulado.pedidos[0]["tools"]} == set(ARGUMENTOS)
    relatorio = montar_relatorio(resultados, "simulado", "teste", datetime(2026, 1, 1))
    assert "**2 de 3**" in relatorio
    assert "| consultar_cep | 2 | 2 | 1 |" in relatorio
    assert "Avaliação incompleta" not in relatorio


@pytest.mark.anyio
@pytest.mark.parametrize(
    "falha",
    [
        erro(429, "rate_limit_exceeded"),
        erro(503, "service_unavailable"),
        erro(408, "request_timeout"),
        httpx.Response(502, text="<html>"),
        httpx.ReadTimeout("demorou"),
    ],
)
async def test_falha_temporaria_tenta_de_novo(
    falha: httpx.Response | Exception, progresso: Path
) -> None:
    simulado = GeminiSimulado(falha, ok(CHAMADA_CEP))
    resultados = await simulado.avaliar([CEP], progresso)
    assert resultados[0].tudo_certo
    assert max(simulado.pausas) == 5


@pytest.mark.anyio
@pytest.mark.parametrize(
    "limite",
    [httpx.Response(429, headers={"Retry-After": "37"}), erro_geral(429, retryDelay="37s")],
)
async def test_respeita_a_espera_pedida(limite: httpx.Response, progresso: Path) -> None:
    simulado = GeminiSimulado(limite, ok(CHAMADA_CEP))
    await simulado.avaliar([CEP], progresso)
    assert 37 in simulado.pausas


@pytest.mark.anyio
async def test_espera_entre_perguntas_para_respeitar_o_limite(progresso: Path) -> None:
    simulado = GeminiSimulado(ok(CHAMADA_CEP), ok(TEXTO), por_minuto=10)
    await simulado.avaliar([CEP, NENHUMA], progresso)
    assert simulado.pausas == [pytest.approx(6, abs=1)]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "respostas",
    [
        [erro(429, "quota_exceeded")],
        [erro_geral(429, quotaId="RequestsPerDay-FreeTier", retryDelay="37s")],
        [erro(400, "invalid_request")],
        [erro_geral(400, reason="API_KEY_INVALID")],
        [erro(401, "authentication")],
        [erro(404, "model_not_found")],
        [erro(503, "service_unavailable")] * TENTATIVAS,
    ],
)
async def test_falha_geral_para_e_a_proxima_execucao_continua(
    respostas: list[httpx.Response], progresso: Path
) -> None:
    perguntas = [CEP, NENHUMA, OUTRO_CEP]
    primeira = GeminiSimulado(ok(CHAMADA_CEP), *respostas)
    resultados = await primeira.avaliar(perguntas, progresso)
    assert len(primeira.pedidos) == 1 + len(respostas)
    assert [resultado.falha is None for resultado in resultados] == [True, False, False]
    relatorio = montar_relatorio(resultados, "simulado", "teste", datetime(2026, 1, 1))
    assert "Avaliação incompleta:** 2 pergunta(s)" in relatorio

    segunda = GeminiSimulado(ok(TEXTO), ok(CHAMADA_CEP))
    resultados = await segunda.avaliar(perguntas, progresso)
    assert [pedido["input"] for pedido in segunda.pedidos] == ["Oi", "Outro CEP?"]
    assert [resultado.tudo_certo for resultado in resultados] == [True, True, False]

    # Tudo respondido: nem a resposta errada é perguntada de novo.
    assert await GeminiSimulado().avaliar(perguntas, progresso) == resultados


@pytest.mark.anyio
async def test_progresso_de_outro_modelo_ou_estragado_e_ignorado(progresso: Path) -> None:
    await GeminiSimulado(ok(CHAMADA_CEP)).avaliar([CEP], progresso)
    outro = GeminiSimulado(ok(CHAMADA_CEP))
    await outro.avaliar([CEP], progresso, modelo="outro")
    assert len(outro.pedidos) == 1

    progresso.write_text("{", encoding="utf-8")
    estragado = GeminiSimulado(ok(CHAMADA_CEP))
    await estragado.avaliar([CEP], progresso)
    assert len(estragado.pedidos) == 1


@pytest.mark.anyio
@pytest.mark.parametrize(
    "resposta",
    [
        ok(),
        ok({"type": "thought"}),
        ok(TEXTO, status="incomplete"),
        ok(status="failed"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"steps": None}),
        httpx.Response(200, text="não é JSON"),
        erro(400, "safety"),
    ],
)
async def test_resposta_ruim_nao_conta_como_acerto(
    resposta: httpx.Response, progresso: Path
) -> None:
    resultados = await GeminiSimulado(resposta, ok(CHAMADA_CEP)).avaliar([NENHUMA, CEP], progresso)
    assert resultados[0].falha
    assert not resultados[0].tudo_certo
    assert resultados[1].tudo_certo


@pytest.mark.anyio
async def test_chamada_defeituosa_conta_como_erro_do_modelo(progresso: Path) -> None:
    simulado = GeminiSimulado(erro(400, "malformed_function_call"))
    resultados = await simulado.avaliar([CEP], progresso)
    assert (resultados[0].falha, resultados[0].tudo_certo) == (None, False)
    relatorio = montar_relatorio(resultados, "simulado", "teste", datetime(2026, 1, 1))
    assert "Obtido: `malformed_function_call`" in relatorio
    assert "Avaliação incompleta" not in relatorio


@pytest.mark.anyio
async def test_comando_so_salva_relatorio_completo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "resultados").mkdir()
    monkeypatch.setenv("GEMINI_API_KEY", "teste")
    monkeypatch.setenv("GEMINI_POR_MINUTO", "1000000")
    conjunto = Conjunto(revisao="teste", perguntas=[CEP, NENHUMA])
    monkeypatch.setattr(modulo, "ler_perguntas", lambda: conjunto)
    monkeypatch.setattr(modulo, "PASTA", tmp_path)
    monkeypatch.setattr(modulo, "PROGRESSO", tmp_path / "progresso.json")
    respostas = [ok(CHAMADA_CEP), erro(429, "quota_exceeded"), ok(TEXTO)]
    transporte = httpx.MockTransport(lambda _: respostas.pop(0))
    cliente = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **_: cliente(transport=transporte))

    with pytest.raises(SystemExit, match="incompleta"):
        await modulo.main()
    assert not list((tmp_path / "resultados").iterdir())

    await modulo.main()
    (relatorio,) = (tmp_path / "resultados").iterdir()
    assert "**2 de 2**" in relatorio.read_text(encoding="utf-8")
    assert not (tmp_path / "progresso.json").exists()
