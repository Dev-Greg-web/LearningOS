"""
Cel pliku:
    Repozytorium CRUD dla modułu Book Reader 3D (`books` oraz `book_page_notes`)
    współpracujące z SQLite oraz Neon.tech PostgreSQL.

Format danych wejściowych:
    Identyfikatory książek, numery stron, treść notatek i cytatów z `routers/book_reader.py`.

Format danych wyjściowych:
    Listy i słowniki Pythona gotowe do serializacji JSON.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from database.connection import get_connection


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class BookRepository:
    """Operacje CRUD dla książek PDF, zakładek postępu i notatek per strona."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path

    def list_books(self, user_id: int = 1) -> list[dict[str, Any]]:
        try:
            with get_connection(self.db_path) as conn:
                rows = conn.execute(
                    "SELECT * FROM books WHERE user_id = ? ORDER BY updated_at DESC",
                    (user_id,),
                ).fetchall()
                return [dict(r) for r in rows]
        except Exception:
            try:
                from database.book_schema import initialize_book_schema
                from database.pg_adapter import is_postgres_enabled

                with get_connection(self.db_path) as conn:
                    initialize_book_schema(conn, postgres=is_postgres_enabled())
                    conn.commit()
                    rows = conn.execute(
                        "SELECT * FROM books WHERE user_id = ? ORDER BY updated_at DESC",
                        (user_id,),
                    ).fetchall()
                    return [dict(r) for r in rows]
            except Exception:
                return []

    def get_book(self, book_id: str, user_id: int = 1) -> dict[str, Any] | None:
        with get_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM books WHERE id = ? AND user_id = ?",
                (book_id, user_id),
            ).fetchone()
            return dict(row) if row else None

    def ensure_book_record(
        self,
        user_id: int,
        book_id: str,
        title: str | None = None,
        total_pages: int = 1,
    ) -> dict[str, Any] | None:
        """Tworzy lekki wpis metadanych książki lokalnej, jeśli nie istnieje jeszcze w bazie."""
        existing = self.get_book(book_id, user_id=user_id)
        if existing is not None:
            return existing
        clean_title = (title or "").strip()
        if not clean_title or clean_title == "Lokalny PDF":
            return None
        return self.upsert_book(
            {
                "id": book_id,
                "title": clean_title,
                "file_path": "",
                "total_pages": max(1, int(total_pages or 1)),
                "current_page": 1,
            },
            user_id=user_id,
        )

    def upsert_book(self, book: dict[str, Any], user_id: int = 1) -> dict[str, Any]:
        now = _now_iso()
        book_id = str(book.get("id") or f"book_{uuid.uuid4().hex[:10]}")
        title = str(book.get("title") or "Bez tytułu").strip()
        file_path = str(book.get("file_path") or "")
        file_url = str(book.get("file_url") or "")
        file_size = max(0, int(book.get("file_size") or 0))
        file_hash = str(book.get("file_hash") or "")
        total_pages = max(0, int(book.get("total_pages") or 0))
        current_page = max(1, int(book.get("current_page") or 1))
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO books (id, user_id, title, file_path, file_url, file_size, file_hash, total_pages, current_page, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title,
                    file_path=CASE WHEN excluded.file_path != '' THEN excluded.file_path ELSE books.file_path END,
                    file_url=CASE WHEN excluded.file_url != '' THEN excluded.file_url ELSE books.file_url END,
                    file_size=CASE WHEN excluded.file_size > 0 THEN excluded.file_size ELSE books.file_size END,
                    file_hash=CASE WHEN excluded.file_hash != '' THEN excluded.file_hash ELSE books.file_hash END,
                    total_pages=CASE WHEN excluded.total_pages > 0 THEN excluded.total_pages ELSE books.total_pages END,
                    current_page=excluded.current_page,
                    updated_at=excluded.updated_at
                WHERE books.user_id = excluded.user_id
                """,
                (book_id, user_id, title, file_path, file_url, file_size, file_hash, total_pages, current_page, now),
            )
            conn.commit()
        return self.get_book(book_id, user_id) or {
            "id": book_id,
            "user_id": user_id,
            "title": title,
            "file_path": file_path,
            "total_pages": total_pages,
            "current_page": current_page,
            "updated_at": now,
        }

    def update_progress(self, book_id: str, current_page: int, total_pages: int = 0, user_id: int = 1) -> dict[str, Any] | None:
        now = _now_iso()
        with get_connection(self.db_path) as conn:
            if total_pages > 0:
                conn.execute(
                    "UPDATE books SET current_page = ?, total_pages = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                    (max(1, current_page), total_pages, now, book_id, user_id),
                )
            else:
                conn.execute(
                    "UPDATE books SET current_page = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                    (max(1, current_page), now, book_id, user_id),
                )
            conn.commit()
        return self.get_book(book_id, user_id)

    def set_bookmark(self, book_id: str, bookmark_page: int, user_id: int = 1) -> dict[str, Any] | None:
        now = _now_iso()
        with get_connection(self.db_path) as conn:
            conn.execute(
                "UPDATE books SET bookmark_page = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                (max(1, bookmark_page), now, book_id, user_id),
            )
            conn.commit()
        return self.get_book(book_id, user_id)

    def delete_book(self, book_id: str, user_id: int = 1) -> bool:
        with get_connection(self.db_path) as conn:
            cur = conn.execute("DELETE FROM books WHERE id = ? AND user_id = ?", (book_id, user_id))
            conn.commit()
            return cur.rowcount > 0

    def list_notes(self, book_id: str, page_number: int | None = None, user_id: int = 1) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            if page_number is not None:
                rows = conn.execute(
                    "SELECT * FROM book_page_notes WHERE book_id = ? AND page_number = ? AND user_id = ? ORDER BY updated_at DESC",
                    (book_id, page_number, user_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM book_page_notes WHERE book_id = ? AND user_id = ? ORDER BY page_number ASC, updated_at DESC",
                    (book_id, user_id),
                ).fetchall()
            return [dict(r) for r in rows]

    def add_note(
        self,
        book_id: str,
        page_number: int,
        note_text: str,
        highlight_quote: str = "",
        user_id: int = 1,
    ) -> dict[str, Any]:
        now = _now_iso()
        note_id = f"bnote_{uuid.uuid4().hex[:10]}"
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO book_page_notes (id, book_id, user_id, page_number, note_text, highlight_quote, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (note_id, book_id, user_id, max(1, int(page_number)), note_text.strip(), highlight_quote.strip(), now),
            )
            conn.commit()
        return {
            "id": note_id,
            "book_id": book_id,
            "user_id": user_id,
            "page_number": max(1, int(page_number)),
            "note_text": note_text.strip(),
            "highlight_quote": highlight_quote.strip(),
            "updated_at": now,
        }

    def delete_note(self, note_id: str, book_id: str, user_id: int = 1) -> bool:
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                "DELETE FROM book_page_notes WHERE id = ? AND book_id = ? AND user_id = ?",
                (note_id, book_id, user_id),
            )
            conn.commit()
            return cur.rowcount > 0
