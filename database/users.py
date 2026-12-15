"""
Cel pliku:
    Repozytorium użytkowników (`users`, `user_settings`), bezpieczne hashowanie haseł PBKDF2-SHA256 oraz synchronizacja Super Admina z `.env`.

Format danych wejściowych:
    Dane logowania, uprawnienia modułów (`ALL_MODULES`) oraz konfiguracje per użytkownik.

Format danych wyjściowych:
    Słowniki użytkowników (bez `password_hash` w odpowiedziach publicznych).

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from database.connection import get_connection

ALL_MODULES = [
    "ai_video_factory",
    "fiszki",
    "desk_dash",
    "canva_bulk",
    "notebook_manager",
    "book_reader",
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_password(password: str) -> str:
    """Hashuje hasło algorytmem PBKDF2-HMAC-SHA256 z losową 16-bajtową solą."""
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"pbkdf2_sha256${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Weryfikuje hasło względem zapisanego hasha PBKDF2-SHA256."""
    try:
        algo, salt_hex, hash_hex = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def _public_user(row: Any) -> dict[str, Any]:
    d = dict(row)
    try:
        perms = json.loads(d.get("permissions_json") or "[]")
    except Exception:
        perms = []
    return {
        "id": int(d["id"]),
        "username": d["username"],
        "role": d["role"],
        "permissions": perms,
        "is_active": bool(d["is_active"]),
        "created_at": d["created_at"],
        "last_login_at": d.get("last_login_at") or "",
    }


class UserRepository:
    """Operacje CRUD dla kont użytkowników oraz izolowanych ustawień."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path

    def sync_super_admin(self, username: str, password: str) -> dict[str, Any] | None:
        if not username or not password:
            return None
        now = _now_iso()
        perms_json = json.dumps(ALL_MODULES)
        pw_hash = hash_password(password)
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM users WHERE id = 1").fetchone()
            if row is None:
                conn.execute(
                    """
                    INSERT INTO users (id, username, password_hash, role, permissions_json, is_active, created_at)
                    VALUES (1, ?, ?, 'admin', ?, 1, ?)
                    """,
                    (username, pw_hash, perms_json, now),
                )
            else:
                conn.execute(
                    """
                    UPDATE users SET username = ?, password_hash = ?, role = 'admin',
                        permissions_json = ?, is_active = 1
                    WHERE id = 1
                    """,
                    (username, pw_hash, perms_json),
                )
            conn.commit()
            updated = conn.execute("SELECT * FROM users WHERE id = 1").fetchone()
            return _public_user(updated)

    def authenticate(self, username: str, password: str) -> dict[str, Any] | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM users WHERE username = ?", (username.strip(),)).fetchone()
            if row is None or not bool(row["is_active"]):
                return None
            if not verify_password(password, row["password_hash"]):
                return None
            now = _now_iso()
            conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now, row["id"]))
            conn.commit()
            updated = conn.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
            return _public_user(updated)

    def get_by_id(self, user_id: int) -> dict[str, Any] | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return _public_user(row) if row else None

    def list_users(self) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
            return [_public_user(r) for r in rows]

    def create_user(self, username: str, password: str, role: str = "user", permissions: list[str] | None = None) -> dict[str, Any]:
        clean_name = username.strip()
        clean_role = "admin" if role == "admin" else "user"
        perms = ALL_MODULES if clean_role == "admin" else [p for p in (permissions or []) if p in ALL_MODULES]
        now = _now_iso()
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO users (username, password_hash, role, permissions_json, is_active, created_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (clean_name, hash_password(password), clean_role, json.dumps(perms), now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM users WHERE username = ?", (clean_name,)).fetchone()
            return _public_user(row)

    def update_user(
        self,
        user_id: int,
        role: str | None = None,
        permissions: list[str] | None = None,
        is_active: bool | None = None,
        password: str | None = None,
    ) -> dict[str, Any] | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                return None
            new_role = ("admin" if role == "admin" else "user") if role is not None else row["role"]
            if user_id == 1:
                new_role = "admin"
            new_perms = (
                json.dumps(ALL_MODULES if new_role == "admin" else [p for p in permissions if p in ALL_MODULES])
                if permissions is not None
                else row["permissions_json"]
            )
            new_active = (1 if is_active else 0) if (is_active is not None and user_id != 1) else row["is_active"]
            new_hash = hash_password(password) if password else row["password_hash"]
            conn.execute(
                "UPDATE users SET role=?, permissions_json=?, is_active=?, password_hash=? WHERE id=?",
                (new_role, new_perms, new_active, new_hash, user_id),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return _public_user(updated)

    def list_users_with_stats(self) -> list[dict[str, Any]]:
        """Zwraca listę użytkowników wraz z liczbą przypisanych zasobów edukacyjnych."""
        users = self.list_users()
        with get_connection(self.db_path) as conn:
            fc_decks = {
                int(r["user_id"]): int(r["cnt"])
                for r in conn.execute("SELECT user_id, COUNT(*) AS cnt FROM flashcard_decks GROUP BY user_id").fetchall()
            }
            fc_cards = {
                int(r["user_id"]): int(r["cnt"])
                for r in conn.execute(
                    "SELECT d.user_id, COUNT(f.id) AS cnt FROM flashcards f JOIN flashcard_decks d ON f.deck_id = d.id GROUP BY d.user_id"
                ).fetchall()
            }
            dd_decks = {
                int(r["user_id"]): int(r["cnt"])
                for r in conn.execute("SELECT user_id, COUNT(*) AS cnt FROM desk_dash_decks GROUP BY user_id").fetchall()
            }
        for u in users:
            uid = u["id"]
            u["flashcard_decks_count"] = fc_decks.get(uid, 0)
            u["flashcards_count"] = fc_cards.get(uid, 0)
            u["desk_dash_count"] = dd_decks.get(uid, 0)
        return users

    def get_overview_stats(self) -> dict[str, Any]:
        """Zwraca globalne statystyki KPI dla centrum dowodzenia Super Admina."""
        from database.pg_adapter import is_postgres_enabled

        with get_connection(self.db_path) as conn:
            total_users = int(conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"])
            active_users = int(conn.execute("SELECT COUNT(*) AS c FROM users WHERE is_active = 1").fetchone()["c"])
            fc_decks = int(conn.execute("SELECT COUNT(*) AS c FROM flashcard_decks").fetchone()["c"])
            dd_decks = int(conn.execute("SELECT COUNT(*) AS c FROM desk_dash_decks").fetchone()["c"])
            canva_q = int(conn.execute("SELECT COUNT(*) AS c FROM canva_queue_items").fetchone()["c"])
            last_row = conn.execute(
                "SELECT username, last_login_at FROM users WHERE last_login_at != '' ORDER BY last_login_at DESC LIMIT 1"
            ).fetchone()
        return {
            "total_users": total_users,
            "active_users": active_users,
            "flashcard_decks_total": fc_decks,
            "desk_dash_decks_total": dd_decks,
            "canva_queue_total": canva_q,
            "db_engine": "Neon PostgreSQL (Cloud)" if is_postgres_enabled() else "Lokalny SQLite",
            "last_login_user": last_row["username"] if last_row else "",
            "last_login_at": last_row["last_login_at"] if last_row else "",
        }

    def delete_user(self, user_id: int, cleanup_data: bool = False) -> bool:
        if user_id == 1:
            return False
        with get_connection(self.db_path) as conn:
            exists = conn.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
            if exists is None:
                return False
            if cleanup_data:
                conn.execute("DELETE FROM flashcard_decks WHERE user_id = ?", (user_id,))
                conn.execute("DELETE FROM desk_dash_decks WHERE user_id = ?", (user_id,))
                conn.execute("DELETE FROM canva_queue_items WHERE user_id = ?", (user_id,))
                conn.execute("DELETE FROM user_settings WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            conn.commit()
            return True

    def get_user_google_oauth(self, user_id: int) -> dict[str, Any]:
        """Zwraca zapisane tokeny Google OAuth 2.0 dla danego `user_id`."""
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT settings_json FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
            if row is None:
                return {}
            try:
                data = json.loads(row["settings_json"] or "{}")
                return data.get("google_oauth") or {}
            except Exception:
                return {}

    def save_user_google_oauth(self, user_id: int, oauth_data: dict[str, Any]) -> None:
        """Zapisuje tokeny Google OAuth 2.0 w `user_settings` dla danego `user_id`."""
        now = _now_iso()
        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT settings_json FROM user_settings WHERE user_id = ?", (user_id,)).fetchone()
            try:
                settings = json.loads(row["settings_json"] or "{}") if row else {}
            except Exception:
                settings = {}
            settings["google_oauth"] = oauth_data
            payload = json.dumps(settings, ensure_ascii=False)
            if row is None:
                conn.execute(
                    "INSERT INTO user_settings (user_id, settings_json, updated_at) VALUES (?, ?, ?)",
                    (user_id, payload, now),
                )
            else:
                conn.execute(
                    "UPDATE user_settings SET settings_json = ?, updated_at = ? WHERE user_id = ?",
                    (payload, now, user_id),
                )
            conn.commit()

    def clear_user_google_oauth(self, user_id: int) -> None:
        """Usuwa zapisane połączenie Google OAuth 2.0 dla danego `user_id`."""
        self.save_user_google_oauth(user_id, {})
