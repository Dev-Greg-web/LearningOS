"""
Cel pliku:
    Router FastAPI dla presetów napisów wideo (`/api/subtitle-presets/*`).

Format danych wejściowych:
    `SubtitlePresetSaveRequest` z konfiguracją `SubtitleStyleConfig`.

Format danych wyjściowych:
    Lista wbudowanych i własnych presetów stylów napisów w formacie JSON.

Klucze używane z `config.json`:
    Brak (presety zapisywane w `config/subtitle_presets.json`).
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

class SubtitlePresetSaveRequest(BaseModel):
    """Żądanie zapisu własnego presetu napisów do `config/subtitle_presets.json`."""

    name: str
    config: SubtitleStyleConfig

@router.get("/api/subtitle-presets")
async def api_list_subtitle_presets() -> dict[str, Any]:
    """Zwraca 5 wbudowanych oraz zapisane własne presety stylów napisów."""
    return {"presets": SubtitlePresetStore.list_presets(deps.resolve_dep("SUBTITLE_PRESETS_PATH"))}

@router.post("/api/subtitle-presets")
async def api_save_subtitle_preset(payload: SubtitlePresetSaveRequest) -> dict[str, Any]:
    """Zapisuje aktualną konfigurację napisów jako własny preset w `config/subtitle_presets.json`."""
    try:
        preset = SubtitlePresetStore.save_preset(deps.resolve_dep("SUBTITLE_PRESETS_PATH"), payload.name, payload.config)
        return {"preset": preset, "presets": SubtitlePresetStore.list_presets(deps.resolve_dep("SUBTITLE_PRESETS_PATH"))}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.delete("/api/subtitle-presets/{preset_id}")
async def api_delete_subtitle_preset(preset_id: str) -> dict[str, Any]:
    """Usuwa własny preset napisów po ID z `config/subtitle_presets.json`."""
    try:
        deleted = SubtitlePresetStore.delete_preset(deps.resolve_dep("SUBTITLE_PRESETS_PATH"), preset_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Nie znaleziono presetu '{preset_id}'.")
        return {"ok": True, "presets": SubtitlePresetStore.list_presets(deps.resolve_dep("SUBTITLE_PRESETS_PATH"))}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

