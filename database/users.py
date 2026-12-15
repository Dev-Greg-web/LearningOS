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
            return _public_user(row)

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
            row = conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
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

    def delete_user(self, user_id: int) -> bool:
        if user_id == 1:
            return False
        with get_connection(self.db_path) as conn:
            cur = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            conn.commit()
            return cur.rowcount > 0
