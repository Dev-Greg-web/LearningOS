"""
Cel pliku:
    Router FastAPI modułu Notebook Manager dla Mapy Myśli v2, kosza artefaktów, fiszek z zaznaczenia, slajdów oraz infografiki PDF.

Format danych wejściowych:
    Modele Pydantic operacji na węzłach Mapy Myśli i artefaktach Studio.

Format danych wyjściowych:
    Zaktualizowany stan cache notatnika w JSON oraz eksportowane pliki PDF.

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

from config_loader import IS_VERCEL
from routers import dependencies as deps
from routers.auth import require_module

router = APIRouter()


def _nm_user(request: Request) -> dict[str, Any]:
    """Wymaga sesji i dostępu do modułu Notebook Manager przed każdym endpointem."""
    return require_module(request, "notebook_manager")

class NotebookNodeAddPayload(BaseModel):
    notebook_url: str
    parent_id: str = "root"
    label: str
    icon: str = "💡"
    summary: str = ""
    color: str = "cyan"

class NotebookNodeUpdatePayload(BaseModel):
    notebook_url: str
    node_id: str
    label: str | None = None
    icon: str | None = None
    summary: str | None = None
    status: Literal["new", "mastered", "review", "hard"] | None = None
    color: str | None = None

class NotebookNodeDeletePayload(BaseModel):
    notebook_url: str
    node_id: str

class NotebookArtifactPipelinePayload(BaseModel):
    notebook_url: str
    artifact_id: str
    only_question_ids: list[str] | None = None

class NotebookFlashcardSelectionPayload(BaseModel):
    notebook_url: str
    selection_text: str
    front: str | None = None
    back: str | None = None

class NotebookSlideDeckUpdatePayload(BaseModel):
    notebook_url: str
    artifact_id: str
    slides: list[dict[str, Any]]
    transitions: dict[str, Any] | None = None

class NotebookInfographicPdfPayload(BaseModel):
    png_data_url: str
    title: str = "Infographic"


class NotebookComicGenerateAudioPayload(BaseModel):
    notebook_url: str
    artifact_id: str
    voice_cast: dict[str, str] | None = None

class NotebookMindMapPayload(BaseModel):
    notebook_url: str
    enrich: bool = True

class NotebookBranchStudyPayload(BaseModel):
    notebook_url: str
    node_label: str
    mode: Literal["flashcards", "quiz"] = "flashcards"

@router.post("/api/notebook-manager/mind-map/load")
async def api_notebook_manager_load_mindmap(request: Request, payload: NotebookMindMapPayload) -> dict[str, Any]:
    """Pobiera strukturę mapy myśli i opcjonalnie wzbogaca kafelki w stylu TapNote."""
    _nm_user(request)
    try:
        return await deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").fetch_mind_map_and_enrich(
            payload.notebook_url, force_enrich=payload.enrich
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/notebook-manager/mind-map/enrich")
async def api_notebook_manager_enrich_mindmap(request: Request, payload: NotebookMindMapPayload) -> dict[str, Any]:
    """Wzbogaca wszystkie kafelki mapy myśli zwięzłymi 2-3 zdaniowymi opisami w stylu TapNote."""
    _nm_user(request)
    try:
        return await deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").fetch_mind_map_and_enrich(payload.notebook_url, force_enrich=True)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/notebook-manager/mind-map/branch-study")
async def api_notebook_manager_branch_study(request: Request, payload: NotebookBranchStudyPayload) -> dict[str, Any]:
    """Zamienia wybraną gałąź mapy myśli w fiszki lub quiz na czacie NLM."""
    _nm_user(request)
    try:
        return await deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").branch_to_flashcards_or_quiz(
            payload.notebook_url, payload.node_label, payload.mode
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/notebook-manager/mind-map/nodes/add")
async def api_notebook_manager_add_node(request: Request, payload: NotebookNodeAddPayload) -> dict[str, Any]:
    """Dodaje własny kafelek / gałąź do mapy myśli TapNote."""
    _nm_user(request)
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").add_mind_map_node(
            payload.notebook_url,
            payload.parent_id,
            payload.label,
            payload.icon,
            payload.summary,
            payload.color,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/api/notebook-manager/mind-map/nodes/update")
async def api_notebook_manager_update_node(request: Request, payload: NotebookNodeUpdatePayload) -> dict[str, Any]:
    """Edytuje tytuł, ikonę, opis, kolor lub status nauki wybranego kafelka na mapie myśli."""
    _nm_user(request)
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").update_mind_map_node(
            payload.notebook_url,
            payload.node_id,
            payload.label,
            payload.icon,
            payload.summary,
            payload.status,
            payload.color,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/api/notebook-manager/mind-map/nodes/delete")
async def api_notebook_manager_delete_node(request: Request, payload: NotebookNodeDeletePayload) -> dict[str, Any]:
    """Usuwa własny kafelek z mapy myśli TapNote."""
    _nm_user(request)
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").delete_mind_map_node(payload.notebook_url, payload.node_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/api/notebook-manager/artifacts/send-to-desk-dash")
async def api_notebook_manager_send_to_desk_dash(request: Request, payload: NotebookArtifactPipelinePayload) -> dict[str, Any]:
    """1-Click Pipeline: konwertuje Quiz / Bank Błędów / Flashcards na zestaw JSON w Desk Dash."""
    _nm_user(request)
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").send_artifact_to_desk_dash(
            payload.notebook_url, payload.artifact_id, deps.resolve_dep("DESK_DASH_SERVICE"), only_question_ids=payload.only_question_ids
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

@router.post("/api/notebook-manager/artifacts/prepare-video-factory")
async def api_notebook_manager_prepare_video_factory(request: Request, payload: NotebookArtifactPipelinePayload) -> dict[str, Any]:
    """1-Click Pipeline: przygotowuje wsad ze Slide Deck / Audio Overview dla AI Video Factory."""
    _nm_user(request)
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").prepare_artifact_for_video_factory(
            payload.notebook_url, payload.artifact_id
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/api/notebook-manager/artifacts/trash")
async def api_notebook_manager_trash_artifact(request: Request, payload: NotebookArtifactPipelinePayload) -> dict[str, Any]:
    """Przenosi wybrany artefakt do trwałego kosza w cache notatnika."""
    _nm_user(request)
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").trash_artifact(payload.notebook_url, payload.artifact_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

