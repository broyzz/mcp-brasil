"""Mede o tempo das consultas reais com e sem cache.

Uso: uv run python -m avaliacao.latencia   (usa a internet e leva cerca de 30 segundos)
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from typing import Any

from mcp_brasil.cache import Cache
from mcp_brasil.cliente import INTERVALO_ENTRE_CHAMADAS, ClienteBrasilAPI
from mcp_brasil.consultas import Consultas

RESULTADOS = Path(__file__).parent / "resultados"

# Poucas entradas, para respeitar os termos de uso da BrasilAPI.
ENTRADAS: dict[str, list[Any]] = {
    "empresa": [
        "00000000000191",
        "33000167000101",
        "60701190000104",
        "33592510000154",
        "11222333000181",
    ],
    "endereco": ["01001000", "20040002", "70040912", "30130010", "80010000"],
    "bancos": ["001"] * 5,
    "feriados": [2024, 2025, 2026, 2027, 2028],
}
FERRAMENTAS = {
    "empresa": "consultar_cnpj",
    "endereco": "consultar_cep",
    "bancos": "buscar_banco",
    "feriados": "listar_feriados",
}


async def cronometrar(consultar: Callable[[Any], Awaitable[Any]], entrada: Any) -> float:
    """Tempo em milissegundos."""
    inicio = time.perf_counter()
    await consultar(entrada)
    return (time.perf_counter() - inicio) * 1000


async def main() -> None:
    linhas = [
        "# Tempo com e sem cache",
        "",
        f"- Data: {datetime.now():%d/%m/%Y %H:%M}",
        "- Fonte: BrasilAPI real, 5 consultas por ferramenta, com a conexão já aberta",
        "- O tempo não inclui o modelo, o transporte MCP nem a espera do limite de frequência",
        "",
        "| Ferramenta | Sem cache: mediana | Sem cache: maior "
        "| Com cache: mediana | Com cache: maior |",
        "| --- | --- | --- | --- | --- |",
    ]
    with TemporaryDirectory() as pasta:
        cliente = ClienteBrasilAPI()
        sem_cache = Consultas(cliente)
        com_cache = Consultas(cliente, Cache(Path(pasta) / "cache.db"))
        await sem_cache.feriados(2020)  # abre a conexão
        for nome, entradas in ENTRADAS.items():
            sem, com = [], []
            for entrada in entradas:
                # Espera fora da medição, para o limite de frequência não contar como lentidão.
                await asyncio.sleep(INTERVALO_ENTRE_CHAMADAS)
                sem.append(await cronometrar(getattr(sem_cache, nome), entrada))
            for entrada in entradas:
                await getattr(com_cache, nome)(entrada)  # preenche o cache
                com.append(await cronometrar(getattr(com_cache, nome), entrada))
            tempos = [median(sem), max(sem), median(com), max(com)]
            colunas = " | ".join(f"{tempo:.1f} ms".replace(".", ",") for tempo in tempos)
            linhas.append(f"| {FERRAMENTAS[nome]} | {colunas} |")
        await cliente.fechar()
    relatorio = "\n".join(linhas) + "\n"
    (RESULTADOS / f"{datetime.now():%Y-%m-%d}-latencia.md").write_text(relatorio, encoding="utf-8")
    print(relatorio)


if __name__ == "__main__":
    asyncio.run(main())
