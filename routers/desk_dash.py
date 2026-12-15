"""
Cel pliku:
    Router FastAPI modułu Learning OS: Desk Dash (konfiguracja, zestawy pytań JSON, Ghost Run i Auto-Sync słabych punktów).

Format danych wejściowych:
    `DeskDashConfigPayload`, `DeskDashDeckPayload`, `DeskDashGhostPayload`, `DeskDashWeakPointsPayload`.

Format danych wyjściowych:
    Zestawy JSON, raporty walidacji, zapisy przejazdów Ghost Run oraz status synchronizacji z Mapą Myśli.

Klucze używane z `config.json`:
    `learning_os.desk_dash.*`.
"""

from __future__ import annotations
import asyncio
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from pydantic import BaseModel, Field, ValidationError
from starlette.background import BackgroundTask

from config_loader import load_config, save_config
from engines.audio.voices_catalog import VoiceCatalogService
from engines.audio.voicestudio_engine import DEFAULT_POLISH_VOICE_ID, VoiceStudioAudioEngine
from engines.canva import CanvaApiError, CanvaAutofillService, CanvaClient, format_canva_error_message
from engines.composer import FFmpegComposer
from engines.gemini_web_bot import GeminiWebBot, open_login_browser_process, reset_bot_state
from engines.learning_os import STUDIO_ARTIFACT_TYPES
from engines.sources.source_loader import SourceItem, SourceLoader
from engines.subtitles.ass_generator import SubtitlePresetStore, SubtitleStyleConfig
from engines.subtitles.pro_renderer import ProSubtitleRenderer
from engines.visual.notebooklm_engine import NotebookLMVisualEngine
from routers import dependencies as deps
router = APIRouter()

class DeskDashConfigPayload(BaseModel):
    app_url: str = ""
    local_dir: str | None = None

class DeskDashDeckPayload(BaseModel):
    raw_json: str | dict[str, Any]

class DeskDashGhostPayload(BaseModel):
    deck_id: str
    score: int
    elapsed_sec: float = 0.0
    best_run_timeline: list[dict[str, Any]] = Field(default_factory=list)

class DeskDashWeakPointsPayload(BaseModel):
    deck_id: str
    notebook_url: str | None = None
    mistakes: list[dict[str, Any]] = Field(default_factory=list)

@router.get("/api/desk-dash/config")
async def api_desk_dash_get_config() -> dict[str, Any]:
    """Zwraca konfigurację integracji z aplikacją Desk Dash."""
    return deps.resolve_dep("DESK_DASH_SERVICE").get_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))

@router.post("/api/desk-dash/config")
async def api_desk_dash_save_config(payload: DeskDashConfigPayload) -> dict[str, Any]:
    """Zapisuje adres URL i ścieżkę aplikacji Desk Dash."""
    return deps.resolve_dep("DESK_DASH_SERVICE").update_config(payload.app_url, payload.local_dir)

@router.get("/api/desk-dash/decks")
async def api_desk_dash_list_decks() -> dict[str, Any]:
    """Zwraca wszystkie zestawy JSON dla Desk Dash."""
    return {"decks": deps.resolve_dep("DESK_DASH_SERVICE").list_decks()}

@router.post("/api/desk-dash/decks/validate")
async def api_desk_dash_validate_deck(payload: DeskDashDeckPayload) -> dict[str, Any]:
    """Waliduje strukturę zestawu JSON dla Desk Dash."""
    return deps.resolve_dep("DESK_DASH_SERVICE").validate_deck_json(payload.raw_json)

@router.post("/api/desk-dash/decks")
async def api_desk_dash_save_deck(payload: DeskDashDeckPayload) -> dict[str, Any]:
    """Zapisuje zwalidowany zestaw JSON w magazynie Desk Dash."""
    try:
        return deps.resolve_dep("DESK_DASH_SERVICE").save_deck(payload.raw_json)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.delete("/api/desk-dash/decks/{deck_id}")
async def api_desk_dash_delete_deck(deck_id: str) -> dict[str, Any]:
    """Usuwa zestaw Desk Dash po identyfikatorze."""
    try:
        decks = deps.resolve_dep("DESK_DASH_SERVICE").delete_deck(deck_id)
        return {"decks": decks}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

@router.get("/api/desk-dash/ghost/{deck_id}")
async def api_desk_dash_get_ghost(deck_id: str) -> dict[str, Any]:
    """Zwraca najlepszy zapisany przejazd (Ghost Run) dla zestawu pytań."""
    return {"best_run": deps.resolve_dep("DESK_DASH_SERVICE").get_ghost_run(deck_id)}

@router.post("/api/desk-dash/ghost")
async def api_desk_dash_save_ghost(payload: DeskDashGhostPayload) -> dict[str, Any]:
    """Zapisuje najlepszy przejazd użytkownika (`best_run_timeline`) w trybie Ghost Run."""
    return deps.resolve_dep("DESK_DASH_SERVICE").save_ghost_run(
        payload.deck_id,
        payload.score,
        payload.elapsed_sec,
        payload.best_run_timeline,
    )

@router.post("/api/desk-dash/sync-weak-points")
async def api_desk_dash_sync_weak_points(payload: DeskDashWeakPointsPayload) -> dict[str, Any]:
    """Auto-Sync błędów z Desk Dash do węzłów Mapy Myśli v2 powiązanego notatnika."""
    counts = deps.resolve_dep("DESK_DASH_SERVICE").record_mistakes(payload.deck_id, payload.mistakes)
    nb_url = (payload.notebook_url or "").strip() or None
    if not nb_url:
        deck_match = next(
            (d for d in deps.resolve_dep("DESK_DASH_SERVICE").list_decks() if str(d.get("id")) == str(payload.deck_id)),
            None,
        )
        if deck_match:
            nb_url = str(deck_match.get("notebook_url") or deck_match.get("notebook_id") or "").strip() or None
    if not nb_url:
        return {"synced_count": 0, "updated_nodes": [], "message": ""}
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").sync_weak_points_to_mind_map(nb_url, payload.mistakes, counts)
    except ValueError:
        return {"synced_count": 0, "updated_nodes": [], "message": ""}

