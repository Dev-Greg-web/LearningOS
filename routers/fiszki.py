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

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from database import FlashcardRepository
from routers.auth import require_module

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
async def api_list_flashcard_decks(request: Request) -> dict[str, Any]:
    """Zwraca wszystkie talie fiszek zapisane w SQLite dla zalogowanego użytkownika."""
    user = require_module(request, "fiszki")
    return {"decks": _REPO.list_decks(user_id=user["id"])}


@router.post("/api/fiszki/decks")
async def api_upsert_flashcard_deck(payload: FlashcardDeckPayload, request: Request) -> dict[str, Any]:
    """Tworzy lub aktualizuje talię fiszek w SQLite."""
    user = require_module(request, "fiszki")
    saved = _REPO.upsert_deck(payload.model_dump(), user_id=user["id"])
    return {"ok": True, "deck": saved}


@router.post("/api/fiszki/sync")
async def api_sync_flashcard_decks(payload: FlashcardSyncPayload, request: Request) -> dict[str, Any]:
    """Jednorazowa synchronizacja talii z `localStorage` do SQLite."""
    user = require_module(request, "fiszki")
    imported = 0
    for deck in payload.decks:
        if isinstance(deck, dict) and deck.get("name"):
            _REPO.upsert_deck(deck, user_id=user["id"])
            imported += 1
    return {"ok": True, "imported": imported, "decks": _REPO.list_decks(user_id=user["id"])}


@router.patch("/api/fiszki/cards/{card_id}/progress")
async def api_update_card_progress(card_id: str, payload: CardProgressPayload, request: Request) -> dict[str, Any]:
    """Zapisuje postęp nauki (Spaced Repetition) pojedynczej fiszki w SQLite."""
    require_module(request, "fiszki")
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
async def api_delete_flashcard_deck(deck_id: str, request: Request) -> dict[str, Any]:
    """Usuwa talię fiszek z SQLite."""
    user = require_module(request, "fiszki")
    deleted = _REPO.delete_deck(deck_id, user_id=user["id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Nie znaleziono talii")
    return {"ok": True}
