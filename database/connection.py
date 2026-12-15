"""
Cel pliku:
    Zarządzanie połączeniem SQLite (`data/learning_os.db`), trybem WAL, schematem tabel oraz automatycznym backupem dziennym.

Format danych wejściowych:
    Opcjonalna ścieżka `db_path` (domyślnie `PROJECT_ROOT / "data" / "learning_os.db"`).

Format danych wyjściowych:
    Obiekt `sqlite3.Connection` z `row_factory = sqlite3.Row` oraz zainicjalizowany schemat tabel.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

import config_loader
from database.pg_adapter import PgConnection, get_pg_connection, is_postgres_enabled
from database.book_schema import initialize_book_schema

PROJECT_ROOT = config_loader.PROJECT_ROOT

MAX_BACKUPS = 7


def get_db_path(db_path: Path | None = None) -> Path:
    """Zwraca ścieżkę do pliku bazy danych SQLite (na Vercel używa /tmp)."""
    if db_path is not None:
        return Path(db_path)
    if config_loader.IS_VERCEL:
        return config_loader.resolve_project_path("data/learning_os.db")
    return PROJECT_ROOT / "data" / "learning_os.db"


def get_connection(db_path: Path | None = None) -> sqlite3.Connection | PgConnection:
    """Otwiera połączenie Neon PostgreSQL (gdy ustawiono `DATABASE_URL`) lub SQLite."""
    if db_path is None and is_postgres_enabled():
        return get_pg_connection()
    target = get_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def _backup_database(db_file: Path) -> None:
    """Tworzy dzienny backup bazy w `data/backups/learning_os_YYYY-MM-DD.db` (maks. 7 kopii)."""
    if not db_file.is_file() or db_file.stat().st_size == 0:
        return
    backups_dir = db_file.parent / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)
    today_name = f"learning_os_{datetime.now().strftime('%Y-%m-%d')}.db"
    backup_target = backups_dir / today_name
    if not backup_target.exists():
        shutil.copy2(db_file, backup_target)

    backups = sorted(backups_dir.glob("learning_os_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in backups[MAX_BACKUPS:]:
        try:
            old.unlink()
        except OSError:
            pass


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    """Addytywna migracja kolumny — bezpieczna dla istniejących danych."""
    cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _init_postgres() -> None:
    """Inicjalizuje schemat tabel w Neon.tech PostgreSQL."""
    ddl_statements = [
        """CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            permissions_json TEXT NOT NULL DEFAULT '[]',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            last_login_at TEXT NOT NULL DEFAULT ''
        )""",
        """CREATE TABLE IF NOT EXISTS user_settings (
            user_id INTEGER PRIMARY KEY,
            settings_json TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS flashcard_decks (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            subject TEXT NOT NULL DEFAULT 'Ogólne',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            user_id INTEGER NOT NULL DEFAULT 1
        )""",
        """CREATE TABLE IF NOT EXISTS flashcards (
            id TEXT PRIMARY KEY,
            deck_id TEXT NOT NULL REFERENCES flashcard_decks(id) ON DELETE CASCADE,
            front TEXT NOT NULL,
            back TEXT NOT NULL,
            ease_factor DOUBLE PRECISION NOT NULL DEFAULT 2.5,
            interval_days INTEGER NOT NULL DEFAULT 0,
            next_review TEXT NOT NULL,
            reps INTEGER NOT NULL DEFAULT 0
        )""",
        """CREATE TABLE IF NOT EXISTS desk_dash_decks (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'Ogólne',
            cards_json TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            user_id INTEGER NOT NULL DEFAULT 1
        )""",
        """CREATE TABLE IF NOT EXISTS canva_queue_items (
            id TEXT PRIMARY KEY,
            template_id TEXT NOT NULL DEFAULT '',
            payload_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued',
            scheduled_at TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            user_id INTEGER NOT NULL DEFAULT 1
        )""",
        """CREATE TABLE IF NOT EXISTS admin_audit_logs (
            id SERIAL PRIMARY KEY,
            event_type TEXT NOT NULL,
            actor TEXT NOT NULL DEFAULT '',
            target TEXT NOT NULL DEFAULT '',
            ip_address TEXT NOT NULL DEFAULT '',
            details TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'info',
            created_at TEXT NOT NULL
        )""",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS last_login_at TEXT NOT NULL DEFAULT ''",
        "ALTER TABLE books ADD COLUMN IF NOT EXISTS bookmark_page INTEGER NOT NULL DEFAULT 1",
        """CREATE TABLE IF NOT EXISTS cloud_kv (
            key TEXT PRIMARY KEY,
            value_json TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL
        )""",
        """CREATE TABLE IF NOT EXISTS remote_jobs (
            id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL DEFAULT 1,
            job_type TEXT NOT NULL,
            payload_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'queued',
            result_json TEXT NOT NULL DEFAULT '{}',
            error_text TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""",
    ]
    with get_pg_connection() as conn:
        for stmt in ddl_statements:
            conn.execute(stmt)
        initialize_book_schema(conn, postgres=True)
        conn.commit()


def init_db(db_path: Path | None = None) -> Path:
    """Inicjalizuje schemat bazy (Neon PostgreSQL lub SQLite) i wykonuje dzienny backup SQLite."""
    if db_path is None and is_postgres_enabled():
        _init_postgres()
        return Path("neon://postgresql")
    target = get_db_path(db_path)
    if not config_loader.IS_VERCEL:
        _backup_database(target)

    with get_connection(target) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                permissions_json TEXT NOT NULL DEFAULT '[]',
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS user_settings (
                user_id INTEGER PRIMARY KEY,
                settings_json TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS flashcard_decks (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                subject TEXT NOT NULL DEFAULT 'Ogólne',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS flashcards (
                id TEXT PRIMARY KEY,
                deck_id TEXT NOT NULL,
                front TEXT NOT NULL,
                back TEXT NOT NULL,
                ease_factor REAL NOT NULL DEFAULT 2.5,
                interval_days INTEGER NOT NULL DEFAULT 0,
                next_review TEXT NOT NULL,
                reps INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (deck_id) REFERENCES flashcard_decks(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS desk_dash_decks (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Ogólne',
                cards_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS canva_queue_items (
                id TEXT PRIMARY KEY,
                template_id TEXT NOT NULL DEFAULT '',
                payload_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                scheduled_at TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS admin_audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                actor TEXT NOT NULL DEFAULT '',
                target TEXT NOT NULL DEFAULT '',
                ip_address TEXT NOT NULL DEFAULT '',
                details TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'info',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cloud_kv (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS remote_jobs (
                id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL DEFAULT 1,
                job_type TEXT NOT NULL,
                payload_json TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'queued',
                result_json TEXT NOT NULL DEFAULT '{}',
                error_text TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        initialize_book_schema(conn)
        _ensure_column(conn, "users", "last_login_at", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "flashcard_decks", "user_id", "INTEGER NOT NULL DEFAULT 1")
        _ensure_column(conn, "desk_dash_decks", "user_id", "INTEGER NOT NULL DEFAULT 1")
        _ensure_column(conn, "canva_queue_items", "user_id", "INTEGER NOT NULL DEFAULT 1")
        _ensure_column(conn, "books", "bookmark_page", "INTEGER NOT NULL DEFAULT 1")
        conn.commit()
    return target
