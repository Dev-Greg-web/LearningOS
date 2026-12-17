"""
Cel pliku:
    Tworzenie i migracja schematu Book Reader 3D w SQLite oraz PostgreSQL.

Format danych wejściowych:
    Połączenie SQLite lub adapter PostgreSQL przekazane przez database.connection.

Format danych wyjściowych:
    Tabele `books` i `book_page_notes` z izolacją rekordów według `user_id`.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from typing import Any


def initialize_book_schema(conn: Any, postgres: bool = False) -> None:
    """Tworzy tabele czytnika i uzupełnia `user_id` w starszych bazach."""
    conn.execute(
        """CREATE TABLE IF NOT EXISTS books (
            id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL DEFAULT 1,
            title TEXT NOT NULL,
            file_path TEXT NOT NULL DEFAULT '',
            file_url TEXT NOT NULL DEFAULT '',
            file_size INTEGER NOT NULL DEFAULT 0,
            file_hash TEXT NOT NULL DEFAULT '',
            total_pages INTEGER NOT NULL DEFAULT 0,
            current_page INTEGER NOT NULL DEFAULT 1,
            updated_at TEXT NOT NULL
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS book_page_notes (
            id TEXT PRIMARY KEY,
            book_id TEXT NOT NULL REFERENCES books(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL DEFAULT 1,
            page_number INTEGER NOT NULL,
            note_text TEXT NOT NULL DEFAULT '',
            highlight_quote TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        )"""
    )
    if postgres:
        conn.execute("ALTER TABLE books ADD COLUMN IF NOT EXISTS user_id INTEGER NOT NULL DEFAULT 1")
        conn.execute("ALTER TABLE books ADD COLUMN IF NOT EXISTS file_url TEXT NOT NULL DEFAULT ''")
        conn.execute("ALTER TABLE books ADD COLUMN IF NOT EXISTS file_size INTEGER NOT NULL DEFAULT 0")
        conn.execute("ALTER TABLE books ADD COLUMN IF NOT EXISTS file_hash TEXT NOT NULL DEFAULT ''")
        conn.execute("ALTER TABLE books ADD COLUMN IF NOT EXISTS bookmark_page INTEGER NOT NULL DEFAULT 1")
        conn.execute("ALTER TABLE books ADD COLUMN IF NOT EXISTS updated_at TEXT NOT NULL DEFAULT ''")
        conn.execute("ALTER TABLE book_page_notes ADD COLUMN IF NOT EXISTS user_id INTEGER NOT NULL DEFAULT 1")
        conn.execute(
            """UPDATE book_page_notes AS n SET user_id = b.user_id
               FROM books AS b WHERE n.book_id = b.id"""
        )
    else:
        _migrate_sqlite_note_owner(conn)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_books_user_updated ON books(user_id, updated_at)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_book_notes_owner_page ON book_page_notes(user_id, book_id, page_number, updated_at)"
    )


def _migrate_sqlite_note_owner(conn: Any) -> None:
    """Dodaje właściciela istniejącym notatkom i przypisuje go z tabeli książek."""
    book_columns = {row[1] for row in conn.execute("PRAGMA table_info(books)").fetchall()}
    if "user_id" not in book_columns:
        conn.execute("ALTER TABLE books ADD COLUMN user_id INTEGER NOT NULL DEFAULT 1")
    if "file_url" not in book_columns:
        conn.execute("ALTER TABLE books ADD COLUMN file_url TEXT NOT NULL DEFAULT ''")
    if "file_size" not in book_columns:
        conn.execute("ALTER TABLE books ADD COLUMN file_size INTEGER NOT NULL DEFAULT 0")
    if "file_hash" not in book_columns:
        conn.execute("ALTER TABLE books ADD COLUMN file_hash TEXT NOT NULL DEFAULT ''")
    columns = {row[1] for row in conn.execute("PRAGMA table_info(book_page_notes)").fetchall()}
    if "user_id" not in columns:
        conn.execute("ALTER TABLE book_page_notes ADD COLUMN user_id INTEGER NOT NULL DEFAULT 1")
    conn.execute(
        """UPDATE book_page_notes SET user_id = (
               SELECT user_id FROM books WHERE books.id = book_page_notes.book_id
           ) WHERE EXISTS (SELECT 1 FROM books WHERE books.id = book_page_notes.book_id)"""
    )
