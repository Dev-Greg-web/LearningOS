"""
Cel pliku:
    Cienka fasada pakietu `database/` eksportująca funkcje połączenia, inicjalizacji, migracji i repozytoriów SQLite.

Format danych wejściowych:
    Wywołania funkcji z `main.py`, `routers/*` oraz `tests/*`.

Format danych wyjściowych:
    Połączenia `sqlite3.Connection` oraz słowniki/listy rekordów z `data/learning_os.db`.

Klucze używane z `config.json`:
    Brak.
"""

from database.book_repository import BookRepository
from database.cloud_repository import CloudRepository
from database.connection import get_connection, get_db_path, init_db
from database.migrations import run_migrations
from database.repositories import (
    CanvaQueueRepository,
    DeskDashRepository,
    FlashcardRepository,
)
from database.users import ALL_MODULES, UserRepository, hash_password, verify_password

__all__ = [
    "get_db_path",
    "get_connection",
    "init_db",
    "run_migrations",
    "FlashcardRepository",
    "BookRepository",
    "CloudRepository",
    "DeskDashRepository",
    "CanvaQueueRepository",
    "UserRepository",
    "ALL_MODULES",
    "hash_password",
    "verify_password",
]
