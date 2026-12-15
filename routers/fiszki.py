"""
Cel pliku:
    Router FastAPI modułu Learning OS: Fiszki (trwały zapis talii i postępu Spaced Repetition w SQLite `data/learning_os.db`).

Format danych wejściowych:
    `FlashcardDeckPayload`, `FlashcardSyncPayload`, `CardProgressPayload`.

Format danych wyjściowych:
    Listy talii fiszek i statusy operacji CRUD w formacie JSON.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from database import FlashcardRepository

router = APIRouter()
_REPO = FlashcardRepository()


class FlashcardDeckPayload(BaseModel):
    id: str | None = None
    name: str
    subject: str = "Ogólne"
    cards: list[dict[str, Any]] = Field(default_factory=list)


class FlashcardSyncPayload(BaseModel):
    decks: list[dict[str, Any]] = Field(default_factory=list)


class CardProgressPayload(BaseModel):
    ease_factor: float = 2.5
    interval_days: int = 0
    next_review: str
    reps: int = 0


@router.get("/api/fiszki/decks")
async def api_list_flashcard_decks() -> dict[str, Any]:
    """Zwraca wszystkie talie fiszek zapisane w SQLite."""
    return {"decks": _REPO.list_decks()}


@router.post("/api/fiszki/decks")
async def api_upsert_flashcard_deck(payload: FlashcardDeckPayload) -> dict[str, Any]:
    """Tworzy lub aktualizuje talię fiszek w SQLite."""
    saved = _REPO.upsert_deck(payload.model_dump())
    return {"ok": True, "deck": saved}


@router.post("/api/fiszki/sync")
async def api_sync_flashcard_decks(payload: FlashcardSyncPayload) -> dict[str, Any]:
    """Jednorazowa synchronizacja talii z `localStorage` do SQLite."""
    imported = 0
    for deck in payload.decks:
        if isinstance(deck, dict) and deck.get("name"):
            _REPO.upsert_deck(deck)
            imported += 1
    return {"ok": True, "imported": imported, "decks": _REPO.list_decks()}


@router.patch("/api/fiszki/cards/{card_id}/progress")
async def api_update_card_progress(card_id: str, payload: CardProgressPayload) -> dict[str, Any]:
    """Zapisuje postęp nauki (Spaced Repetition) pojedynczej fiszki w SQLite."""
    ok = _REPO.update_card_progress(
        card_id=card_id,
        ease_factor=payload.ease_factor,
        interval_days=payload.interval_days,
        next_review=payload.next_review,
        reps=payload.reps,
    )
    if not ok:
        raise HTTPException(status_code=404, detail="Nie znaleziono fiszki")
    return {"ok": True}


@router.delete("/api/fiszki/decks/{deck_id}")
async def api_delete_flashcard_deck(deck_id: str) -> dict[str, Any]:
    """Usuwa talię fiszek z SQLite."""
    deleted = _REPO.delete_deck(deck_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Nie znaleziono talii")
    return {"ok": True}
