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

from config_loader import IS_VERCEL, PROJECT_ROOT, load_config
from database import CloudRepository
from engines.learning_os import STUDIO_ARTIFACT_TYPES
from engines.learning_os.notebook_manager.workspace_scraper import (
    load_notebooks_list_cache,
    save_notebooks_list_cache,
)
from routers import dependencies as deps
from routers.auth import require_module

router = APIRouter()


from routers.notebook_manager_base import (
    NotebookBriefRequest,
    NotebookTopicPayload,
    NotebookExistingPayload,
    NotebookAddSourcePayload,
    NotebookToggleSourcePayload,
    NotebookChatPayload,
    NotebookStudioGeneratePayload,
    NotebookPinChatPayload,
)
from routers.notebook_manager_base import _nm_user, _enqueue_cloud_job

@router.post("/api/notebook-manager/open-existing")
async def api_notebook_manager_open_existing(request: Request, payload: NotebookExistingPayload) -> dict[str, Any]:
    """Otwiera istniejący notatnik z konta Google bez tworzenia nowego."""
    user_id = int(_nm_user(request)["id"])
    if IS_VERCEL:
        return _enqueue_cloud_job("nlm_open", {"notebook_url": payload.notebook_url, "title": payload.title}, user_id=user_id)
    try:
        return await deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").open_existing_notebook(payload.notebook_url, payload.title)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.get("/api/notebook-manager/state")
async def api_notebook_manager_state(request: Request, notebook_url: str) -> dict[str, Any]:
    """Zwraca zapisany stan i cache lokalny wybranego notatnika."""
    user_id = int(_nm_user(request)["id"])
    return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").load_cache(notebook_url, user_id=user_id)

@router.post("/api/notebook-manager/sources/add")
async def api_notebook_manager_add_source(request: Request, payload: NotebookAddSourcePayload) -> dict[str, Any]:
    """Dodaje nowe źródło do aktywnego notatnika."""
    _nm_user(request)
    try:
        return await deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").add_source_to_notebook(
            payload.notebook_url, payload.source_type, payload.value, payload.title
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/notebook-manager/sources/toggle")
async def api_notebook_manager_toggle_source(request: Request, payload: NotebookToggleSourcePayload) -> dict[str, Any]:
    """Przełącza zaznaczenie źródła w panelu Źródła."""
    _nm_user(request)
    return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").toggle_source(payload.notebook_url, payload.source_id, payload.selected)

@router.post("/api/notebook-manager/chat")
async def api_notebook_manager_chat(request: Request, payload: NotebookChatPayload) -> dict[str, Any]:
    """Wysyła prompt przez Playwright do aktywnego czatu NLM i zwraca odpowiedź z cytowaniami."""
    user_id = int(_nm_user(request)["id"])
    if IS_VERCEL:
        return _enqueue_cloud_job("nlm_chat", {"notebook_url": payload.notebook_url, "prompt": payload.prompt, "mode_chip": payload.mode_chip}, user_id=user_id)
    try:
        return await deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").send_chat_message(
            payload.notebook_url, payload.prompt, mode_chip=payload.mode_chip
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/notebook-manager/chat/pin-source")
async def api_notebook_manager_pin_chat_source(request: Request, payload: NotebookPinChatPayload) -> dict[str, Any]:
    """Przypina odpowiedź z czatu jako nową notatkę/źródło w aktywnym notatniku."""
    _nm_user(request)
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").pin_chat_reply_as_source(
            payload.notebook_url, payload.reply_text, payload.title
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/api/notebook-manager/chat/to-mindmap")
async def api_notebook_manager_chat_to_mindmap(request: Request, payload: NotebookPinChatPayload) -> dict[str, Any]:
    """Dodaje odpowiedź z czatu jako nowy kafelek na mapie myśli TapNote."""
    _nm_user(request)
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").add_chat_reply_as_mindmap_node(
            payload.notebook_url, payload.reply_text, payload.title, payload.parent_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/api/notebook-manager/studio/generate")
async def api_notebook_manager_studio_generate(request: Request, payload: NotebookStudioGeneratePayload) -> dict[str, Any]:
    """Zleca generowanie artefaktu Studio w trybie `notebooklm` lub `custom` (Wersja własna)."""
    user_id = int(_nm_user(request)["id"])
    if IS_VERCEL and payload.mode == "notebooklm":
        return _enqueue_cloud_job("nlm_artifact", {"notebook_url": payload.notebook_url, "artifact_type": payload.artifact_type, "mode": payload.mode, "options": payload.options}, user_id=user_id)
    try:
        res = deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").start_studio_generation(
            payload.notebook_url, payload.artifact_type, mode=payload.mode, options=payload.options
        )
        if res.get("mode") == "custom" and payload.artifact_type in ("audio_overview", "video_overview"):
            arts = (res.get("state") or {}).get("artifacts") or []
            if arts and arts[0].get("id"):
                res["state"] = await deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").ensure_nm_playable_media(
                    payload.notebook_url, arts[0]["id"], payload.artifact_type
                )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.get("/api/notebook-manager/media/{filename}")
async def api_notebook_manager_media(request: Request, filename: str) -> FileResponse:
    """Udostępnia lokalnie wygenerowane pliki audio/wideo z Notebook Managera."""
    _nm_user(request)
    safe_name = Path(filename).name
    target = (deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").media_dir / safe_name).resolve()
    if target.parent != deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").media_dir.resolve() or not target.is_file():
        raise HTTPException(status_code=404, detail="Nie znaleziono pliku multimedialnego.")
    return FileResponse(target)

@router.get("/api/notebook-manager/reports/suggested-templates")
async def api_notebook_manager_suggested_report_templates(request: Request, notebook_url: str) -> dict[str, Any]:
    """Zwraca sugerowane szablony raportów dopasowane do aktywnego notatnika."""
    _nm_user(request)
    try:
        return {"templates": deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").get_suggested_report_templates(notebook_url)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.get("/api/notebook-manager/studio/tasks/{task_id}")
async def api_notebook_manager_studio_task(request: Request, task_id: str) -> dict[str, Any]:
    """Zwraca postęp generowania artefaktu Studio."""
    _nm_user(request)
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").get_studio_task(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/notebook-manager/remote-tasks/{job_id}")
async def api_notebook_manager_remote_task(request: Request, job_id: str) -> dict[str, Any]:
    """Zwraca wynik zadania Notebook Managera z kolejki lokalnego workera."""
    user_id = int(_nm_user(request)["id"])
    job = next((item for item in CloudRepository().list_remote_jobs(limit=1000)
                if item.get("id") == job_id and item.get("user_id") == user_id
                and item.get("job_type") in ("nlm_chat", "nlm_artifact")), None)
    if job is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono zadania Notebook Managera.")
    try:
        result = json.loads(job.get("result_json") or "{}")
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=500, detail="Nie można odczytać wyniku zadania.") from exc
    # Pliki workera nie są dostępne przez trasę mediów serwera aplikacji.
    state = (result.get("artifact") or {}).get("state") or {}
    for artifact in state.get("artifacts") or []:
        if str(artifact.get("media_url") or "").startswith("/api/notebook-manager/media/"):
            artifact["media_url"] = None
            artifact["status"] = "Dostępny w NLM"
    return {"status": job["status"], "result": result, "message": job.get("error_text") or ""}

