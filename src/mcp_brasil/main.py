import logging

from mcp_brasil.cache import Cache
from mcp_brasil.cliente import ClienteBrasilAPI
from mcp_brasil.config import settings
from mcp_brasil.consultas import Consultas
from mcp_brasil.servidor import criar_servidor


def main() -> None:
    # O logging escreve na saída de erro. A saída padrão pertence ao MCP.
    logging.basicConfig(level=settings.log_level)
    # O httpx registraria cada endereço consultado, com o CNPJ ou o CEP.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    consultas = Consultas(ClienteBrasilAPI(), Cache(settings.cache_dir / "cache.db"))
    criar_servidor(consultas).run("stdio")


if __name__ == "__main__":
    main()
