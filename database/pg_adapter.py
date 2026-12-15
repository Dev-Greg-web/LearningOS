"""
Cel pliku:
    Lekki adapter PostgreSQL (Neon.tech) zapewniający interfejs kompatybilny z `sqlite3.Connection`.

Format danych wejściowych:
    Zmienna środowiskowa `DATABASE_URL` oraz zapytania SQL z placeholderami `?` lub `%s`.

Format danych wyjściowych:
    Obiekt `PgConnection` zwracający wiersze jako słowniki (`dict_row`).

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import os
import re
from typing import Any, Iterable


def is_postgres_enabled() -> bool:
    """Zwraca True, jeśli skonfigurowano `DATABASE_URL` dla PostgreSQL / Neon.tech."""
    url = os.getenv("DATABASE_URL", "").strip()
    return url.startswith("postgres://") or url.startswith("postgresql://")


def _translate_sql(sql: str) -> str:
    """Konwertuje podstawowe konstrukcje SQLite (`?`, `INSERT OR IGNORE`) na składnię PostgreSQL."""
    translated = sql.replace("?", "%s")
    if re.search(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", translated, re.IGNORECASE):
        translated = re.sub(
            r"\bINSERT\s+OR\s+IGNORE\s+INTO\b",
            "INSERT INTO",
            translated,
            flags=re.IGNORECASE,
        )
        translated = translated.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    return translated


class PgCursorWrapper:
    """Wrapper kursora psycopg ujednolicający `lastrowid` i pobieranie wyników."""

    def __init__(self, cursor: Any, lastrowid: int | None = None) -> None:
        self._cur = cursor
        self.lastrowid = lastrowid

    def fetchone(self) -> Any:
        return self._cur.fetchone()

    def fetchall(self) -> list[Any]:
        return self._cur.fetchall()

    def __iter__(self):
        return iter(self._cur)


class PgConnection:
    """Wrapper połączenia `psycopg` udostępniający API zgodne z `sqlite3.Connection`."""

    def __init__(self, raw_conn: Any) -> None:
        self._conn = raw_conn

    def execute(self, sql: str, params: Iterable[Any] | None = None) -> PgCursorWrapper:
        pg_sql = _translate_sql(sql)
        cur = self._conn.cursor()
        if params is not None:
            cur.execute(pg_sql, tuple(params))
        else:
            cur.execute(pg_sql)
        return PgCursorWrapper(cur)

    def executemany(self, sql: str, seq_of_params: Iterable[Iterable[Any]]) -> PgCursorWrapper:
        pg_sql = _translate_sql(sql)
        cur = self._conn.cursor()
        cur.executemany(pg_sql, [tuple(p) for p in seq_of_params])
        return PgCursorWrapper(cur)

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "PgConnection":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if exc_type is not None:
            self.rollback()
        else:
            self.commit()
        self.close()


def get_pg_connection() -> PgConnection:
    """Otwiera połączenie serverless do Neon.tech PostgreSQL z `sslmode=require`."""
    import psycopg
    from psycopg.rows import dict_row

    url = os.getenv("DATABASE_URL", "").strip()
    if "sslmode=" not in url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}sslmode=require"
    raw = psycopg.connect(url, row_factory=dict_row, connect_timeout=10)
    return PgConnection(raw)
