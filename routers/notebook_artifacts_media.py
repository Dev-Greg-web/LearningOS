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


from routers.notebook_artifacts_base import (
    NotebookNodeAddPayload,
    NotebookNodeUpdatePayload,
    NotebookNodeDeletePayload,
    NotebookArtifactPipelinePayload,
    NotebookFlashcardSelectionPayload,
    NotebookSlideDeckUpdatePayload,
    NotebookInfographicPdfPayload,
    NotebookComicGenerateAudioPayload,
    NotebookMindMapPayload,
    NotebookBranchStudyPayload,
)
from routers.notebook_artifacts_base import _nm_user

@router.post("/api/notebook-manager/artifacts/restore")
async def api_notebook_manager_restore_artifact(request: Request, payload: NotebookArtifactPipelinePayload) -> dict[str, Any]:
    """Przywraca artefakt z kosza na listę aktywnych artefaktów."""
    _nm_user(request)
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").restore_artifact(payload.notebook_url, payload.artifact_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

@router.post("/api/notebook-manager/artifacts/delete-permanent")
async def api_notebook_manager_delete_artifact_perm(request: Request, payload: NotebookArtifactPipelinePayload) -> dict[str, Any]:
    """Usuwa artefakt trwale z kosza."""
    _nm_user(request)
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").delete_artifact_permanently(payload.notebook_url, payload.artifact_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

@router.post("/api/notebook-manager/artifacts/empty-trash")
async def api_notebook_manager_empty_trash(request: Request, payload: NotebookMindMapPayload) -> dict[str, Any]:
    """Opróżnia trwale cały kosz artefaktów."""
    _nm_user(request)
    return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").empty_trash(payload.notebook_url)

@router.post("/api/notebook-manager/flashcards/from-selection")
async def api_notebook_manager_flashcard_from_selection(request: Request, payload: NotebookFlashcardSelectionPayload) -> dict[str, Any]:
    """Raport v2.0: tworzy gotową fiszkę z zaznaczonego fragmentu tekstu i dopisuje ją do talii."""
    _nm_user(request)
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").add_flashcard_from_selection(
            payload.notebook_url, payload.selection_text, payload.front, payload.back
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.post("/api/notebook-manager/artifacts/update-slides")
async def api_notebook_manager_update_slides(request: Request, payload: NotebookSlideDeckUpdatePayload) -> dict[str, Any]:
    """Slide Deck v2.0: zapisuje edytowane slajdy oraz notatki prezentera/lektora."""
    _nm_user(request)
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").update_slide_deck(
            payload.notebook_url, payload.artifact_id, payload.slides, payload.transitions
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

@router.post("/api/notebook-manager/infographic/magic-layers")
async def api_notebook_manager_magic_layers(request: Request, payload: NotebookArtifactPipelinePayload) -> dict[str, Any]:
    """Infographic v2.0 Magic Layers: rozbija infografikę na oczyszczone tło + edytowalne warstwy."""
    _nm_user(request)
    try:
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").extract_infographic_magic_layers(
            payload.notebook_url, payload.artifact_id
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

@router.post("/api/notebook-manager/infographic/export-pdf")
async def api_notebook_manager_export_pdf(request: Request, payload: NotebookInfographicPdfPayload) -> Response:
    """Infographic v2.0: eksportuje aktualną planszę (z warstwami Magic Layers i stylem) jako PDF."""
    _nm_user(request)
    try:
        pdf_bytes = deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").export_png_data_url_to_pdf(payload.png_data_url, title=payload.title)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="infographic.pdf"'},
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Błąd eksportu PDF: {exc}") from exc


@router.post("/api/notebook-manager/comics/import")
async def api_notebook_manager_import_comic(
    request: Request,
    notebook_url: str = Form(...),
    title: str = Form(""),
    files: list[UploadFile] = File(default=[]),
) -> Any:
    """Importuje PDF lub plansze komiksu do Notebook Managera i tnie je na kadry OpenCV."""
    _nm_user(request)
    if IS_VERCEL:
        return JSONResponse(
            status_code=503,
            content={"detail": "Import i przetwarzanie komiksów OpenCV są niedostępne w trybie cloud (Vercel). Uruchom tę operację lokalnie."},
        )
    if not files:
        raise HTTPException(status_code=400, detail="Wgraj plik PDF lub obrazy komiksu.")

    from engines.learning_os.notebook_manager.comic_processor import ComicProcessor

    temp_root = deps.resolve_dep("TEMP_DIR")
    comic_dir = temp_root / "comics" / uuid.uuid4().hex[:10]
    raw_dir = comic_dir / "raw"
    panels_dir = comic_dir / "panels"
    raw_dir.mkdir(parents=True, exist_ok=True)
    panels_dir.mkdir(parents=True, exist_ok=True)

    saved_paths: list[Path] = []
    for idx, up in enumerate(files, start=1):
        fname = Path(up.filename or f"comic_{idx}.png").name
        dest = raw_dir / f"{idx:02d}_{fname}"
        dest.write_bytes(await up.read())
        saved_paths.append(dest)

    try:
        comic_project = await asyncio.to_thread(
            ComicProcessor.process_comic,
            saved_paths,
            panels_dir,
            title,
            temp_root,
        )
        return deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").import_comic_artifact(
            notebook_url, comic_project, title=title
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Błąd importu komiksu: {exc}") from exc


@router.post("/api/notebook-manager/comics/generate-audio")
async def api_notebook_manager_generate_comic_audio(request: Request, payload: NotebookComicGenerateAudioPayload) -> dict[str, Any]:
    """Generuje wielogłosowe audio dla wszystkich kwestii komiksu i zapisuje ścieżki w artefakcie."""
    user_id = int(_nm_user(request)["id"])
    from engines.audio.voicestudio_engine import VoiceStudioAudioEngine
    from engines.learning_os.notebook_manager.comic_processor import (
        DEFAULT_COMIC_CAST,
        normalize_comic_tts_text,
    )

    nm_service = deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE")
    try:
        state = nm_service.load_cache(payload.notebook_url, user_id=user_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    art = next((a for a in state.get("artifacts", []) if a.get("id") == payload.artifact_id), None)
    if not art:
        raise HTTPException(status_code=404, detail=f"Nie znaleziono artefaktu '{payload.artifact_id}'.")

    comic_project = dict(art.get("payload") or {})
    panels = comic_project.get("panels") or []
    if not panels:
        raise HTTPException(status_code=400, detail="Komiks nie zawiera kadrów do syntezy audio.")

    temp_root = deps.resolve_dep("TEMP_DIR")
    comic_id = str(comic_project.get("comic_id") or payload.artifact_id)
    audio_dir = temp_root / "comics" / comic_id / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    cast = {**DEFAULT_COMIC_CAST, **(comic_project.get("voice_cast") or {}), **(payload.voice_cast or {})}
    comic_project["voice_cast"] = cast

    cfg = deps.resolve_dep("CONFIG")
    audio_engine = VoiceStudioAudioEngine(cfg)
    speed = float(cfg.get("audio", {}).get("voicestudio", {}).get("speed", 1.0))

    for panel in panels:
        for d_idx, dlg in enumerate(panel.get("dialogues") or [], start=1):
            role = str(dlg.get("role") or "narrator")
            voice_id = str(dlg.get("voice_override") or cast.get(role) or DEFAULT_COMIC_CAST.get(role) or "pl-PL-MarekNeural")
            tts_txt = normalize_comic_tts_text(str(dlg.get("tts_text") or dlg.get("subtitle_text") or dlg.get("text") or ""))
            dlg_id = str(dlg.get("id") or f"{panel.get('panel_id', 'p')}_dlg_{d_idx:02d}")
            out_wav = audio_dir / f"{dlg_id}.wav"
            asset = await audio_engine.synthesize(
                text=tts_txt,
                output_path=out_wav,
                voice=voice_id,
                speed=speed,
                tts_text=tts_txt,
            )
            chosen = Path(asset.audio_path)
            dlg["audio_path"] = str(chosen.resolve())
            try:
                rel = chosen.resolve().relative_to(temp_root.resolve())
                dlg["audio_url"] = f"/temp/{rel.as_posix()}"
            except Exception:
                dlg["audio_url"] = ""
            dlg["duration_sec"] = round(float(asset.duration_sec), 3)

    return nm_service.update_comic_artifact(payload.notebook_url, payload.artifact_id, comic_project)

