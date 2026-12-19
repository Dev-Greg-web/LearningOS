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


def _nm_user(request: Request) -> dict[str, Any]:
    """Wymaga sesji i dostępu do modułu Notebook Manager przed każdym endpointem."""
    return require_module(request, "notebook_manager")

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
async def api_list_notebooklm_notebooks(request: Request, force_refresh: bool = False) -> dict[str, Any]:
    """Zwraca listę notatników z trwałego cache `data/notebooks_cache.json` lub z Google (gdy `force_refresh=true`)."""
    _nm_user(request)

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
async def api_extract_notebooklm_brief(request: Request, payload: NotebookBriefRequest) -> dict[str, str]:
    """Otwiera notatnik NotebookLM i wyciąga uporządkowany plan prezentacji (AI Brief)."""
    _nm_user(request)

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

def _enqueue_cloud_job(job_type: str, payload: dict[str, Any], user_id: int) -> dict[str, Any]:
    job = CloudRepository().enqueue_remote_job(job_type, payload, user_id=int(user_id))
    return {"queued": True, "job_id": job["id"], "status": job.get("status", "queued")}


@router.get("/api/notebook-manager/notebooks")
async def api_notebook_manager_list_notebooks(request: Request, force_refresh: bool = False) -> dict[str, Any]:
    """Zwraca listę notatników z trwałego cache `data/notebooks_cache.json` lub z Google (gdy `force_refresh=true`)."""
    user_id = int(_nm_user(request)["id"])
    cache_path = deps.resolve_dep("NOTEBOOKS_CACHE_PATH")
    if IS_VERCEL:
        if force_refresh:
            return _enqueue_cloud_job("nlm_list", {}, user_id=user_id)
        repo = CloudRepository()
        kv = repo.get_kv(f"notebooks_cache_u{user_id}")
        if not (isinstance(kv, dict) and kv.get("notebooks") is not None):
            kv = repo.get_kv("notebooks_cache")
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
async def api_notebook_manager_open_topic(request: Request, payload: NotebookTopicPayload) -> dict[str, Any]:
    """Tworzy nowy notatnik z tematu i uruchamia Fast Research (Discover / Web search)."""
    user_id = int(_nm_user(request)["id"])
    if IS_VERCEL:
        return _enqueue_cloud_job("nlm_create_topic", {"topic": payload.topic}, user_id=user_id)
    try:
        return await deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").create_from_topic(payload.topic)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/notebook-manager/open-sources")
async def api_notebook_manager_open_sources(
    request: Request,
    title: str = Form("Moje źródła — Learning OS"),
    urls_text: str = Form(""),
    folder_path: str = Form(""),
    files: list[UploadFile] = File(default=[]),
) -> Any:
    """Tworzy nowy notatnik z własnych źródeł (folder Brain, wgrane pliki, linki WWW/YouTube)."""
    _nm_user(request)
    if IS_VERCEL:
        return JSONResponse(
            status_code=503,
            content={"detail": "Upload plików i skanowanie folderów są niedostępne w trybie cloud (Vercel). Uruchom tę operację lokalnie."},
        )
    urls = [ln.strip() for ln in urls_text.splitlines() if ln.strip()]
    pasted_texts: list[dict[str, str]] = []
    saved_files: list[str] = []

    if folder_path.strip():
        resolved_folder = Path(folder_path.strip()).resolve()
        project_root = PROJECT_ROOT.resolve()
        if resolved_folder != project_root and project_root not in resolved_folder.parents:
            raise HTTPException(
                status_code=400,
                detail="Nieprawidłowa ścieżka folderu: katalog musi znajdować się wewnątrz projektu.",
            )
        from engines.sources.source_loader import SourceLoader

        try:
            items = SourceLoader.scan_folder(str(resolved_folder))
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

