"""
Cel pliku:
    Dziennik zdarzeń bezpieczeństwa Super Admina (`admin_audit_logs`) w SQLite i Neon PostgreSQL.

Format danych wejściowych:
    Typ zdarzenia (`event_type`), nazwa użytkownika (`actor`/`target`), adres IP i szczegóły.

Format danych wyjściowych:
    Lista słowników ostatnich zdarzeń (`list_logs`).

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from database.connection import get_connection


class AuditLogRepository:
    """Repozytorium dziennika zdarzeń bezpieczeństwa Super Admina."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path

    def log_event(
        self,
        event_type: str,
        actor: str,
        target: str = "",
        ip_address: str = "",
        details: str = "",
        status: str = "info",
    ) -> None:
        """Zapisuje pojedyncze zdarzenie bezpieczeństwa w tabeli `admin_audit_logs`."""
        now = datetime.now(timezone.utc).isoformat()
        try:
            with get_connection(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO admin_audit_logs
                    (event_type, actor, target, ip_address, details, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (event_type, actor, target, ip_address, details, status, now),
                )
                conn.commit()
        except Exception:
            pass

    def list_logs(self, limit: int = 30) -> list[dict[str, Any]]:
        """Zwraca ostatnie `limit` wpisów z dziennika zdarzeń."""
        with get_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT id, event_type, actor, target, ip_address, details, status, created_at
                FROM admin_audit_logs
                ORDER BY id DESC
                LIMIT ?
                """,
                (max(1, min(limit, 100)),),
            ).fetchall()
        return [dict(r) for r in rows]
