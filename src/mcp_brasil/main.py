import logging

from mcp_brasil.cliente import ClienteBrasilAPI
from mcp_brasil.config import settings
from mcp_brasil.consultas import Consultas
from mcp_brasil.servidor import criar_servidor


def main() -> None:
    # O logging escreve na saída de erro. A saída padrão pertence ao MCP.
    logging.basicConfig(level=settings.log_level)
    # O httpx registraria cada endereço consultado, com o CNPJ ou o CEP.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    criar_servidor(Consultas(ClienteBrasilAPI())).run("stdio")


if __name__ == "__main__":
    main()
