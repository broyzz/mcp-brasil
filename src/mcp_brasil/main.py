import logging

from mcp_brasil.config import settings

logger = logging.getLogger(__name__)


def saudacao(nome: str) -> str:
    return f"Ola, {nome}!"


def main() -> None:
    logging.basicConfig(level=settings.log_level)
    logger.info(saudacao("mundo"))


if __name__ == "__main__":
    main()
