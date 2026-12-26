"""Tool calling manual, sem MCP: o modelo pede, este código executa, o resultado volta.

Com a chave do Gemini no .env:  uv run python exemplos/tool_calling_manual.py
Sem chave, modelo simulado:     uv run python exemplos/tool_calling_manual.py --simulado

No modo simulado só as respostas do modelo são fixas. A consulta à BrasilAPI é real.
Script de estudo: validação, novas tentativas e cache ficam no servidor, em src/mcp_brasil.
"""

import json
import sys
from collections.abc import Callable
from typing import Any

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict

PERGUNTA = "Qual é a rua do CEP 01001-000?"
MAXIMO_DE_RODADAS = 5

Passo = dict[str, Any]


class Configuracao(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gemini_api_key: str = ""
    gemini_model: str = "gemini-helium"


# 1. A função de verdade. Quem a executa é este programa, nunca o modelo.
def consultar_cep(cep: str) -> dict[str, Any]:
    numeros = "".join(caractere for caractere in cep if caractere in "0123456789")
    resposta = httpx.get(f"https://brasilapi.com.br/api/cep/v1/{numeros}", timeout=10)
    if resposta.status_code == 404:
        return {"erro": f"CEP {cep} não encontrado."}
    resposta.raise_for_status()
    dados: dict[str, Any] = resposta.json()
    return dados


FUNCOES: dict[str, Callable[..., dict[str, Any]]] = {"consultar_cep": consultar_cep}

# 2. A descrição da função. É só isto que o modelo enxerga dela.
DECLARACOES = [
    {
        "type": "function",
        "name": "consultar_cep",
        "description": "Consulta rua, bairro, cidade e estado de um CEP brasileiro.",
        "parameters": {
            "type": "object",
            "properties": {"cep": {"type": "string", "description": "CEP com 8 números"}},
            "required": ["cep"],
        },
    }
]


def chamar_gemini(historico: list[Passo]) -> list[Passo]:
    """Envia a conversa inteira e devolve os novos passos do modelo."""
    configuracao = Configuracao()
    if not configuracao.gemini_api_key:
        sys.exit("Falta GEMINI_API_KEY no .env. Para testar sem chave, use --simulado.")
    resposta = httpx.post(
        "https://generativelanguage.googleapis.com/v1beta/interactions",
        headers={"x-goog-api-key": configuracao.gemini_api_key},
        json={
            "model": configuracao.gemini_model,
            "store": False,
            "input": historico,
            "tools": DECLARACOES,
        },
        timeout=60,
    )
    if resposta.is_error:
        sys.exit(f"O Gemini respondeu com erro {resposta.status_code}: {resposta.text}")
    passos: list[Passo] = resposta.json()["steps"]
    return passos


def modelo_simulado(historico: list[Passo]) -> list[Passo]:
    """Imita o modelo: primeiro pede a ferramenta, depois responde com o resultado."""
    ultimo = historico[-1]
    if ultimo["type"] == "user_input":
        pedido = {"name": "consultar_cep", "arguments": {"cep": "01001-000"}}
        return [{"type": "function_call", "id": "simulado-1", **pedido}]
    dados = json.loads(ultimo["result"][0]["text"])
    texto = f"(simulado) A rua é {dados.get('street', 'desconhecida')}."
    return [{"type": "model_output", "content": [{"type": "text", "text": texto}]}]


def executar(pedido: Passo) -> Passo:
    """Executa a função pedida pelo modelo e monta o resultado que volta para ele."""
    print(f"O modelo pediu: {pedido['name']}({pedido['arguments']})")
    funcao = FUNCOES.get(pedido["name"])
    if funcao is None:
        resultado: dict[str, Any] = {"erro": f"A função {pedido['name']} não existe."}
    else:
        try:
            resultado = funcao(**pedido["arguments"])
        except (httpx.HTTPError, TypeError) as erro:
            resultado = {"erro": f"A consulta falhou: {erro}"}
    print(f"Nosso código executou e devolveu: {resultado}")
    return {
        "type": "function_result",
        "name": pedido["name"],
        "call_id": pedido["id"],
        "result": [{"type": "text", "text": json.dumps(resultado, ensure_ascii=False)}],
    }


def conversar(pergunta: str, modelo: Callable[[list[Passo]], list[Passo]]) -> str:
    """O ciclo completo: repete enquanto o modelo pedir ferramentas."""
    historico: list[Passo] = [
        {"type": "user_input", "content": [{"type": "text", "text": pergunta}]}
    ]
    for _ in range(MAXIMO_DE_RODADAS):
        passos = modelo(historico)
        historico.extend(passos)
        pedidos = [passo for passo in passos if passo["type"] == "function_call"]
        if not pedidos:
            return "".join(
                parte.get("text", "")
                for passo in passos
                if passo["type"] == "model_output"
                for parte in passo["content"]
            )
        historico.extend(executar(pedido) for pedido in pedidos)
    return "O modelo pediu ferramentas demais e a conversa foi interrompida."


if __name__ == "__main__":
    print(f"Pergunta: {PERGUNTA}")
    modelo = modelo_simulado if "--simulado" in sys.argv else chamar_gemini
    print(f"Resposta: {conversar(PERGUNTA, modelo)}")
