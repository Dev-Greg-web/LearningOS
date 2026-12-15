"""
Cel pliku:
    Repozytoria CRUD dla tabel SQLite: `flashcard_decks`, `flashcards`, `desk_dash_decks` oraz `canva_queue_items`.

Format danych wejściowych:
    Słowniki i identyfikatory przekazywane z routerów FastAPI oraz modułu migracji.

Format danych wyjściowych:
    Listy i słowniki Pythona gotowe do serializacji JSON.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from database.connection import get_connection


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class FlashcardRepository:
    """Operacje CRUD dla talii fiszek i pojedynczych fiszek (Spaced Repetition)."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path

    def list_decks(self, user_id: int = 1) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            decks = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM flashcard_decks WHERE user_id = ? ORDER BY updated_at DESC",
                    (user_id,),
                ).fetchall()
            ]
            for deck in decks:
                cards = conn.execute("SELECT * FROM flashcards WHERE deck_id = ? ORDER BY rowid ASC", (deck["id"],)).fetchall()
                deck["cards"] = [dict(c) for c in cards]
            return decks

    def upsert_deck(self, deck: dict[str, Any], user_id: int = 1) -> dict[str, Any]:
        now = _now_iso()
        deck_id = str(deck.get("id") or f"deck_{uuid.uuid4().hex[:10]}")
        name = str(deck.get("name") or "Nowa talia").strip()
        subject = str(deck.get("subject") or "Ogólne").strip()
        created_at = str(deck.get("created_at") or now)
        cards = deck.get("cards") or []

        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO flashcard_decks (id, user_id, name, subject, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name, subject=excluded.subject, updated_at=excluded.updated_at
                WHERE flashcard_decks.user_id = excluded.user_id
                """,
                (deck_id, user_id, name, subject, created_at, now),
            )
            conn.execute("DELETE FROM flashcards WHERE deck_id = ?", (deck_id,))
            for card in cards:
                card_id = str(card.get("id") or f"card_{uuid.uuid4().hex[:10]}")
                conn.execute(
                    """
                    INSERT INTO flashcards (id, deck_id, front, back, ease_factor, interval_days, next_review, reps)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        card_id,
                        deck_id,
                        str(card.get("front") or ""),
                        str(card.get("back") or ""),
                        float(card.get("ease_factor", 2.5)),
                        int(card.get("interval_days", 0)),
                        str(card.get("next_review") or now),
                        int(card.get("reps", 0)),
                    ),
                )
            conn.commit()
        return {"id": deck_id, "name": name, "subject": subject, "created_at": created_at, "updated_at": now, "cards": cards}

    def update_card_progress(self, card_id: str, ease_factor: float, interval_days: int, next_review: str, reps: int) -> bool:
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                "UPDATE flashcards SET ease_factor=?, interval_days=?, next_review=?, reps=? WHERE id=?",
                (ease_factor, interval_days, next_review, reps, card_id),
            )
            conn.commit()
            return cur.rowcount > 0

    def delete_deck(self, deck_id: str, user_id: int = 1) -> bool:
        with get_connection(self.db_path) as conn:
            cur = conn.execute("DELETE FROM flashcard_decks WHERE id = ? AND user_id = ?", (deck_id, user_id))
            conn.commit()
            return cur.rowcount > 0


class DeskDashRepository:
    """Operacje CRUD dla talii pytań Desk Dash."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path

    def list_decks(self, user_id: int = 1) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM desk_dash_decks WHERE user_id = ? ORDER BY updated_at DESC", (user_id,)).fetchall()
            result: list[dict[str, Any]] = []
            for row in rows:
                item = dict(row)
                try:
                    item["cards"] = json.loads(item["cards_json"])
                except Exception:
                    item["cards"] = []
                result.append(item)
            return result

    def upsert_deck(self, deck_id: str, title: str, category: str, cards: Any, user_id: int = 1) -> dict[str, Any]:
        now = _now_iso()
        cards_json = cards if isinstance(cards, str) else json.dumps(cards, ensure_ascii=False)
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO desk_dash_decks (id, user_id, title, category, cards_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET title=excluded.title, category=excluded.category,
                    cards_json=excluded.cards_json, updated_at=excluded.updated_at
                WHERE desk_dash_decks.user_id = excluded.user_id
                """,
                (deck_id, user_id, title, category, cards_json, now),
            )
            conn.commit()
        return {"id": deck_id, "user_id": user_id, "title": title, "category": category, "updated_at": now}

    def delete_deck(self, deck_id: str, user_id: int = 1) -> bool:
        with get_connection(self.db_path) as conn:
            cur = conn.execute("DELETE FROM desk_dash_decks WHERE id = ? AND user_id = ?", (deck_id, user_id))
            conn.commit()
            return cur.rowcount > 0


class CanvaQueueRepository:
    """Operacje CRUD dla kolejki Canva Bulk Create."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path

    def list_items(self) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            rows = conn.execute("SELECT * FROM canva_queue_items ORDER BY created_at ASC").fetchall()
            items: list[dict[str, Any]] = []
            for row in rows:
                d = dict(row)
                try:
                    d["payload"] = json.loads(d["payload_json"])
                except Exception:
                    d["payload"] = {}
                items.append(d)
            return items

    def upsert_item(self, item_id: str, template_id: str, payload: Any, status: str = "queued", scheduled_at: str = "") -> dict[str, Any]:
        now = _now_iso()
        payload_json = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO canva_queue_items (id, template_id, payload_json, status, scheduled_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET template_id=excluded.template_id, payload_json=excluded.payload_json,
                    status=excluded.status, scheduled_at=excluded.scheduled_at
                """,
                (item_id, template_id, payload_json, status, scheduled_at, now),
            )
            conn.commit()
        return {"id": item_id, "template_id": template_id, "status": status, "scheduled_at": scheduled_at, "created_at": now}
