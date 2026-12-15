"""
Cel pliku:
    Router FastAPI modułu Learning OS: Notebook Manager (notatniki, źródła, czat NLM, zadania Studio oraz `/api/notebooklm/*`).

Format danych wejściowych:
    Modele Pydantic żądań notatnika, źródeł, czatu oraz generatorów Studio.

Format danych wyjściowych:
    Stan notatnika JSON, odpowiedzi czatu z cytowaniami oraz statusy zadań Studio.

Klucze używane z `config.json`:
    `gemini_web.*`, `visual.notebooklm.*`.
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

from config_loader import IS_VERCEL, load_config, save_config
from database import CloudRepository
from engines.audio.voices_catalog import VoiceCatalogService
from engines.audio.voicestudio_engine import DEFAULT_POLISH_VOICE_ID, VoiceStudioAudioEngine
from engines.canva import CanvaApiError, CanvaAutofillService, CanvaClient, format_canva_error_message
from engines.composer import FFmpegComposer
from engines.gemini_web_bot import GeminiWebBot, open_login_browser_process, reset_bot_state
from engines.learning_os import STUDIO_ARTIFACT_TYPES
from engines.learning_os.notebook_manager.workspace_scraper import (
    load_notebooks_list_cache,
    save_notebooks_list_cache,
)
from engines.sources.source_loader import SourceItem, SourceLoader
from engines.subtitles.ass_generator import SubtitlePresetStore, SubtitleStyleConfig
from engines.subtitles.pro_renderer import ProSubtitleRenderer
from engines.visual.notebooklm_engine import NotebookLMVisualEngine
from routers import dependencies as deps
router = APIRouter()

class NotebookBriefRequest(BaseModel):
    """Żądanie wyciągnięcia esencji (planu prezentacji) z notatnika NotebookLM."""

    notebook_url: str | None = None
    notebook_title: str | None = None
    topic: str | None = None

class NotebookTopicPayload(BaseModel):
    topic: str

class NotebookExistingPayload(BaseModel):
    notebook_url: str
    title: str | None = None

class NotebookAddSourcePayload(BaseModel):
    notebook_url: str
    source_type: Literal["url", "text", "file"] = "text"
    value: str
    title: str | None = None

class NotebookToggleSourcePayload(BaseModel):
    notebook_url: str
    source_id: str
    selected: bool

class NotebookChatPayload(BaseModel):
    notebook_url: str
    prompt: str
    mode_chip: str | None = None

class NotebookStudioGeneratePayload(BaseModel):
    notebook_url: str
    artifact_type: str
    mode: Literal["notebooklm", "custom"] = "notebooklm"
    options: dict[str, Any] = Field(default_factory=dict)

class NotebookPinChatPayload(BaseModel):
    notebook_url: str
    reply_text: str
    title: str | None = None
    parent_id: str = "root"

@router.get("/api/notebooklm/notebooks")
async def api_list_notebooklm_notebooks(force_refresh: bool = False) -> dict[str, Any]:
    """Zwraca listę notatników z trwałego cache `data/notebooks_cache.json` lub z Google (gdy `force_refresh=true`)."""

    cache_path = deps.resolve_dep("NOTEBOOKS_CACHE_PATH")
    if not force_refresh:
        cached = load_notebooks_list_cache(cache_path)
        if cached is not None:
            return {
                "notebooks": cached["notebooks"],
                "source": "cache",
                "updated_at": cached["updated_at"],
            }

    deps.update_runtime_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))
    try:
        engine = deps.resolve_dep("REGISTRY").get_visual_engine("notebooklm", deps.resolve_dep("CONFIG"))
        notebooks = await engine.list_user_notebooks()
        saved = save_notebooks_list_cache(cache_path, notebooks)
        return {
            "notebooks": saved["notebooks"],
            "source": "live",
            "updated_at": saved["updated_at"],
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/notebooklm/extract-brief")
async def api_extract_notebooklm_brief(payload: NotebookBriefRequest) -> dict[str, str]:
    """Otwiera notatnik NotebookLM i wyciąga uporządkowany plan prezentacji (AI Brief)."""

    deps.update_runtime_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))
    try:
        engine = deps.resolve_dep("REGISTRY").get_visual_engine("notebooklm", deps.resolve_dep("CONFIG"))
        brief = await engine.extract_brief(
            notebook_url=(payload.notebook_url or "").strip(),
            notebook_title=(payload.notebook_title or "").strip(),
            topic=(payload.topic or "").strip(),
        )
        return {"brief": brief}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

def _enqueue_cloud_job(job_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    job = CloudRepository().enqueue_remote_job(job_type, payload, user_id=1)
    return {"queued": True, "job_id": job["id"], "status": job.get("status", "queued")}


@router.get("/api/notebook-manager/notebooks")
async def api_notebook_manager_list_notebooks(force_refresh: bool = False) -> dict[str, Any]:
    """Zwraca listę notatników z trwałego cache `data/notebooks_cache.json` lub z Google (gdy `force_refresh=true`)."""
    cache_path = deps.resolve_dep("NOTEBOOKS_CACHE_PATH")
    if IS_VERCEL:
        if force_refresh:
            return _enqueue_cloud_job("nlm_list", {})
        kv = CloudRepository().get_kv("notebooks_cache")
        if isinstance(kv, dict) and kv.get("notebooks") is not None:
            return {"notebooks": kv["notebooks"], "studio_types": STUDIO_ARTIFACT_TYPES, "source": "cloud_cache", "updated_at": kv.get("updated_at")}
    if not force_refresh:
        cached = load_notebooks_list_cache(cache_path)
        if cached is not None:
            return {
                "notebooks": cached["notebooks"],
                "studio_types": STUDIO_ARTIFACT_TYPES,
                "source": "cache",
                "updated_at": cached["updated_at"],
            }

    try:
        engine = deps.resolve_dep("REGISTRY").get_visual_engine("notebooklm", load_config(deps.resolve_dep("BASE_DIR") / "config.json"))
        notebooks = await engine.list_user_notebooks()
        saved = save_notebooks_list_cache(cache_path, notebooks)
        return {
            "notebooks": saved["notebooks"],
            "studio_types": STUDIO_ARTIFACT_TYPES,
            "source": "live",
            "updated_at": saved["updated_at"],
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/notebook-manager/open-topic")
async def api_notebook_manager_open_topic(payload: NotebookTopicPayload) -> dict[str, Any]:
    """Tworzy nowy notatnik z tematu i uruchamia Fast Research (Discover / Web search)."""
    if IS_VERCEL:
        return _enqueue_cloud_job("nlm_create_topic", {"topic": payload.topic})
    try:
        return await deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").create_from_topic(payload.topic)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/notebook-manager/open-sources")
async def api_notebook_manager_open_sources(
    title: str = Form("Moje źródła — Learning OS"),
    urls_text: str = Form(""),
    folder_path: str = Form(""),
    files: list[UploadFile] = File(default=[]),
) -> dict[str, Any]:
    """Tworzy nowy notatnik z własnych źródeł (folder Brain, wgrane pliki, linki WWW/YouTube)."""
    urls = [ln.strip() for ln in urls_text.splitlines() if ln.strip()]
    pasted_texts: list[dict[str, str]] = []
    saved_files: list[str] = []

    if folder_path.strip():
        try:
            items = SourceLoader.scan_folder(folder_path.strip())
            for it in items[:12]:
                pasted_texts.append({"title": it.title, "content": it.content})
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Błąd skanowania folderu: {exc}") from exc

    upload_dir = deps.resolve_dep("TEMP_DIR") / "notebook_manager_uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    for up in files:
        if not up.filename:
            continue
        safe_name = Path(up.filename).name
        dest = (upload_dir / safe_name).resolve()
        if dest.parent != upload_dir.resolve():
            continue
        raw_bytes = await up.read()
        if dest.suffix.lower() in {".txt", ".md"}:
            pasted_texts.append({"title": safe_name, "content": raw_bytes.decode("utf-8", errors="ignore")})
        else:
            dest.write_bytes(raw_bytes)
            saved_files.append(str(dest))

    try:
        return await deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").create_from_sources(
            title=title,
            urls=urls,
            pasted_texts=pasted_texts,
            file_paths=saved_files,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/notebook-manager/open-existing")
async def api_notebook_manager_open_existing(payload: NotebookExistingPayload) -> dict[str, Any]:
    """Otwiera istniejący notatnik z konta Google bez tworzenia nowego."""
    if IS_VERCEL:
        return _enqueue_cloud_job("nlm_open", {"notebook_url": payload.notebook_url, "title": payload.title})
    try:
        return await deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").open_existing_notebook(payload.notebook_url, payload.title)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.get("/api/notebook-manager/state")
async def api_notebook_manager_state(notebook_url: str) -> dict[str, Any]:
    """Zwraca zapisany stan i cache lokalny wybranego notatnika."""
    return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").load_cache(notebook_url)

@router.post("/api/notebook-manager/sources/add")
async def api_notebook_manager_add_source(payload: NotebookAddSourcePayload) -> dict[str, Any]:
    """Dodaje nowe źródło do aktywnego notatnika."""
    try:
        return await deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").add_source_to_notebook(
            payload.notebook_url, payload.source_type, payload.value, payload.title
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/notebook-manager/sources/toggle")
async def api_notebook_manager_toggle_source(payload: NotebookToggleSourcePayload) -> dict[str, Any]:
    """Przełącza zaznaczenie źródła w panelu Źródła."""
    return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").toggle_source(payload.notebook_url, payload.source_id, payload.selected)

@router.post("/api/notebook-manager/chat")
async def api_notebook_manager_chat(payload: NotebookChatPayload) -> dict[str, Any]:
    """Wysyła prompt przez Playwright do aktywnego czatu NLM i zwraca odpowiedź z cytowaniami."""
    if IS_VERCEL:
        return _enqueue_cloud_job("nlm_chat", {"notebook_url": payload.notebook_url, "prompt": payload.prompt, "mode_chip": payload.mode_chip})
    try:
        return await deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").send_chat_message(
            payload.notebook_url, payload.prompt, mode_chip=payload.mode_chip
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/notebook-manager/chat/pin-source")
async def api_notebook_manager_pin_chat_source(payload: NotebookPinChatPayload) -> dict[str, Any]:
    """Przypina odpowiedź z czatu jako nową notatkę/źródło w aktywnym notatniku."""
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").pin_chat_reply_as_source(
            payload.notebook_url, payload.reply_text, payload.title
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/api/notebook-manager/chat/to-mindmap")
async def api_notebook_manager_chat_to_mindmap(payload: NotebookPinChatPayload) -> dict[str, Any]:
    """Dodaje odpowiedź z czatu jako nowy kafelek na mapie myśli TapNote."""
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").add_chat_reply_as_mindmap_node(
            payload.notebook_url, payload.reply_text, payload.title, payload.parent_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/api/notebook-manager/studio/generate")
async def api_notebook_manager_studio_generate(payload: NotebookStudioGeneratePayload) -> dict[str, Any]:
    """Zleca generowanie artefaktu Studio w trybie `notebooklm` lub `custom` (Wersja własna)."""
    if IS_VERCEL and payload.mode == "notebooklm":
        return _enqueue_cloud_job("nlm_artifact", {"notebook_url": payload.notebook_url, "artifact_type": payload.artifact_type, "mode": payload.mode, "options": payload.options})
    try:
        res = deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").start_studio_generation(
            payload.notebook_url, payload.artifact_type, mode=payload.mode, options=payload.options
        )
        if res.get("mode") == "custom" and payload.artifact_type in ("audio_overview", "video_overview"):
            arts = (res.get("state") or {}).get("artifacts") or []
            if arts and arts[0].get("id"):
                res["state"] = await deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").ensure_custom_media(
                    payload.notebook_url, arts[0]["id"]
                )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.get("/api/notebook-manager/media/{filename}")
async def api_notebook_manager_media(filename: str) -> FileResponse:
    """Udostępnia lokalnie wygenerowane pliki audio/wideo z Notebook Managera."""
    safe_name = Path(filename).name
    target = (deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").media_dir / safe_name).resolve()
    if target.parent != deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").media_dir.resolve() or not target.is_file():
        raise HTTPException(status_code=404, detail="Nie znaleziono pliku multimedialnego.")
    return FileResponse(target)

@router.get("/api/notebook-manager/reports/suggested-templates")
async def api_notebook_manager_suggested_report_templates(notebook_url: str) -> dict[str, Any]:
    """Zwraca sugerowane szablony raportów dopasowane do aktywnego notatnika."""
    try:
        return {"templates": deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").get_suggested_report_templates(notebook_url)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.get("/api/notebook-manager/studio/tasks/{task_id}")
async def api_notebook_manager_studio_task(task_id: str) -> dict[str, Any]:
    """Zwraca postęp generowania artefaktu Studio."""
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").get_studio_task(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

