"""
Cel pliku:
    Jednorazowy, idempotentny importer danych z dotychczasowych plików JSON (`data/desk_dash_decks.json`, `temp/canva_bulk_queue.json`) do SQLite.

Format danych wejściowych:
    Pliki JSON w `data/` i `temp/`.

Format danych wyjściowych:
    Słownik podsumowania liczby zaimportowanych rekordów.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import config_loader

PROJECT_ROOT = getattr(config_loader, "PROJECT_ROOT", Path(__file__).resolve().parent.parent)
from database.connection import get_connection
from database.repositories import CanvaQueueRepository, DeskDashRepository


def _table_is_empty(table: str, db_path: Path | None = None) -> bool:
    with get_connection(db_path) as conn:
        row = conn.execute(f"SELECT COUNT(*) AS cnt FROM {table}").fetchone()
        return int(row["cnt"]) == 0


def run_migrations(db_path: Path | None = None, base_dir: Path | None = None) -> dict[str, int]:
    """Importuje istniejące zestawy z plików JSON do SQLite, jeśli docelowe tabele są puste."""
    root = base_dir or PROJECT_ROOT
    imported = {"desk_dash_decks": 0, "canva_queue_items": 0}

    desk_file = root / "data" / "desk_dash_decks.json"
    if desk_file.is_file() and _table_is_empty("desk_dash_decks", db_path):
        try:
            raw = json.loads(desk_file.read_text(encoding="utf-8"))
            decks: list[Any] = raw if isinstance(raw, list) else raw.get("decks", [])
            repo = DeskDashRepository(db_path)
            for idx, d in enumerate(decks):
                if not isinstance(d, dict):
                    continue
                deck_id = str(d.get("id") or f"dd_migrated_{idx}")
                title = str(d.get("title") or d.get("name") or f"Talia {idx + 1}")
                category = str(d.get("category") or "Ogólne")
                cards = d.get("cards") if "cards" in d else d
                repo.upsert_deck(deck_id, title, category, cards)
                imported["desk_dash_decks"] += 1
        except Exception:
            pass

    canva_file = root / "temp" / "canva_bulk_queue.json"
    if canva_file.is_file() and _table_is_empty("canva_queue_items", db_path):
        try:
            raw = json.loads(canva_file.read_text(encoding="utf-8"))
            items: list[Any] = raw if isinstance(raw, list) else raw.get("queue", raw.get("items", []))
            repo = CanvaQueueRepository(db_path)
            for item in items:
                if not isinstance(item, dict):
                    continue
                item_id = str(item.get("id") or f"cb_{uuid.uuid4().hex[:10]}")
                repo.upsert_item(
                    item_id=item_id,
                    template_id=str(item.get("template_id") or ""),
                    payload=item,
                    status=str(item.get("status") or "queued"),
                    scheduled_at=str(item.get("scheduled_at") or ""),
                )
                imported["canva_queue_items"] += 1
        except Exception:
            pass

    return imported
