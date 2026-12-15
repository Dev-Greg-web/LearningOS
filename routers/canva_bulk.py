"""
Cel pliku:
    Router FastAPI modułu Learning OS: Canva Bulk Create (Auto-Unzip `.zip`, zgoda, kolejka publikacji 18:00).

Format danych wejściowych:
    `CanvaBulkFoldersPayload` oraz słownik ustawień publikacji.

Format danych wyjściowych:
    Stan kolejki, raport rozpakowanych klipów oraz harmonogram publikacji w JSON.

Klucze używane z `config.json`:
    `learning_os.canva_bulk.*`.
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

class CanvaBulkFoldersPayload(BaseModel):
    downloads_dir: str
    target_video_dir: str
    auto_watch: bool | None = None

@router.get("/api/canva-bulk/state")
async def api_canva_bulk_state() -> dict[str, Any]:
    """Zwraca pełny stan modułu Canva Bulk Create (ścieżki, oczekujące pliki, kolejka 18:00)."""
    return deps.resolve_dep("CANVA_BULK_SERVICE").get_state()

@router.post("/api/canva-bulk/folders")
async def api_canva_bulk_save_folders(payload: CanvaBulkFoldersPayload) -> dict[str, Any]:
    """Zapisuje trwale folder pobierania (.zip) oraz docelowy folder klipów wideo."""
    return deps.resolve_dep("CANVA_BULK_SERVICE").save_folder_config(
        payload.downloads_dir,
        payload.target_video_dir,
        payload.auto_watch,
    )

@router.post("/api/canva-bulk/scan-zips")
async def api_canva_bulk_scan_zips() -> dict[str, Any]:
    """Skanuje folder pobierania, automatycznie rozpakowuje nowe paczki `.zip` i czeka na zgodę przeniesienia."""
    try:
        return await asyncio.to_thread(deps.resolve_dep("CANVA_BULK_SERVICE").scan_and_auto_unzip)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/api/canva-bulk/move/approve")
async def api_canva_bulk_approve_move() -> dict[str, Any]:
    """Po wyraźnej zgodzie użytkownika przenosi klipy do folderu wideo i planuje publikację na 18:00."""
    try:
        return await asyncio.to_thread(deps.resolve_dep("CANVA_BULK_SERVICE").approve_pending_move)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/api/canva-bulk/move/cancel")
async def api_canva_bulk_cancel_move() -> dict[str, Any]:
    """Anuluje przeniesienie rozpakowanych klipów bez dotykania folderu wideo."""
    return deps.resolve_dep("CANVA_BULK_SERVICE").cancel_pending_move()

@router.post("/api/canva-bulk/settings")
async def api_canva_bulk_settings(payload: dict[str, Any]) -> dict[str, Any]:
    """Zapisuje prompt oraz konfigurację kolejki publikacji YouTube."""
    try:
        return deps.resolve_dep("CANVA_BULK_SERVICE").update_settings(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/api/canva-bulk/publish/start")
async def api_canva_bulk_publish_start() -> dict[str, Any]:
    """Uruchamia kolejkę publikacji klipów na YouTube (z zaplanowanymi slotami na 18:00)."""
    try:
        return deps.resolve_dep("CANVA_BULK_SERVICE").start_publish()
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/api/canva-bulk/publish/pause")
async def api_canva_bulk_publish_pause() -> dict[str, Any]:
    """Wstrzymuje kolejkę publikacji YouTube."""
    return deps.resolve_dep("CANVA_BULK_SERVICE").pause_publish()

@router.post("/api/canva-bulk/publish/resume")
async def api_canva_bulk_publish_resume() -> dict[str, Any]:
    """Wznawia kolejkę publikacji YouTube."""
    return deps.resolve_dep("CANVA_BULK_SERVICE").resume_publish()

@router.post("/api/canva-bulk/publish/stop")
async def api_canva_bulk_publish_stop() -> dict[str, Any]:
    """Zatrzymuje kolejkę publikacji YouTube."""
    return deps.resolve_dep("CANVA_BULK_SERVICE").stop_publish()

@router.post("/api/canva-bulk/publish/retry-failed")
async def api_canva_bulk_publish_retry_failed() -> dict[str, Any]:
    """Przywraca błędne klipy do ponownego wysłania."""
    return deps.resolve_dep("CANVA_BULK_SERVICE").retry_failed()

