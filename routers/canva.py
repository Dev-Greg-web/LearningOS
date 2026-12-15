"""
Cel pliku:
    Router FastAPI dla integracji Canva Connect API (OAuth PKCE, status, szablony i konfiguracja).

Format danych wejściowych:
    `CanvaConfigUpdateRequest`, parametry callbacku OAuth oraz `template_id`.

Format danych wyjściowych:
    Przekierowania OAuth, status połączenia Canvy i listy szablonów/datasetów JSON.

Klucze używane z `config.json`:
    `canva.*`.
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

class CanvaConfigUpdateRequest(BaseModel):
    """Żądanie zapisu poświadczeń Canva OAuth (`.env`) oraz ID szablonów w `config.json`."""

    client_id: str | None = None
    client_secret: str | None = None
    redirect_uri: str | None = None
    chart_template_id: str = ""
    table_template_id: str = ""
    thumbnail_template_id: str = ""
    is_brand_template: bool = False

@router.get("/api/canva/auth")
async def api_canva_auth() -> RedirectResponse:
    """Rozpoczyna przepływ OAuth 2.0 PKCE i przekierowuje użytkownika do ekranu zgody Canvy."""
    try:
        auth_url, _, _ = deps.resolve_dep("CANVA_CLIENT").build_authorization_url()
        return RedirectResponse(url=auth_url, status_code=302)
    except CanvaApiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

@router.get("/api/canva/callback")
async def api_canva_callback(
    code: str = "",
    state: str = "",
    error: str = "",
    error_description: str = "",
) -> RedirectResponse:
    """Odbiera kod OAuth z Canvy, wymienia go na tokeny PKCE i wraca do aplikacji."""
    if error:
        msg = format_canva_error_message(403, f"{error}: {error_description}".strip(": "))
        return RedirectResponse(url=f"/?{urlencode({'canva_error': msg})}", status_code=302)
    if not code or not state:
        msg = "Brak parametru `code` lub `state` w odpowiedzi zwrotnej Canva OAuth."
        return RedirectResponse(url=f"/?{urlencode({'canva_error': msg})}", status_code=302)
    try:
        await deps.resolve_dep("CANVA_CLIENT").exchange_code(code=code, state=state)
        return RedirectResponse(url="/?canva=connected", status_code=302)
    except CanvaApiError as exc:
        return RedirectResponse(url=f"/?{urlencode({'canva_error': str(exc)})}", status_code=302)
    except Exception as exc:
        return RedirectResponse(url=f"/?{urlencode({'canva_error': str(exc)})}", status_code=302)

@router.get("/api/canva/status")
async def api_canva_status() -> dict[str, Any]:
    """Zwraca stan połączenia OAuth Canvy, nazwę profilu (`/v1/users/me`) i zapisane szablony."""

    deps.update_runtime_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))
    status = await deps.resolve_dep("CANVA_CLIENT").get_status(verify_remote=True)
    return {
        **status,
        "credentials": deps.resolve_dep("CANVA_CLIENT").get_public_credentials(),
        "templates": deps.resolve_dep("CONFIG").get("canva", {}),
    }

@router.post("/api/canva/config")
async def api_canva_save_config(payload: CanvaConfigUpdateRequest) -> dict[str, Any]:
    """Zapisuje klucze aplikacji Canva do `.env` oraz ID szablonów do `config.json`."""

    creds = deps.resolve_dep("CANVA_CLIENT").save_credentials(
        client_id=payload.client_id,
        client_secret=payload.client_secret,
        redirect_uri=payload.redirect_uri,
    )
    deps.update_runtime_config(save_config(
        {
            "canva": {
                "chart_template_id": payload.chart_template_id.strip(),
                "table_template_id": payload.table_template_id.strip(),
                "thumbnail_template_id": payload.thumbnail_template_id.strip(),
                "is_brand_template": bool(payload.is_brand_template),
            }
        },
        deps.resolve_dep("BASE_DIR") / "config.json",
    ))
    return {"saved": True, "credentials": creds, "templates": deps.resolve_dep("CONFIG").get("canva", {})}

@router.post("/api/canva/disconnect")
async def api_canva_disconnect() -> dict[str, Any]:
    """Usuwa lokalne tokeny Canva z `config/canva_tokens.json`."""
    deps.resolve_dep("CANVA_CLIENT").disconnect()
    return {"disconnected": True}

@router.get("/api/canva/templates")
async def api_canva_list_templates(query: str = "") -> dict[str, Any]:
    """Pobiera listę projektów (`GET /v1/designs`) oraz szablonów marki (`GET /v1/brand-templates`)."""
    service = CanvaAutofillService(deps.resolve_dep("CANVA_CLIENT"), deps.resolve_dep("CANVA_ASSETS_DIR"))
    designs: list[dict[str, Any]] = []
    brand_templates: list[dict[str, Any]] = []
    warnings: list[str] = []

    try:
        designs = await service.list_designs(query=query)
    except CanvaApiError as exc:
        if exc.status_code == 401:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        warnings.append(str(exc))

    try:
        brand_templates = await service.list_brand_templates(query=query)
    except CanvaApiError as exc:
        warnings.append(str(exc))

    return {
        "designs": designs,
        "brand_templates": brand_templates,
        "warnings": warnings,
    }

@router.get("/api/canva/templates/{template_id}/dataset")
async def api_canva_template_dataset(template_id: str) -> dict[str, Any]:
    """Odczytuje pola danych szablonu marki (`GET /v1/brand-templates/{id}/dataset`)."""
    service = CanvaAutofillService(deps.resolve_dep("CANVA_CLIENT"), deps.resolve_dep("CANVA_ASSETS_DIR"))
    try:
        return await service.get_brand_template_dataset(template_id)
    except CanvaApiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

