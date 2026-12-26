"""Cache em disco, para o resultado valer também na próxima vez que o assistente for aberto."""

import logging
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)


class Cache:
    """Guarda textos com validade. Se o arquivo falhar, a consulta segue sem cache."""

    def __init__(self, arquivo: Path, relogio: Callable[[], float] = time.time) -> None:
        self._arquivo = arquivo
        self._relogio = relogio

    def ler(self, chave: str) -> str | None:
        try:
            with self._abrir() as banco:
                linha = banco.execute(
                    "SELECT valor FROM cache WHERE chave = ? AND expira_em > ?",
                    (chave, self._relogio()),
                ).fetchone()
        except (sqlite3.Error, OSError) as erro:
            logger.warning("Não foi possível ler o cache: %s", erro)
            return None
        return linha[0] if linha else None

    def gravar(self, chave: str, valor: str, validade: float) -> None:
        """Guarda o valor por `validade` segundos e apaga o que já venceu."""
        agora = self._relogio()
        try:
            with self._abrir() as banco:
                banco.execute("DELETE FROM cache WHERE expira_em <= ?", (agora,))
                banco.execute(
                    "INSERT OR REPLACE INTO cache VALUES (?, ?, ?)",
                    (chave, valor, agora + validade),
                )
        except (sqlite3.Error, OSError) as erro:
            logger.warning("Não foi possível gravar no cache: %s", erro)

    @contextmanager
    def _abrir(self) -> Iterator[sqlite3.Connection]:
        self._arquivo.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self._arquivo, timeout=1)) as banco, banco:
            banco.execute(
                "CREATE TABLE IF NOT EXISTS cache "
                "(chave TEXT PRIMARY KEY, valor TEXT NOT NULL, expira_em REAL NOT NULL)"
            )
            yield banco
