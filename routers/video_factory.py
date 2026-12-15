"""
Cel pliku:
    Router FastAPI modułu AI Video Factory (silniki, zadania `/api/start`, `/api/jobs`, SSE, galeria wideo `/api/videos` oraz lokalne źródła `/api/sources/*`).

Format danych wejściowych:
    Pydantic `StartFactoryRequest`, `ScanFolderRequest`, `ParseLinksRequest` lub `multipart/form-data` na `/api/jobs` i `/api/sources/upload`.

Format danych wyjściowych:
    Stan zadań `JobState` w JSON, strumień SSE (`/api/jobs/{job_id}/events`) oraz listy wideo/źródeł.

Klucze używane z `config.json`:
    `paths.*`, `gemini_web.*`, `audio.voicestudio.*`, `visual.*`, `composer.*`.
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
from engines.sources.source_loader import SourceItem, SourceLoader
from engines.subtitles.ass_generator import SubtitlePresetStore, SubtitleStyleConfig
from engines.subtitles.pro_renderer import ProSubtitleRenderer
from engines.visual.notebooklm_engine import NotebookLMVisualEngine
from routers import dependencies as deps
router = APIRouter()

class StartFactoryRequest(BaseModel):
    """Żądanie automatycznej produkcji wideo na podstawie listy tematów."""

    topics: list[str] = Field(default_factory=list)
    visual_engine: str = "tailwind"
    audio_engine: str = "voicestudio"
    aspect_ratio: str = "16:9"
    burn_subtitles: bool = True
    music_track: str | None = None
    audio_ducking: bool = True
    ducking_level_pct: int = Field(default=20, ge=5, le=60)
    gemini_model: str = "Domyślny"
    notebook_url: str | None = None
    notebook_title: str | None = None
    nlm_style: str = "casino_emerald_gold"
    nlm_brief: str | None = None
    nlm_format: str = "Presenter Slides"
    nlm_length: str = "Default"
    nlm_language: str = "polski"
    source_mode: Literal["auto_research", "local_sources", "comic"] = "auto_research"
    local_source_session_id: str | None = None
    selected_source_ids: list[str] | None = None
    use_user_images_as_slides: bool = False
    use_canva_assets: bool = False
    resume_from_cache: bool = True
    subtitle_style: dict[str, Any] | None = None
    voicestudio: dict[str, Any] | None = None
    slide_transitions: dict[str, Any] | None = None
    slide_deck_slides: list[dict[str, Any]] | None = None
    comic_project: dict[str, Any] | None = None
    comic_voice_cast: dict[str, str] | None = None

@router.post("/api/start")
async def api_start(payload: StartFactoryRequest) -> dict[str, Any]:
    """Główny automatyczny endpoint: przyjmuje listę tematów i wybrany silnik wizualny."""

    deps.update_runtime_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))

    notebook_url = (payload.notebook_url or "").strip() or None
    notebook_title = (payload.notebook_title or "").strip() or None
    clean_topics = [t.strip() for t in payload.topics if t and t.strip()]

    local_context = ""
    user_images: list[str] = []
    spreadsheet_paths: list[str] = []
    if payload.source_mode == "local_sources":
        sid = (payload.local_source_session_id or "").strip()
        raw_items = deps.resolve_dep("LOCAL_SOURCE_SESSIONS").get(sid, [])
        if not raw_items:
            raise HTTPException(
                status_code=400,
                detail="Tryb „Moje źródła” jest aktywny, ale nie wczytano jeszcze żadnych plików, folderu ani linków.",
            )
        local_context = SourceLoader.build_combined_context(raw_items, selected_ids=payload.selected_source_ids)
        user_images = SourceLoader.collect_broll_images(raw_items, selected_ids=payload.selected_source_ids)
        allowed_ids = set(payload.selected_source_ids) if payload.selected_source_ids is not None else None
        for item in raw_items:
            if item.get("status") != "ok" or not item.get("enabled", True):
                continue
            if allowed_ids is not None and item.get("id") not in allowed_ids:
                continue
            fpath = item.get("file_path")
            if fpath and Path(str(fpath)).suffix.lower() in (".csv", ".xlsx"):
                spreadsheet_paths.append(str(fpath))
        if not local_context and not user_images:
            raise HTTPException(
                status_code=400,
                detail="Wybrane źródła nie zawierają przetworzonej treści ani obrazów. Zaznacz co najmniej jedno poprawne źródło.",
            )
        if not clean_topics:
            clean_topics = [notebook_title or "Lokalna Baza Wiedzy"]

    if payload.source_mode == "comic" or payload.comic_project:
        if not payload.comic_project or not payload.comic_project.get("panels"):
            raise HTTPException(
                status_code=400,
                detail="Tryb komiksu jest aktywny, ale nie wczytano jeszcze projektu komiksu z kadrami.",
            )
        if not clean_topics:
            clean_topics = [str(payload.comic_project.get("title") or "Komiks edukacyjny")]

    if payload.visual_engine == "notebooklm" and (notebook_url or notebook_title) and not clean_topics:
        clean_topics = [notebook_title or "Notatnik NotebookLM"]

    if not clean_topics:
        raise HTTPException(status_code=400, detail="Wpisz co najmniej jeden temat filmu.")

    try:
        engine = deps.resolve_dep("REGISTRY").get_visual_engine(payload.visual_engine, deps.resolve_dep("CONFIG"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    engine_id = engine.engine_id
    if (payload.slide_deck_slides or payload.comic_project) and engine_id == "notebooklm":
        engine_id = "tailwind"

    # Walidacja Fail-Fast na 0% przed uruchomieniem NotebookLM, VoiceStudio i FFmpeg
    if payload.aspect_ratio not in ("16:9", "9:16"):
        raise HTTPException(
            status_code=400,
            detail=f"Nieobsługiwany format obrazu '{payload.aspect_ratio}'. Dozwolone: '16:9' lub '9:16'.",
        )
    if payload.voicestudio and payload.voicestudio.get("speed") is not None:
        try:
            spd = float(payload.voicestudio["speed"])
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="Nieprawidłowa wartość prędkości lektora.") from exc
        if not (0.5 <= spd <= 2.0):
            raise HTTPException(status_code=400, detail="Prędkość lektora musi mieścić się w zakresie 0.5 – 2.0.")

    try:
        validated_style = SubtitleStyleConfig(**(payload.subtitle_style or {}))
    except ValidationError as exc:
        err_parts = [f"{'.'.join(str(x) for x in e.get('loc', ()))}: {e.get('msg', '')}" for e in exc.errors()]
        raise HTTPException(
            status_code=400,
            detail="Błąd walidacji stylu napisów: " + "; ".join(err_parts),
        ) from exc

    job_kwargs = dict(
        topics=clean_topics,
        visual_engine_id=engine_id,
        audio_engine_id=payload.audio_engine,
        aspect_ratio=payload.aspect_ratio,
        burn_subtitles=payload.burn_subtitles,
        music_track=payload.music_track,
        audio_ducking=payload.audio_ducking,
        ducking_level_pct=payload.ducking_level_pct,
        voicestudio_override=payload.voicestudio,
        gemini_model=payload.gemini_model,
        notebook_url=notebook_url,
        notebook_title=notebook_title,
        nlm_style=payload.nlm_style,
        nlm_brief=payload.nlm_brief,
        nlm_format=payload.nlm_format,
        nlm_length=payload.nlm_length,
        nlm_language=payload.nlm_language,
        source_mode=payload.source_mode,
        local_context=local_context,
        user_images=user_images,
        use_user_images_as_slides=payload.use_user_images_as_slides,
        use_canva_assets=payload.use_canva_assets,
        spreadsheet_paths=spreadsheet_paths,
        resume_from_cache=payload.resume_from_cache,
        slide_transitions=payload.slide_transitions,
        slide_deck_slides=payload.slide_deck_slides,
        subtitle_style=validated_style.model_dump(),
        comic_project=payload.comic_project,
        comic_voice_cast=payload.comic_voice_cast,
    )
    if IS_VERCEL:
        remote_job = CloudRepository().enqueue_remote_job("video_render", {"job_kwargs": job_kwargs}, user_id=1)
        return {"queued": True, "job_id": remote_job["id"], "status": remote_job.get("status", "queued")}

    job = deps.resolve_dep("PIPELINE").create_auto_job(
        config=deps.resolve_dep("CONFIG"),
        **job_kwargs,
    )
    return {"job_id": job.job_id, "job": job.model_dump()}

@router.get("/api/engines")
async def api_engines() -> dict[str, Any]:
    """Zwraca listę silników wykrytych dynamicznie przez EngineRegistry wraz ze statusem."""

    deps.update_runtime_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))

    visual_items: list[dict[str, Any]] = []
    for meta in deps.resolve_dep("REGISTRY").list_visual_engines():
        engine = deps.resolve_dep("REGISTRY").get_visual_engine(meta["engine_id"], deps.resolve_dep("CONFIG"))
        status_info = await engine.check_status()
        visual_items.append({**meta, "status": status_info})

    audio_items: list[dict[str, Any]] = []
    for meta in deps.resolve_dep("REGISTRY").list_audio_engines():
        engine = deps.resolve_dep("REGISTRY").get_audio_engine(meta["engine_id"], deps.resolve_dep("CONFIG"))
        status_info = await engine.check_status()
        audio_items.append({**meta, "status": status_info})

    return {
        "default_visual": deps.resolve_dep("CONFIG").get("visual", {}).get("default_engine", "tailwind"),
        "default_audio": deps.resolve_dep("CONFIG").get("audio", {}).get("default_engine", "voicestudio"),
        "visual": visual_items,
        "audio": audio_items,
    }

@router.get("/api/engines/{engine_id}/status")
async def api_engine_status(engine_id: str) -> dict[str, Any]:
    """Odświeża status pojedynczego silnika wizualnego lub audio."""

    deps.update_runtime_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))
    try:
        engine = deps.resolve_dep("REGISTRY").get_visual_engine(engine_id, deps.resolve_dep("CONFIG"))
        return await engine.check_status()
    except ValueError:
        try:
            audio_engine = deps.resolve_dep("REGISTRY").get_audio_engine(engine_id, deps.resolve_dep("CONFIG"))
            return await audio_engine.check_status()
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

@router.post("/api/jobs")
async def api_create_job(
    visual_engine: str = Form("tailwind"),
    audio_engine: str = Form("voicestudio"),
    aspect_ratio: str = Form("16:9"),
    burn_subtitles: bool = Form(True),
    music_track: str = Form(""),
    notebook_url: str = Form(""),
    batch_json: str = Form(""),
    batch_file: UploadFile | None = File(None),
    voicestudio_mode: str = Form(""),
    voicestudio_voice: str = Form(""),
    voicestudio_speed: str = Form(""),
    voicestudio_api_url: str = Form(""),
) -> dict[str, Any]:
    """Zaawansowany endpoint bezpośredniego renderowania z pliku batch.json lub URL."""

    deps.update_runtime_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))

    try:
        engine_instance = deps.resolve_dep("REGISTRY").get_visual_engine(visual_engine, deps.resolve_dep("CONFIG"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    source: dict[str, Any] | str
    if engine_instance.input_type == "url":
        if not notebook_url.strip():
            raise HTTPException(status_code=400, detail="Wybrany silnik wymaga podania adresu URL.")
        source = notebook_url.strip()
    else:
        raw_text = ""
        if batch_file is not None and batch_file.filename:
            raw_bytes = await batch_file.read()
            raw_text = raw_bytes.decode("utf-8")
        elif batch_json.strip():
            raw_text = batch_json.strip()
        else:
            raise HTTPException(status_code=400, detail="Wgraj plik batch.json lub podaj treść JSON.")

        try:
            source = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Niepoprawny format JSON: {exc}") from exc

    override: dict[str, Any] = {}
    if voicestudio_mode.strip():
        override["mode"] = voicestudio_mode.strip()
    if voicestudio_voice.strip():
        override["voice"] = voicestudio_voice.strip()
    if voicestudio_speed.strip():
        try:
            override["speed"] = float(voicestudio_speed)
        except ValueError:
            pass
    if voicestudio_api_url.strip():
        override["api_url"] = voicestudio_api_url.strip()

    job = deps.resolve_dep("PIPELINE").create_job(
        config=deps.resolve_dep("CONFIG"),
        visual_engine_id=engine_instance.engine_id,
        audio_engine_id=audio_engine,
        source=source,
        aspect_ratio=aspect_ratio,
        burn_subtitles=burn_subtitles,
        music_track=music_track.strip() or None,
        voicestudio_override=override or None,
    )
    return {"job_id": job.job_id, "job": job.model_dump()}

@router.get("/api/jobs")
async def api_list_jobs() -> dict[str, Any]:
    """Zwraca listę ostatnich zadań renderowania."""
    return {"jobs": [j.model_dump() for j in deps.resolve_dep("PIPELINE").list_jobs()]}

@router.post("/api/jobs/{job_id}/resume")
async def api_resume_job(job_id: str) -> dict[str, Any]:
    """Wznawia przerwane lub nieudane zadanie z zachowaniem cache slajdów, audio i segmentów."""
    try:
        resumed = deps.resolve_dep("PIPELINE").resume_job(job_id)
        return {"job_id": resumed.job_id, "job": resumed.model_dump()}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@router.get("/api/jobs/{job_id}/events")
async def api_job_events(job_id: str) -> StreamingResponse:
    """Strumieniuje postęp zadania i logi w czasie rzeczywistym przez SSE."""
    if not deps.resolve_dep("PIPELINE").get_job(job_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono zadania o podanym ID.")

    async def event_stream():
        async for payload in deps.resolve_dep("PIPELINE").subscribe(job_id):
            yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

@router.get("/api/videos")
async def api_list_videos() -> dict[str, Any]:
    """Zwraca listę gotowych filmów `.mp4` z katalogu `output/` wraz z ewentualną miniaturą Canvy."""
    videos = []
    for path in sorted(deps.resolve_dep("OUTPUT_DIR").glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True):
        stat = path.stat()
        thumb_url = None
        canva_edit_url = None
        sidecar = deps.resolve_dep("OUTPUT_DIR") / f"{path.stem}.canva.json"
        if sidecar.exists():
            try:
                meta = json.loads(sidecar.read_text(encoding="utf-8"))
                thumb_url = meta.get("thumbnail_url")
                canva_edit_url = meta.get("canva_edit_url")
            except Exception:
                pass
        videos.append(
            {
                "filename": path.name,
                "url": f"/output/{path.name}",
                "size_mb": round(stat.st_size / (1024 * 1024), 2),
                "created_at": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
                "thumbnail_url": thumb_url,
                "canva_edit_url": canva_edit_url,
            }
        )
    return {"videos": videos}

@router.delete("/api/videos/{filename}")
async def api_delete_video(filename: str) -> dict[str, Any]:
    """Usuwa wskazany plik `.mp4` z katalogu `output/`."""
    safe_name = Path(filename).name
    target = (deps.resolve_dep("OUTPUT_DIR") / safe_name).resolve()
    if target.parent != deps.resolve_dep("OUTPUT_DIR") or not target.exists() or target.suffix.lower() != ".mp4":
        raise HTTPException(status_code=404, detail="Nie znaleziono pliku wideo.")
    sidecar = deps.resolve_dep("OUTPUT_DIR") / f"{target.stem}.canva.json"
    if sidecar.exists():
        sidecar.unlink()
    target.unlink()
    return {"deleted": safe_name}
