"""
Cel pliku:
    Repozytorium chmurowe dla kolejki `remote_jobs`, statusu workera PC (`worker_status`)
    oraz zaszyfrowanej/zakodowanej sesji Google (`google_session_cookies`) w SQLite / Neon.tech.

Format danych wejściowych:
    Słowniki zadań, ciasteczka sesji Google oraz statusy usług lokalnych PC.

Format danych wyjściowych:
    Listy i słowniki Pythona gotowe do serializacji JSON.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from database.connection import get_connection


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class CloudRepository:
    """Zarządza kolejką `remote_jobs`, statusem PC oraz sesją Google w bazie danych."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path

    def set_kv(self, key: str, value: Any) -> None:
        now = _now_iso()
        raw = json.dumps(value, ensure_ascii=False)
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO cloud_kv (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json, updated_at=excluded.updated_at
                """,
                (key, raw, now),
            )
            conn.commit()

    def get_kv(self, key: str, default: Any = None) -> Any:
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT value_json, updated_at FROM cloud_kv WHERE key = ?", (key,)).fetchone()
            if not row:
                return default
            try:
                return json.loads(row["value_json"])
            except Exception:
                return default

    def save_google_cookies(self, cookies: list[dict[str, Any]]) -> None:
        encoded = base64.b64encode(json.dumps(cookies, ensure_ascii=False).encode("utf-8")).decode("ascii")
        self.set_kv("google_session_cookies", {"b64": encoded, "count": len(cookies), "updated_at": _now_iso()})

    def load_google_cookies(self) -> list[dict[str, Any]]:
        data = self.get_kv("google_session_cookies", {})
        b64 = data.get("b64") if isinstance(data, dict) else None
        if not b64:
            return []
        try:
            return json.loads(base64.b64decode(b64).decode("utf-8"))
        except Exception:
            return []

    def enqueue_remote_job(self, job_type: str, payload: dict[str, Any], user_id: int = 1) -> dict[str, Any]:
        now = _now_iso()
        job_id = f"rjob_{uuid.uuid4().hex[:10]}"
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO remote_jobs (id, user_id, job_type, payload_json, status, result_json, error_text, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'queued', '{}', '', ?, ?)
                """,
                (job_id, user_id, job_type, json.dumps(payload, ensure_ascii=False), now, now),
            )
            conn.commit()
        return {"id": job_id, "user_id": user_id, "job_type": job_type, "status": "queued", "created_at": now}

    def list_remote_jobs(self, status: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM remote_jobs WHERE status = ? ORDER BY created_at ASC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM remote_jobs ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]

    def update_remote_job(self, job_id: str, status: str, result: dict[str, Any] | None = None, error_text: str = "") -> None:
        now = _now_iso()
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                UPDATE remote_jobs
                SET status = ?, result_json = ?, error_text = ?, updated_at = ?
                WHERE id = ?
                """,
                (status, json.dumps(result or {}, ensure_ascii=False), error_text, now, job_id),
            )
            conn.commit()
