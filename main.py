"""
Cel pliku:
    Główny punkt wejścia aplikacji webowej AI Video Factory (FastAPI + Uvicorn).
    Udostępnia w pełni automatyczny endpoint `/api/start` (lista tematów ->
    GeminiWebBot przez Chrome CDP -> silnik wizualny -> VoiceStudio -> FFmpeg),
    strumień SSE, statyczne zasoby i galerię MP4.

Format danych wejściowych:
    - JSON na `/api/start` (`topics: list[str]`, `visual_engine`, ustawienia wideo
      oraz VoiceStudio) lub `multipart/form-data` na `/api/jobs`.

Format danych wyjściowych:
    - Odpowiedzi JSON (`/api/health`, `/api/engines`, `/api/music`, `/api/videos`,
      `/api/start`), strumień `text/event-stream` (SSE),
      podglądy `/temp/` oraz pliki `.mp4` pod `/output/`.

Klucze używane z `config.json`:
    - `server.host`, `server.port`
    - `paths.output_dir`, `paths.temp_dir`, `paths.music_dir`, `paths.sample_data_dir`
    - `gemini_web.*`, `audio.*`, `visual.*`, `composer.*`
"""

from __future__ import annotations

import asyncio
import json
import socket
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlencode
import uuid

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from starlette.background import BackgroundTask
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError

from config_loader import load_config, save_config
from engines.audio.voices_catalog import VoiceCatalogService
from engines.audio.voicestudio_engine import DEFAULT_POLISH_VOICE_ID, VoiceStudioAudioEngine
from engines.canva import CanvaApiError, CanvaAutofillService, CanvaClient, format_canva_error_message
from engines.composer import FFmpegComposer
from engines.engine_registry import EngineRegistry
from engines.gemini_web_bot import GeminiWebBot, open_login_browser_process, reset_bot_state
from engines.learning_os import (
    STUDIO_ARTIFACT_TYPES,
    CanvaBulkService,
    DeskDashService,
    NotebookManagerService,
)
from engines.sources.source_loader import SourceItem, SourceLoader
from engines.subtitles.ass_generator import SubtitlePresetStore, SubtitleStyleConfig
from engines.subtitles.pro_renderer import ProSubtitleRenderer
from engines.visual.notebooklm_engine import NotebookLMVisualEngine
from pipeline import VideoPipelineManager

BASE_DIR = Path(__file__).resolve().parent
CONFIG = load_config(BASE_DIR / "config.json")
REGISTRY = EngineRegistry().discover()
PIPELINE = VideoPipelineManager(BASE_DIR, REGISTRY)
CANVA_CLIENT = CanvaClient(BASE_DIR)
DESK_DASH_SERVICE = DeskDashService(BASE_DIR)

for dir_key, default_name in (
    ("output_dir", "output"),
    ("temp_dir", "temp"),
    ("music_dir", "music"),
    ("sample_data_dir", "sample_data"),
):
    target = Path(CONFIG.get("paths", {}).get(dir_key, default_name))
    if not target.is_absolute():
        target = BASE_DIR / target
    target.mkdir(parents=True, exist_ok=True)

STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
VOICE_PREVIEWS_DIR = STATIC_DIR / "voice_previews"
VOICE_PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR = (BASE_DIR / CONFIG["paths"]["output_dir"]).resolve()
TEMP_DIR = (BASE_DIR / CONFIG["paths"]["temp_dir"]).resolve()
TEMP_ASSETS_DIR = BASE_DIR / "temp_assets"
TEMP_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
MUSIC_DIR = (BASE_DIR / CONFIG["paths"]["music_dir"]).resolve()
SAMPLE_DIR = (BASE_DIR / CONFIG["paths"]["sample_data_dir"]).resolve()
ASSETS_FONTS_DIR = BASE_DIR / "assets" / "fonts"
ASSETS_FONTS_DIR.mkdir(parents=True, exist_ok=True)
CANVA_ASSETS_DIR = OUTPUT_DIR / "canva_assets"
CANVA_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
CANVA_BULK_SERVICE = CanvaBulkService(BASE_DIR, OUTPUT_DIR / "canva_bulk_clips")
NOTEBOOK_MANAGER_SERVICE = NotebookManagerService(BASE_DIR, CONFIG)

app = FastAPI(title="AI Video Factory", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/output", StaticFiles(directory=str(OUTPUT_DIR)), name="output")
app.mount("/temp", StaticFiles(directory=str(TEMP_DIR)), name="temp")
app.mount("/temp_assets", StaticFiles(directory=str(TEMP_ASSETS_DIR)), name="temp_assets")
app.mount("/fonts", StaticFiles(directory=str(ASSETS_FONTS_DIR)), name="fonts")

_desk_dash_dist = Path(r"d:\FullStackRoad\DeskDash\dist")
if _desk_dash_dist.is_dir():
    app.mount("/desk-dash-app", StaticFiles(directory=str(_desk_dash_dist), html=True), name="desk_dash_app")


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
    source_mode: Literal["auto_research", "local_sources"] = "auto_research"
    local_source_session_id: str | None = None
    selected_source_ids: list[str] | None = None
    use_user_images_as_slides: bool = False
    use_canva_assets: bool = False
    resume_from_cache: bool = True
    subtitle_style: dict[str, Any] | None = None
    voicestudio: dict[str, Any] | None = None
    slide_transitions: dict[str, Any] | None = None
    slide_deck_slides: list[dict[str, Any]] | None = None


class VoiceExportRequest(BaseModel):
    text: str = Field(min_length=1, max_length=12000)
    voice: str | None = None
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    format: Literal["wav", "mp3"] = "wav"


class CanvaConfigUpdateRequest(BaseModel):
    """Żądanie zapisu poświadczeń Canva OAuth (`.env`) oraz ID szablonów w `config.json`."""

    client_id: str | None = None
    client_secret: str | None = None
    redirect_uri: str | None = None
    chart_template_id: str = ""
    table_template_id: str = ""
    thumbnail_template_id: str = ""
    is_brand_template: bool = False


class SubtitlePresetSaveRequest(BaseModel):
    """Żądanie zapisu własnego presetu napisów do `config/subtitle_presets.json`."""

    name: str
    config: SubtitleStyleConfig


class NotebookBriefRequest(BaseModel):
    """Żądanie wyciągnięcia esencji (planu prezentacji) z notatnika NotebookLM."""

    notebook_url: str | None = None
    notebook_title: str | None = None
    topic: str | None = None


class ScanFolderRequest(BaseModel):
    """Żądanie rekurencyjnego przeskanowania lokalnego folderu ze źródłami (`Brain`)."""

    folder_path: str
    links: str = ""
    session_id: str | None = None


class ParseLinksRequest(BaseModel):
    """Żądanie pobrania treści lub transkrypcji z listy wklejonych linków YouTube/WWW."""

    links: str
    session_id: str | None = None


LOCAL_SOURCE_SESSIONS: dict[str, list[dict[str, Any]]] = {}


def detect_lan_ip() -> str:
    """Wykrywa lokalny adres IP w sieci Wi-Fi/LAN do otwarcia na telefonie."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            ip = sock.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except Exception:
        pass
    try:
        hostname_ip = socket.gethostbyname(socket.gethostname())
        if hostname_ip:
            return hostname_ip
    except Exception:
        pass
    return "127.0.0.1"


@app.get("/", include_in_schema=False)
async def serve_index() -> FileResponse:
    """Serwuje główny pełnoekranowy interfejs dashboardu."""
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Brak pliku static/index.html")
    return FileResponse(str(index_path))


@app.get("/api/health")
async def api_health() -> dict[str, Any]:
    """Zwraca kompletny stan środowiska dla panelu bocznego (Sesja Google, NVENC, VoiceStudio, ComfyUI, LAN)."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")
    composer = FFmpegComposer(CONFIG)
    try:
        ffmpeg_path = composer.find_ffmpeg()
        nvenc_available = composer.detect_nvenc()
        active_codec = composer.active_video_codec()
    except Exception as exc:
        ffmpeg_path = f"Brak ({exc})"
        nvenc_available = False
        active_codec = "unavailable"

    bot = GeminiWebBot(CONFIG)
    google_session = bot.check_session_status()

    try:
        vs_status = await REGISTRY.get_audio_engine("voicestudio", CONFIG).check_status()
    except Exception as exc:
        vs_status = {"online": False, "label": str(exc)}

    try:
        comfy_status = await REGISTRY.get_visual_engine("comfyui_flux", CONFIG).check_status()
    except Exception as exc:
        comfy_status = {"online": False, "label": str(exc)}

    port = int(CONFIG.get("server", {}).get("port", 8000))
    lan_ip = detect_lan_ip()
    return {
        "status": "ok",
        "python_version": sys.version.split()[0],
        "ffmpeg_path": ffmpeg_path,
        "nvenc_available": nvenc_available,
        "active_codec": active_codec,
        "google_session": google_session,
        "voicestudio_status": vs_status,
        "comfyui_status": comfy_status,
        "canva_status": CANVA_CLIENT.get_local_status(),
        "lan_url": f"http://{lan_ip}:{port}",
        "local_url": f"http://127.0.0.1:{port}",
    }


@app.post("/api/open-google-login")
@app.post("/api/open-chrome-profile")
async def api_open_google_login() -> dict[str, Any]:
    """Otwiera widoczne okno Edge/Chrome na profilu bota przez `subprocess.Popen`."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")
    bot = GeminiWebBot(CONFIG)
    app_url = str(CONFIG.get("gemini_web", {}).get("app_url", "https://gemini.google.com/app"))
    try:
        return open_login_browser_process(bot._profile_dir(), app_url=app_url)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/reset-bot")
async def api_reset_bot() -> dict[str, Any]:
    """Awaryjnie zamyka wiszące procesy bota i zwalnia blokadę kolejki."""
    cancelled = PIPELINE.cancel_all_running_jobs()
    result = await reset_bot_state()
    result["cancelled_jobs"] = cancelled
    return result


@app.get("/api/notebooklm/notebooks")
async def api_list_notebooklm_notebooks() -> dict[str, Any]:
    """Pobiera listę istniejących notatników użytkownika z NotebookLM."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")
    try:
        engine = REGISTRY.get_visual_engine("notebooklm", CONFIG)
        notebooks = await engine.list_user_notebooks()
        return {"notebooks": notebooks}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/notebooklm/extract-brief")
async def api_extract_notebooklm_brief(payload: NotebookBriefRequest) -> dict[str, str]:
    """Otwiera notatnik NotebookLM i wyciąga uporządkowany plan prezentacji (AI Brief)."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")
    try:
        engine = REGISTRY.get_visual_engine("notebooklm", CONFIG)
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


@app.post("/api/start")
async def api_start(payload: StartFactoryRequest) -> dict[str, Any]:
    """Główny automatyczny endpoint: przyjmuje listę tematów i wybrany silnik wizualny."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")

    notebook_url = (payload.notebook_url or "").strip() or None
    notebook_title = (payload.notebook_title or "").strip() or None
    clean_topics = [t.strip() for t in payload.topics if t and t.strip()]

    local_context = ""
    user_images: list[str] = []
    spreadsheet_paths: list[str] = []
    if payload.source_mode == "local_sources":
        sid = (payload.local_source_session_id or "").strip()
        raw_items = LOCAL_SOURCE_SESSIONS.get(sid, [])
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

    if payload.visual_engine == "notebooklm" and (notebook_url or notebook_title) and not clean_topics:
        clean_topics = [notebook_title or "Notatnik NotebookLM"]

    if not clean_topics:
        raise HTTPException(status_code=400, detail="Wpisz co najmniej jeden temat filmu.")

    try:
        engine = REGISTRY.get_visual_engine(payload.visual_engine, CONFIG)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    engine_id = engine.engine_id
    if payload.slide_deck_slides and engine_id == "notebooklm":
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

    job = PIPELINE.create_auto_job(
        config=CONFIG,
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
    )
    return {"job_id": job.job_id, "job": job.model_dump()}


SUBTITLE_PRESETS_PATH = BASE_DIR / "config" / "subtitle_presets.json"


@app.get("/api/subtitle-presets")
async def api_list_subtitle_presets() -> dict[str, Any]:
    """Zwraca 5 wbudowanych oraz zapisane własne presety stylów napisów."""
    return {"presets": SubtitlePresetStore.list_presets(SUBTITLE_PRESETS_PATH)}


@app.post("/api/subtitle-presets")
async def api_save_subtitle_preset(payload: SubtitlePresetSaveRequest) -> dict[str, Any]:
    """Zapisuje aktualną konfigurację napisów jako własny preset w `config/subtitle_presets.json`."""
    try:
        preset = SubtitlePresetStore.save_preset(SUBTITLE_PRESETS_PATH, payload.name, payload.config)
        return {"preset": preset, "presets": SubtitlePresetStore.list_presets(SUBTITLE_PRESETS_PATH)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/subtitle-presets/{preset_id}")
async def api_delete_subtitle_preset(preset_id: str) -> dict[str, Any]:
    """Usuwa własny preset napisów po ID z `config/subtitle_presets.json`."""
    try:
        deleted = SubtitlePresetStore.delete_preset(SUBTITLE_PRESETS_PATH, preset_id)
        if not deleted:
            raise HTTPException(status_code=404, detail=f"Nie znaleziono presetu '{preset_id}'.")
        return {"ok": True, "presets": SubtitlePresetStore.list_presets(SUBTITLE_PRESETS_PATH)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/canva/auth")
async def api_canva_auth() -> RedirectResponse:
    """Rozpoczyna przepływ OAuth 2.0 PKCE i przekierowuje użytkownika do ekranu zgody Canvy."""
    try:
        auth_url, _, _ = CANVA_CLIENT.build_authorization_url()
        return RedirectResponse(url=auth_url, status_code=302)
    except CanvaApiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.get("/api/canva/callback")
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
        await CANVA_CLIENT.exchange_code(code=code, state=state)
        return RedirectResponse(url="/?canva=connected", status_code=302)
    except CanvaApiError as exc:
        return RedirectResponse(url=f"/?{urlencode({'canva_error': str(exc)})}", status_code=302)
    except Exception as exc:
        return RedirectResponse(url=f"/?{urlencode({'canva_error': str(exc)})}", status_code=302)


@app.get("/api/canva/status")
async def api_canva_status() -> dict[str, Any]:
    """Zwraca stan połączenia OAuth Canvy, nazwę profilu (`/v1/users/me`) i zapisane szablony."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")
    status = await CANVA_CLIENT.get_status(verify_remote=True)
    return {
        **status,
        "credentials": CANVA_CLIENT.get_public_credentials(),
        "templates": CONFIG.get("canva", {}),
    }


@app.post("/api/canva/config")
async def api_canva_save_config(payload: CanvaConfigUpdateRequest) -> dict[str, Any]:
    """Zapisuje klucze aplikacji Canva do `.env` oraz ID szablonów do `config.json`."""
    global CONFIG
    creds = CANVA_CLIENT.save_credentials(
        client_id=payload.client_id,
        client_secret=payload.client_secret,
        redirect_uri=payload.redirect_uri,
    )
    CONFIG = save_config(
        {
            "canva": {
                "chart_template_id": payload.chart_template_id.strip(),
                "table_template_id": payload.table_template_id.strip(),
                "thumbnail_template_id": payload.thumbnail_template_id.strip(),
                "is_brand_template": bool(payload.is_brand_template),
            }
        },
        BASE_DIR / "config.json",
    )
    return {"saved": True, "credentials": creds, "templates": CONFIG.get("canva", {})}


@app.post("/api/canva/disconnect")
async def api_canva_disconnect() -> dict[str, Any]:
    """Usuwa lokalne tokeny Canva z `config/canva_tokens.json`."""
    CANVA_CLIENT.disconnect()
    return {"disconnected": True}


@app.get("/api/canva/templates")
async def api_canva_list_templates(query: str = "") -> dict[str, Any]:
    """Pobiera listę projektów (`GET /v1/designs`) oraz szablonów marki (`GET /v1/brand-templates`)."""
    service = CanvaAutofillService(CANVA_CLIENT, CANVA_ASSETS_DIR)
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


@app.get("/api/canva/templates/{template_id}/dataset")
async def api_canva_template_dataset(template_id: str) -> dict[str, Any]:
    """Odczytuje pola danych szablonu marki (`GET /v1/brand-templates/{id}/dataset`)."""
    service = CanvaAutofillService(CANVA_CLIENT, CANVA_ASSETS_DIR)
    try:
        return await service.get_brand_template_dataset(template_id)
    except CanvaApiError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.get("/api/styles")
async def api_styles() -> dict[str, Any]:
    """Zwraca pełny katalog stylów wizualnych dostępnych w aplikacji."""
    return {"styles": NotebookLMVisualEngine.NLM_SLIDE_STYLES}


@app.get("/api/fonts")
async def api_fonts() -> dict[str, Any]:
    """Zwraca wbudowane czcionki oraz własne pliki `.ttf`/`.otf`/`.woff2` z `assets/fonts/`."""
    builtin = ["Montserrat", "Poppins", "Inter", "Anton", "Bebas Neue", "Arial"]
    custom = ProSubtitleRenderer.discover_custom_fonts(ASSETS_FONTS_DIR)
    return {"builtin": builtin, "custom": custom}


@app.post("/api/sources/upload")
async def api_sources_upload(
    files: list[UploadFile] = File(default=[]),
    links: str = Form(""),
    session_id: str = Form(""),
) -> dict[str, Any]:
    """Wgrywa pliki lub zawartość folderu (`webkitdirectory`) i ekstrahuje treść przez `SourceLoader`."""
    sid = session_id.strip() or uuid.uuid4().hex[:12]
    upload_dir = TEMP_DIR / "local_sources" / sid
    upload_dir.mkdir(parents=True, exist_ok=True)

    saved_paths: list[Path] = []
    for up in files:
        rel_name = Path(up.filename or f"file_{len(saved_paths)}").name
        dest = upload_dir / rel_name
        # Unikaj nadpisania plików o tej samej nazwie z różnych podfolderów
        if dest.exists():
            dest = upload_dir / f"{uuid.uuid4().hex[:6]}_{rel_name}"
        dest.write_bytes(await up.read())
        saved_paths.append(dest)

    extra_links = SourceLoader.extract_links_from_text(links)
    new_items = await asyncio.to_thread(SourceLoader.load_files, saved_paths, extra_links)
    existing = LOCAL_SOURCE_SESSIONS.get(sid, [])
    merged = existing + [item.model_dump() for item in new_items]
    LOCAL_SOURCE_SESSIONS[sid] = merged
    return {"session_id": sid, "items": merged}


@app.post("/api/sources/scan-folder")
async def api_sources_scan_folder(payload: ScanFolderRequest) -> dict[str, Any]:
    """Rekurencyjnie skanuje lokalny folder na dysku (`Brain`) i ekstrahuje obsługiwane źródła."""
    folder = Path(payload.folder_path.strip()).expanduser()
    if not folder.exists() or not folder.is_dir():
        raise HTTPException(status_code=400, detail=f"Folder nie istnieje: {payload.folder_path}")

    sid = (payload.session_id or "").strip() or uuid.uuid4().hex[:12]
    extra_links = SourceLoader.extract_links_from_text(payload.links)
    new_items = await asyncio.to_thread(SourceLoader.load_folder, folder, extra_links)
    existing = LOCAL_SOURCE_SESSIONS.get(sid, [])
    merged = existing + [item.model_dump() for item in new_items]
    LOCAL_SOURCE_SESSIONS[sid] = merged
    return {"session_id": sid, "items": merged}


@app.post("/api/sources/parse-links")
async def api_sources_parse_links(payload: ParseLinksRequest) -> dict[str, Any]:
    """Pobiera napisy YouTube lub oczyszczone artykuły WWW dla wklejonych adresów URL."""
    sid = (payload.session_id or "").strip() or uuid.uuid4().hex[:12]
    urls = SourceLoader.extract_links_from_text(payload.links)
    if not urls:
        raise HTTPException(status_code=400, detail="Nie wykryto żadnych poprawnych adresów http(s):// w tekście.")
    new_items = await asyncio.to_thread(SourceLoader.load_urls, urls)
    existing = LOCAL_SOURCE_SESSIONS.get(sid, [])
    merged = existing + [item.model_dump() for item in new_items]
    LOCAL_SOURCE_SESSIONS[sid] = merged
    return {"session_id": sid, "items": merged}


@app.get("/api/engines")
async def api_engines() -> dict[str, Any]:
    """Zwraca listę silników wykrytych dynamicznie przez EngineRegistry wraz ze statusem."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")

    visual_items: list[dict[str, Any]] = []
    for meta in REGISTRY.list_visual_engines():
        engine = REGISTRY.get_visual_engine(meta["engine_id"], CONFIG)
        status_info = await engine.check_status()
        visual_items.append({**meta, "status": status_info})

    audio_items: list[dict[str, Any]] = []
    for meta in REGISTRY.list_audio_engines():
        engine = REGISTRY.get_audio_engine(meta["engine_id"], CONFIG)
        status_info = await engine.check_status()
        audio_items.append({**meta, "status": status_info})

    return {
        "default_visual": CONFIG.get("visual", {}).get("default_engine", "tailwind"),
        "default_audio": CONFIG.get("audio", {}).get("default_engine", "voicestudio"),
        "visual": visual_items,
        "audio": audio_items,
    }


@app.get("/api/engines/{engine_id}/status")
async def api_engine_status(engine_id: str) -> dict[str, Any]:
    """Odświeża status pojedynczego silnika wizualnego lub audio."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")
    try:
        engine = REGISTRY.get_visual_engine(engine_id, CONFIG)
        return await engine.check_status()
    except ValueError:
        try:
            audio_engine = REGISTRY.get_audio_engine(engine_id, CONFIG)
            return await audio_engine.check_status()
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc


class VoiceDesignRequest(BaseModel):
    """Żądanie utworzenia nowego głosu w VoiceStudio na podstawie opisu tekstowego."""

    name: str
    description: str
    language: str = "pl"


@app.get("/api/voices")
async def api_list_voices() -> dict[str, Any]:
    """Zwraca katalog polskich profili głosowych połączony z `voicestudio --json voices list`."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")
    cli_cmd = str(CONFIG.get("audio", {}).get("voicestudio", {}).get("cli_command", "voicestudio"))
    return await VoiceCatalogService.get_merged_voices(VOICE_PREVIEWS_DIR, cli_cmd=cli_cmd)


@app.get("/api/voicestudio/voices")
async def api_list_voicestudio_voices() -> dict[str, Any]:
    """Parsuje `voicestudio voices list` (z bezpiecznym fallbackiem ID) dla selektora w zakładce 2. Lektor."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")
    cli_cmd = str(CONFIG.get("audio", {}).get("voicestudio", {}).get("cli_command", "voicestudio"))
    voices, source, cli_error = await VoiceStudioAudioEngine.fetch_voicestudio_voices(cli_cmd=cli_cmd)
    enriched = [
        {
            **v,
            "label": f"{v['name']} — {v['language']} ({v['kind']})",
        }
        for v in voices
    ]
    return {
        "voices": enriched,
        "default_voice_id": DEFAULT_POLISH_VOICE_ID,
        "source": source,
        "cli_error": cli_error,
    }


@app.get("/api/voices/preview/{voice_id}")
async def api_voice_preview(voice_id: str) -> FileResponse:
    """Zwraca próbkę audio z cache `static/voice_previews/` lub generuje ją przez VoiceStudio CLI."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")
    cli_cmd = str(CONFIG.get("audio", {}).get("voicestudio", {}).get("cli_command", "voicestudio"))
    try:
        audio_path = await VoiceCatalogService.get_or_generate_preview(
            voice_id=voice_id,
            previews_dir=VOICE_PREVIEWS_DIR,
            cli_cmd=cli_cmd,
        )
        media_type = "audio/mpeg" if audio_path.suffix.lower() == ".mp3" else "audio/wav"
        return FileResponse(str(audio_path), media_type=media_type, filename=audio_path.name)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/voices/export")
async def api_voice_export(payload: VoiceExportRequest) -> FileResponse:
    """Generuje i pobiera czystą ścieżkę VoiceStudio jako WAV PCM lub MP3."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")
    stem = f"voicestudio_export_{uuid.uuid4().hex}"
    source = TEMP_ASSETS_DIR / f"{stem}.wav"
    target = TEMP_ASSETS_DIR / f"{stem}.{payload.format}"
    generated: Path | None = None
    try:
        engine = VoiceStudioAudioEngine(CONFIG)
        asset = await engine.synthesize(payload.text, source, voice=payload.voice, speed=payload.speed)
        generated = Path(asset.audio_path)
        ffmpeg = FFmpegComposer.find_ffmpeg()
        args = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", asset.audio_path,
                "-vn", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "2"]
        if payload.format == "wav":
            args.extend(["-c:a", "pcm_s16le"])
            media_type = "audio/wav"
        else:
            args.extend(["-c:a", "libmp3lame", "-b:a", "192k"])
            media_type = "audio/mpeg"
        args.append(str(target))
        await asyncio.to_thread(subprocess.run, args, check=True, capture_output=True)
        return FileResponse(str(target), media_type=media_type, filename=target.name,
                            background=BackgroundTask(lambda: target.unlink(missing_ok=True)))
    except Exception as exc:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Nie udało się wyeksportować audio: {exc}") from exc
    finally:
        source.unlink(missing_ok=True)
        if generated and generated != source:
            generated.unlink(missing_ok=True)


@app.post("/api/voices/design")
async def api_voice_design(payload: VoiceDesignRequest) -> dict[str, Any]:
    """Tworzy nowy głos w VoiceStudio na podstawie opisu (`voicestudio voices design`)."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")
    cli_cmd = str(CONFIG.get("audio", {}).get("voicestudio", {}).get("cli_command", "voicestudio"))
    try:
        return await VoiceCatalogService.create_voice_from_description(
            name=payload.name,
            description=payload.description,
            language=payload.language,
            cli_cmd=cli_cmd,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/voices/clone")
async def api_voice_clone(
    name: str = Form(...),
    language: str = Form("pl"),
    ref_text: str = Form(""),
    audio_file: UploadFile = File(...),
) -> dict[str, Any]:
    """Tworzy (klonuje) nowy głos w VoiceStudio z wgranego pliku audio (`voicestudio voices clone`)."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")
    cli_cmd = str(CONFIG.get("audio", {}).get("voicestudio", {}).get("cli_command", "voicestudio"))

    uploads_dir = TEMP_DIR / "voice_uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    safe_filename = Path(audio_file.filename or "sample.wav").name
    dest_path = uploads_dir / safe_filename
    dest_path.write_bytes(await audio_file.read())

    try:
        return await VoiceCatalogService.create_voice_from_audio(
            name=name,
            audio_path=dest_path,
            ref_text=ref_text,
            language=language,
            cli_cmd=cli_cmd,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.delete("/api/voices/{voice_id}")
async def api_voice_delete(voice_id: str) -> dict[str, Any]:
    """Usuwa wskazany profil głosu z VoiceStudio (`voicestudio voices delete <id> --yes`)."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")
    cli_cmd = str(CONFIG.get("audio", {}).get("voicestudio", {}).get("cli_command", "voicestudio"))
    try:
        return await VoiceCatalogService.delete_voice(
            voice_id=voice_id,
            previews_dir=VOICE_PREVIEWS_DIR,
            cli_cmd=cli_cmd,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/music")
async def api_music() -> dict[str, Any]:
    """Zwraca listę dostępnych podkładów muzycznych z katalogu `music/`."""
    allowed_ext = {".wav", ".mp3", ".ogg", ".m4a", ".flac"}
    tracks = [
        {"filename": p.name, "size_kb": round(p.stat().st_size / 1024, 1)}
        for p in sorted(MUSIC_DIR.iterdir())
        if p.is_file() and p.suffix.lower() in allowed_ext
    ]
    return {"tracks": tracks}


@app.get("/api/sample-batch")
async def api_sample_batch() -> JSONResponse:
    """Zwraca zawartość `sample_data/sample_batch.json`."""
    sample_file = SAMPLE_DIR / "sample_batch.json"
    if not sample_file.exists():
        raise HTTPException(status_code=404, detail="Brak pliku sample_data/sample_batch.json")
    data = json.loads(sample_file.read_text(encoding="utf-8"))
    return JSONResponse(content=data)


@app.get("/api/config")
async def api_get_config() -> dict[str, Any]:
    """Zwraca aktualną konfigurację `config.json`."""
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")
    return CONFIG


@app.post("/api/config")
async def api_update_config(payload: dict[str, Any]) -> dict[str, Any]:
    """Aktualizuje i zapisuje `config.json`."""
    global CONFIG
    CONFIG = save_config(payload, BASE_DIR / "config.json")
    return {"saved": True, "config": CONFIG}


@app.post("/api/jobs")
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
    global CONFIG
    CONFIG = load_config(BASE_DIR / "config.json")

    try:
        engine_instance = REGISTRY.get_visual_engine(visual_engine, CONFIG)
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

    job = PIPELINE.create_job(
        config=CONFIG,
        visual_engine_id=engine_instance.engine_id,
        audio_engine_id=audio_engine,
        source=source,
        aspect_ratio=aspect_ratio,
        burn_subtitles=burn_subtitles,
        music_track=music_track.strip() or None,
        voicestudio_override=override or None,
    )
    return {"job_id": job.job_id, "job": job.model_dump()}


@app.get("/api/jobs")
async def api_list_jobs() -> dict[str, Any]:
    """Zwraca listę ostatnich zadań renderowania."""
    return {"jobs": [j.model_dump() for j in PIPELINE.list_jobs()]}


@app.post("/api/jobs/{job_id}/resume")
async def api_resume_job(job_id: str) -> dict[str, Any]:
    """Wznawia przerwane lub nieudane zadanie z zachowaniem cache slajdów, audio i segmentów."""
    try:
        resumed = PIPELINE.resume_job(job_id)
        return {"job_id": resumed.job_id, "job": resumed.model_dump()}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/jobs/{job_id}/events")
async def api_job_events(job_id: str) -> StreamingResponse:
    """Strumieniuje postęp zadania i logi w czasie rzeczywistym przez SSE."""
    if not PIPELINE.get_job(job_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono zadania o podanym ID.")

    async def event_stream():
        async for payload in PIPELINE.subscribe(job_id):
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


@app.get("/api/videos")
async def api_list_videos() -> dict[str, Any]:
    """Zwraca listę gotowych filmów `.mp4` z katalogu `output/` wraz z ewentualną miniaturą Canvy."""
    videos = []
    for path in sorted(OUTPUT_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True):
        stat = path.stat()
        thumb_url = None
        canva_edit_url = None
        sidecar = OUTPUT_DIR / f"{path.stem}.canva.json"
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


@app.delete("/api/videos/{filename}")
async def api_delete_video(filename: str) -> dict[str, Any]:
    """Usuwa wskazany plik `.mp4` z katalogu `output/`."""
    safe_name = Path(filename).name
    target = (OUTPUT_DIR / safe_name).resolve()
    if target.parent != OUTPUT_DIR or not target.exists() or target.suffix.lower() != ".mp4":
        raise HTTPException(status_code=404, detail="Nie znaleziono pliku wideo.")
    sidecar = OUTPUT_DIR / f"{target.stem}.canva.json"
    if sidecar.exists():
        sidecar.unlink()
    target.unlink()
    return {"deleted": safe_name}


# ---------------------------------------------------------------------------
# Learning OS — Moduł Desk Dash
# ---------------------------------------------------------------------------


class DeskDashConfigPayload(BaseModel):
    app_url: str = ""
    local_dir: str | None = None


class DeskDashDeckPayload(BaseModel):
    raw_json: str | dict[str, Any]


@app.get("/api/desk-dash/config")
async def api_desk_dash_get_config() -> dict[str, Any]:
    """Zwraca konfigurację integracji z aplikacją Desk Dash."""
    return DESK_DASH_SERVICE.get_config(load_config(BASE_DIR / "config.json"))


@app.post("/api/desk-dash/config")
async def api_desk_dash_save_config(payload: DeskDashConfigPayload) -> dict[str, Any]:
    """Zapisuje adres URL i ścieżkę aplikacji Desk Dash."""
    return DESK_DASH_SERVICE.update_config(payload.app_url, payload.local_dir)


@app.get("/api/desk-dash/decks")
async def api_desk_dash_list_decks() -> dict[str, Any]:
    """Zwraca wszystkie zestawy JSON dla Desk Dash."""
    return {"decks": DESK_DASH_SERVICE.list_decks()}


@app.post("/api/desk-dash/decks/validate")
async def api_desk_dash_validate_deck(payload: DeskDashDeckPayload) -> dict[str, Any]:
    """Waliduje strukturę zestawu JSON dla Desk Dash."""
    return DESK_DASH_SERVICE.validate_deck_json(payload.raw_json)


@app.post("/api/desk-dash/decks")
async def api_desk_dash_save_deck(payload: DeskDashDeckPayload) -> dict[str, Any]:
    """Zapisuje zwalidowany zestaw JSON w magazynie Desk Dash."""
    try:
        return DESK_DASH_SERVICE.save_deck(payload.raw_json)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/desk-dash/decks/{deck_id}")
async def api_desk_dash_delete_deck(deck_id: str) -> dict[str, Any]:
    """Usuwa zestaw Desk Dash po identyfikatorze."""
    try:
        decks = DESK_DASH_SERVICE.delete_deck(deck_id)
        return {"decks": decks}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class DeskDashGhostPayload(BaseModel):
    deck_id: str
    score: int
    elapsed_sec: float = 0.0
    best_run_timeline: list[dict[str, Any]] = Field(default_factory=list)


class DeskDashWeakPointsPayload(BaseModel):
    deck_id: str
    notebook_url: str | None = None
    mistakes: list[dict[str, Any]] = Field(default_factory=list)


@app.get("/api/desk-dash/ghost/{deck_id}")
async def api_desk_dash_get_ghost(deck_id: str) -> dict[str, Any]:
    """Zwraca najlepszy zapisany przejazd (Ghost Run) dla zestawu pytań."""
    return {"best_run": DESK_DASH_SERVICE.get_ghost_run(deck_id)}


@app.post("/api/desk-dash/ghost")
async def api_desk_dash_save_ghost(payload: DeskDashGhostPayload) -> dict[str, Any]:
    """Zapisuje najlepszy przejazd użytkownika (`best_run_timeline`) w trybie Ghost Run."""
    return DESK_DASH_SERVICE.save_ghost_run(
        payload.deck_id,
        payload.score,
        payload.elapsed_sec,
        payload.best_run_timeline,
    )


@app.post("/api/desk-dash/sync-weak-points")
async def api_desk_dash_sync_weak_points(payload: DeskDashWeakPointsPayload) -> dict[str, Any]:
    """Auto-Sync błędów z Desk Dash do węzłów Mapy Myśli v2 powiązanego notatnika."""
    counts = DESK_DASH_SERVICE.record_mistakes(payload.deck_id, payload.mistakes)
    nb_url = (payload.notebook_url or "").strip() or None
    if not nb_url:
        deck_match = next(
            (d for d in DESK_DASH_SERVICE.list_decks() if str(d.get("id")) == str(payload.deck_id)),
            None,
        )
        if deck_match:
            nb_url = str(deck_match.get("notebook_url") or deck_match.get("notebook_id") or "").strip() or None
    if not nb_url:
        return {"synced_count": 0, "updated_nodes": [], "message": ""}
    try:
        return NOTEBOOK_MANAGER_SERVICE.sync_weak_points_to_mind_map(nb_url, payload.mistakes, counts)
    except ValueError:
        return {"synced_count": 0, "updated_nodes": [], "message": ""}


# ---------------------------------------------------------------------------
# Learning OS — Moduł Canva Bulk Create (Auto-Unzip + Zgoda + Planowanie 18:00)
# ---------------------------------------------------------------------------


class CanvaBulkFoldersPayload(BaseModel):
    downloads_dir: str
    target_video_dir: str
    auto_watch: bool | None = None


@app.get("/api/canva-bulk/state")
async def api_canva_bulk_state() -> dict[str, Any]:
    """Zwraca pełny stan modułu Canva Bulk Create (ścieżki, oczekujące pliki, kolejka 18:00)."""
    return CANVA_BULK_SERVICE.get_state()


@app.post("/api/canva-bulk/folders")
async def api_canva_bulk_save_folders(payload: CanvaBulkFoldersPayload) -> dict[str, Any]:
    """Zapisuje trwale folder pobierania (.zip) oraz docelowy folder klipów wideo."""
    return CANVA_BULK_SERVICE.save_folder_config(
        payload.downloads_dir,
        payload.target_video_dir,
        payload.auto_watch,
    )


@app.post("/api/canva-bulk/scan-zips")
async def api_canva_bulk_scan_zips() -> dict[str, Any]:
    """Skanuje folder pobierania, automatycznie rozpakowuje nowe paczki `.zip` i czeka na zgodę przeniesienia."""
    try:
        return await asyncio.to_thread(CANVA_BULK_SERVICE.scan_and_auto_unzip)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/canva-bulk/move/approve")
async def api_canva_bulk_approve_move() -> dict[str, Any]:
    """Po wyraźnej zgodzie użytkownika przenosi klipy do folderu wideo i planuje publikację na 18:00."""
    try:
        return await asyncio.to_thread(CANVA_BULK_SERVICE.approve_pending_move)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/canva-bulk/move/cancel")
async def api_canva_bulk_cancel_move() -> dict[str, Any]:
    """Anuluje przeniesienie rozpakowanych klipów bez dotykania folderu wideo."""
    return CANVA_BULK_SERVICE.cancel_pending_move()


@app.post("/api/canva-bulk/settings")
async def api_canva_bulk_settings(payload: dict[str, Any]) -> dict[str, Any]:
    """Zapisuje prompt oraz konfigurację kolejki publikacji YouTube."""
    try:
        return CANVA_BULK_SERVICE.update_settings(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/canva-bulk/publish/start")
async def api_canva_bulk_publish_start() -> dict[str, Any]:
    """Uruchamia kolejkę publikacji klipów na YouTube (z zaplanowanymi slotami na 18:00)."""
    try:
        return CANVA_BULK_SERVICE.start_publish()
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/canva-bulk/publish/pause")
async def api_canva_bulk_publish_pause() -> dict[str, Any]:
    """Wstrzymuje kolejkę publikacji YouTube."""
    return CANVA_BULK_SERVICE.pause_publish()


@app.post("/api/canva-bulk/publish/resume")
async def api_canva_bulk_publish_resume() -> dict[str, Any]:
    """Wznawia kolejkę publikacji YouTube."""
    return CANVA_BULK_SERVICE.resume_publish()


@app.post("/api/canva-bulk/publish/stop")
async def api_canva_bulk_publish_stop() -> dict[str, Any]:
    """Zatrzymuje kolejkę publikacji YouTube."""
    return CANVA_BULK_SERVICE.stop_publish()


@app.post("/api/canva-bulk/publish/retry-failed")
async def api_canva_bulk_publish_retry_failed() -> dict[str, Any]:
    """Przywraca błędne klipy do ponownego wysłania."""
    return CANVA_BULK_SERVICE.retry_failed()


# ---------------------------------------------------------------------------
# Learning OS — Moduł Notebook Manager (NLM Studio + Chat Bridge + TapNote)
# ---------------------------------------------------------------------------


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


class NotebookMindMapPayload(BaseModel):
    notebook_url: str
    enrich: bool = True


class NotebookBranchStudyPayload(BaseModel):
    notebook_url: str
    node_label: str
    mode: Literal["flashcards", "quiz"] = "flashcards"


@app.get("/api/notebook-manager/notebooks")
async def api_notebook_manager_list_notebooks() -> dict[str, Any]:
    """Pobiera listę istniejących notatników z konta Google w NotebookLM."""
    try:
        engine = REGISTRY.get_visual_engine("notebooklm", load_config(BASE_DIR / "config.json"))
        notebooks = await engine.list_user_notebooks()
        return {"notebooks": notebooks, "studio_types": STUDIO_ARTIFACT_TYPES}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/notebook-manager/open-topic")
async def api_notebook_manager_open_topic(payload: NotebookTopicPayload) -> dict[str, Any]:
    """Tworzy nowy notatnik z tematu i uruchamia Fast Research (Discover / Web search)."""
    try:
        return await NOTEBOOK_MANAGER_SERVICE.create_from_topic(payload.topic)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/notebook-manager/open-sources")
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

    upload_dir = TEMP_DIR / "notebook_manager_uploads"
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
        return await NOTEBOOK_MANAGER_SERVICE.create_from_sources(
            title=title,
            urls=urls,
            pasted_texts=pasted_texts,
            file_paths=saved_files,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/notebook-manager/open-existing")
async def api_notebook_manager_open_existing(payload: NotebookExistingPayload) -> dict[str, Any]:
    """Otwiera istniejący notatnik z konta Google bez tworzenia nowego."""
    try:
        return await NOTEBOOK_MANAGER_SERVICE.open_existing_notebook(payload.notebook_url, payload.title)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/notebook-manager/state")
async def api_notebook_manager_state(notebook_url: str) -> dict[str, Any]:
    """Zwraca zapisany stan i cache lokalny wybranego notatnika."""
    return NOTEBOOK_MANAGER_SERVICE.load_cache(notebook_url)


@app.post("/api/notebook-manager/sources/add")
async def api_notebook_manager_add_source(payload: NotebookAddSourcePayload) -> dict[str, Any]:
    """Dodaje nowe źródło do aktywnego notatnika."""
    try:
        return await NOTEBOOK_MANAGER_SERVICE.add_source_to_notebook(
            payload.notebook_url, payload.source_type, payload.value, payload.title
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/notebook-manager/sources/toggle")
async def api_notebook_manager_toggle_source(payload: NotebookToggleSourcePayload) -> dict[str, Any]:
    """Przełącza zaznaczenie źródła w panelu Źródła."""
    return NOTEBOOK_MANAGER_SERVICE.toggle_source(payload.notebook_url, payload.source_id, payload.selected)


@app.post("/api/notebook-manager/chat")
async def api_notebook_manager_chat(payload: NotebookChatPayload) -> dict[str, Any]:
    """Wysyła prompt przez Playwright do aktywnego czatu NLM i zwraca odpowiedź z cytowaniami."""
    try:
        return await NOTEBOOK_MANAGER_SERVICE.send_chat_message(
            payload.notebook_url, payload.prompt, mode_chip=payload.mode_chip
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/notebook-manager/chat/pin-source")
async def api_notebook_manager_pin_chat_source(payload: NotebookPinChatPayload) -> dict[str, Any]:
    """Przypina odpowiedź z czatu jako nową notatkę/źródło w aktywnym notatniku."""
    try:
        return NOTEBOOK_MANAGER_SERVICE.pin_chat_reply_as_source(
            payload.notebook_url, payload.reply_text, payload.title
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/notebook-manager/chat/to-mindmap")
async def api_notebook_manager_chat_to_mindmap(payload: NotebookPinChatPayload) -> dict[str, Any]:
    """Dodaje odpowiedź z czatu jako nowy kafelek na mapie myśli TapNote."""
    try:
        return NOTEBOOK_MANAGER_SERVICE.add_chat_reply_as_mindmap_node(
            payload.notebook_url, payload.reply_text, payload.title, payload.parent_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/notebook-manager/studio/generate")
async def api_notebook_manager_studio_generate(payload: NotebookStudioGeneratePayload) -> dict[str, Any]:
    """Zleca generowanie artefaktu Studio w trybie `notebooklm` lub `custom` (Wersja własna)."""
    try:
        res = NOTEBOOK_MANAGER_SERVICE.start_studio_generation(
            payload.notebook_url, payload.artifact_type, mode=payload.mode, options=payload.options
        )
        if res.get("mode") == "custom" and payload.artifact_type in ("audio_overview", "video_overview"):
            arts = (res.get("state") or {}).get("artifacts") or []
            if arts and arts[0].get("id"):
                res["state"] = await NOTEBOOK_MANAGER_SERVICE.ensure_custom_media(
                    payload.notebook_url, arts[0]["id"]
                )
        return res
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/notebook-manager/media/{filename}")
async def api_notebook_manager_media(filename: str) -> FileResponse:
    """Udostępnia lokalnie wygenerowane pliki audio/wideo z Notebook Managera."""
    safe_name = Path(filename).name
    target = (NOTEBOOK_MANAGER_SERVICE.media_dir / safe_name).resolve()
    if target.parent != NOTEBOOK_MANAGER_SERVICE.media_dir.resolve() or not target.is_file():
        raise HTTPException(status_code=404, detail="Nie znaleziono pliku multimedialnego.")
    return FileResponse(target)


@app.get("/api/audio/export")
async def api_export_universal_audio(filename: str, fmt: Literal["wav", "mp3"] = "wav") -> FileResponse:
    """Eksportuje plik audio z Notebook Managera / temp w standardzie montażowym WAV (48kHz Stereo) lub MP3 (192k)."""
    from engines.composer.universal_media import export_universal_audio

    safe_name = Path(filename).name
    src = (NOTEBOOK_MANAGER_SERVICE.media_dir / safe_name).resolve()
    if src.parent != NOTEBOOK_MANAGER_SERVICE.media_dir.resolve() or not src.is_file():
        raise HTTPException(status_code=404, detail="Nie znaleziono źródłowego pliku audio.")
    out_path = NOTEBOOK_MANAGER_SERVICE.media_dir / f"{src.stem}_48k.{fmt}"
    await asyncio.to_thread(export_universal_audio, src, out_path, fmt)
    media_type = "audio/mpeg" if fmt == "mp3" else "audio/wav"
    return FileResponse(out_path, media_type=media_type, filename=out_path.name)


@app.get("/api/notebook-manager/reports/suggested-templates")
async def api_notebook_manager_suggested_report_templates(notebook_url: str) -> dict[str, Any]:
    """Zwraca sugerowane szablony raportów dopasowane do aktywnego notatnika."""
    try:
        return {"templates": NOTEBOOK_MANAGER_SERVICE.get_suggested_report_templates(notebook_url)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/notebook-manager/studio/tasks/{task_id}")
async def api_notebook_manager_studio_task(task_id: str) -> dict[str, Any]:
    """Zwraca postęp generowania artefaktu Studio."""
    try:
        return NOTEBOOK_MANAGER_SERVICE.get_studio_task(task_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/notebook-manager/mind-map/load")
async def api_notebook_manager_load_mindmap(payload: NotebookMindMapPayload) -> dict[str, Any]:
    """Pobiera strukturę mapy myśli i opcjonalnie wzbogaca kafelki w stylu TapNote."""
    try:
        return await NOTEBOOK_MANAGER_SERVICE.fetch_mind_map_and_enrich(
            payload.notebook_url, force_enrich=payload.enrich
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/notebook-manager/mind-map/enrich")
async def api_notebook_manager_enrich_mindmap(payload: NotebookMindMapPayload) -> dict[str, Any]:
    """Wzbogaca wszystkie kafelki mapy myśli zwięzłymi 2-3 zdaniowymi opisami w stylu TapNote."""
    try:
        return await NOTEBOOK_MANAGER_SERVICE.fetch_mind_map_and_enrich(payload.notebook_url, force_enrich=True)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/notebook-manager/mind-map/branch-study")
async def api_notebook_manager_branch_study(payload: NotebookBranchStudyPayload) -> dict[str, Any]:
    """Zamienia wybraną gałąź mapy myśli w fiszki lub quiz na czacie NLM."""
    try:
        return await NOTEBOOK_MANAGER_SERVICE.branch_to_flashcards_or_quiz(
            payload.notebook_url, payload.node_label, payload.mode
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/notebook-manager/mind-map/nodes/add")
async def api_notebook_manager_add_node(payload: NotebookNodeAddPayload) -> dict[str, Any]:
    """Dodaje własny kafelek / gałąź do mapy myśli TapNote."""
    try:
        return NOTEBOOK_MANAGER_SERVICE.add_mind_map_node(
            payload.notebook_url,
            payload.parent_id,
            payload.label,
            payload.icon,
            payload.summary,
            payload.color,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/notebook-manager/mind-map/nodes/update")
async def api_notebook_manager_update_node(payload: NotebookNodeUpdatePayload) -> dict[str, Any]:
    """Edytuje tytuł, ikonę, opis, kolor lub status nauki wybranego kafelka na mapie myśli."""
    try:
        return NOTEBOOK_MANAGER_SERVICE.update_mind_map_node(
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


@app.post("/api/notebook-manager/mind-map/nodes/delete")
async def api_notebook_manager_delete_node(payload: NotebookNodeDeletePayload) -> dict[str, Any]:
    """Usuwa własny kafelek z mapy myśli TapNote."""
    try:
        return NOTEBOOK_MANAGER_SERVICE.delete_mind_map_node(payload.notebook_url, payload.node_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/notebook-manager/artifacts/send-to-desk-dash")
async def api_notebook_manager_send_to_desk_dash(payload: NotebookArtifactPipelinePayload) -> dict[str, Any]:
    """1-Click Pipeline: konwertuje Quiz / Bank Błędów / Flashcards na zestaw JSON w Desk Dash."""
    try:
        return NOTEBOOK_MANAGER_SERVICE.send_artifact_to_desk_dash(
            payload.notebook_url, payload.artifact_id, DESK_DASH_SERVICE, only_question_ids=payload.only_question_ids
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/notebook-manager/artifacts/prepare-video-factory")
async def api_notebook_manager_prepare_video_factory(payload: NotebookArtifactPipelinePayload) -> dict[str, Any]:
    """1-Click Pipeline: przygotowuje wsad ze Slide Deck / Audio Overview dla AI Video Factory."""
    try:
        return NOTEBOOK_MANAGER_SERVICE.prepare_artifact_for_video_factory(
            payload.notebook_url, payload.artifact_id
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/notebook-manager/artifacts/trash")
async def api_notebook_manager_trash_artifact(payload: NotebookArtifactPipelinePayload) -> dict[str, Any]:
    """Przenosi wybrany artefakt do trwałego kosza w cache notatnika."""
    try:
        return NOTEBOOK_MANAGER_SERVICE.trash_artifact(payload.notebook_url, payload.artifact_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/notebook-manager/artifacts/restore")
async def api_notebook_manager_restore_artifact(payload: NotebookArtifactPipelinePayload) -> dict[str, Any]:
    """Przywraca artefakt z kosza na listę aktywnych artefaktów."""
    try:
        return NOTEBOOK_MANAGER_SERVICE.restore_artifact(payload.notebook_url, payload.artifact_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/notebook-manager/artifacts/delete-permanent")
async def api_notebook_manager_delete_artifact_perm(payload: NotebookArtifactPipelinePayload) -> dict[str, Any]:
    """Usuwa artefakt trwale z kosza."""
    try:
        return NOTEBOOK_MANAGER_SERVICE.delete_artifact_permanently(payload.notebook_url, payload.artifact_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/notebook-manager/artifacts/empty-trash")
async def api_notebook_manager_empty_trash(payload: NotebookMindMapPayload) -> dict[str, Any]:
    """Opróżnia trwale cały kosz artefaktów."""
    return NOTEBOOK_MANAGER_SERVICE.empty_trash(payload.notebook_url)


@app.post("/api/notebook-manager/flashcards/from-selection")
async def api_notebook_manager_flashcard_from_selection(payload: NotebookFlashcardSelectionPayload) -> dict[str, Any]:
    """Raport v2.0: tworzy gotową fiszkę z zaznaczonego fragmentu tekstu i dopisuje ją do talii."""
    try:
        return NOTEBOOK_MANAGER_SERVICE.add_flashcard_from_selection(
            payload.notebook_url, payload.selection_text, payload.front, payload.back
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/notebook-manager/artifacts/update-slides")
async def api_notebook_manager_update_slides(payload: NotebookSlideDeckUpdatePayload) -> dict[str, Any]:
    """Slide Deck v2.0: zapisuje edytowane slajdy oraz notatki prezentera/lektora."""
    try:
        return NOTEBOOK_MANAGER_SERVICE.update_slide_deck(
            payload.notebook_url, payload.artifact_id, payload.slides, payload.transitions
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/notebook-manager/infographic/magic-layers")
async def api_notebook_manager_magic_layers(payload: NotebookArtifactPipelinePayload) -> dict[str, Any]:
    """Infographic v2.0 Magic Layers: rozbija infografikę na oczyszczone tło + edytowalne warstwy."""
    try:
        return NOTEBOOK_MANAGER_SERVICE.extract_infographic_magic_layers(
            payload.notebook_url, payload.artifact_id
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/notebook-manager/infographic/export-pdf")
async def api_notebook_manager_export_pdf(payload: NotebookInfographicPdfPayload) -> Response:
    """Infographic v2.0: eksportuje aktualną planszę (z warstwami Magic Layers i stylem) jako PDF."""
    try:
        pdf_bytes = NOTEBOOK_MANAGER_SERVICE.export_png_data_url_to_pdf(payload.png_data_url, title=payload.title)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="infographic.pdf"'},
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Błąd eksportu PDF: {exc}") from exc


if __name__ == "__main__":
    host = str(CONFIG.get("server", {}).get("host", "0.0.0.0"))
    port = int(CONFIG.get("server", {}).get("port", 8000))
    lan_ip = detect_lan_ip()

    print("\n============================================================")
    print("  AI Video Factory - serwer uruchomiony")
    print(f"  Desktop (lokalnie):   http://127.0.0.1:{port}")
    print(f"  Smartfon (Wi-Fi/LAN): http://{lan_ip}:{port}")
    print("============================================================\n")

    uvicorn.run(app, host=host, port=port, reload=False, log_level="info")
