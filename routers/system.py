"""
Cel pliku:
    Router FastAPI dla endpointów systemowych (strona główna, `/api/health`, `/api/config`, logowanie/reset bota, muzyka, czcionki, `/api/audio/export`).

Format danych wejściowych:
    Żądania HTTP bez ciała lub konfiguracja JSON (`dict[str, Any]`) na `/api/config`.

Format danych wyjściowych:
    Odpowiedzi HTML (`/`), JSON (`/api/health`, `/api/config`, `/api/music`, `/api/fonts`, `/api/styles`, `/api/sample-batch`) oraz pliki audio (`/api/audio/export`).

Klucze używane z `config.json`:
    `server.*`, `paths.*`, `gemini_web.*`, `composer.*`, `visual.*`.
"""

from __future__ import annotations
import asyncio
import json
import os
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
from routers import dependencies as deps
from routers.auth import get_current_user, is_authenticated
router = APIRouter()
IS_VERCEL = os.getenv("VERCEL") == "1" or bool(os.getenv("VERCEL_ENV"))


@router.get("/api/system/status")
async def api_system_status() -> dict[str, Any]:
    """Lekki endpoint statusu środowiska (natychmiastowa odpowiedź na Vercel, szybki check lokalnie)."""
    from database.pg_adapter import is_postgres_enabled

    db_status = "neon_connected" if is_postgres_enabled() else ("sqlite_tmp" if IS_VERCEL else "sqlite_local")
    if IS_VERCEL:
        pc_worker_online = False
        try:
            from datetime import datetime, timezone
            from database import CloudRepository
            st = CloudRepository().get_kv("pc_worker_status", {}) or {}
            last_seen = st.get("last_seen")
            if last_seen:
                dt = datetime.fromisoformat(str(last_seen))
                pc_worker_online = (datetime.now(timezone.utc) - dt).total_seconds() <= 15
        except Exception:
            pc_worker_online = False
        return {
            "ok": True,
            "mode": "cloud",
            "is_vercel": True,
            "pc_worker_online": pc_worker_online,
            "database": db_status,
            "status_label": "PC Worker Online" if pc_worker_online else "Offline (Cloud)",
            "services": {
                "comfyui": "cloud_disabled",
                "nvenc": "cloud_disabled",
                "voicestudio": "cloud_disabled",
                "gemini_web": "cloud_disabled",
            },
        }
    return {
        "ok": True,
        "mode": "local",
        "is_vercel": False,
        "database": db_status,
        "status_label": "Online (Local)",
        "services": {
            "comfyui": "local_ready",
            "nvenc": "local_ready",
            "voicestudio": "local_ready",
            "gemini_web": "local_ready",
        },
    }

@router.get("/", include_in_schema=False)
async def serve_index(request: Request) -> Response:
    """Serwuje główny pełnoekranowy interfejs dashboardu (Jinja2 lub fallback static)."""
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=302)
    current_user = get_current_user(request) or {"role": "guest", "permissions": []}
    templates_dir = deps.resolve_dep("BASE_DIR") / "templates"
    if (templates_dir / "index.html").is_file():
        tpl = deps.resolve_dep("TEMPLATES")
        if tpl is None:
            from fastapi.templating import Jinja2Templates
            tpl = Jinja2Templates(directory=str(templates_dir))
        return tpl.TemplateResponse(request, "index.html", {"current_user": current_user})
    index_path = deps.resolve_dep("STATIC_DIR") / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Brak pliku index.html")
    return FileResponse(str(index_path))

@router.get("/index.html", include_in_schema=False)
async def redirect_index_html() -> RedirectResponse:
    """Przekierowuje żądania `/index.html` na `/`, eliminując 404 w logach Vercel."""
    return RedirectResponse(url="/", status_code=302)


@router.get("/sw.js", include_in_schema=False)
async def serve_service_worker() -> FileResponse:
    """Serwuje Service Worker z nagłówkiem `Service-Worker-Allowed: /`."""
    return FileResponse(
        deps.resolve_dep("STATIC_DIR") / "sw.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


@router.get("/api/health")
async def api_health() -> dict[str, Any]:
    """Zwraca kompletny stan środowiska dla panelu bocznego (Sesja Google, NVENC, VoiceStudio, ComfyUI, LAN)."""

    deps.update_runtime_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))
    from engines.composer import FFmpegComposer
    composer = FFmpegComposer(deps.resolve_dep("CONFIG"))
    try:
        ffmpeg_path = composer.find_ffmpeg()
        nvenc_available = composer.detect_nvenc()
        active_codec = composer.active_video_codec()
    except Exception as exc:
        ffmpeg_path = f"Brak ({exc})"
        nvenc_available = False
        active_codec = "unavailable"

    from engines.gemini_web_bot import GeminiWebBot, open_login_browser_process
    bot = GeminiWebBot(deps.resolve_dep("CONFIG"))
    google_session = bot.check_session_status()

    try:
        vs_status = await deps.resolve_dep("REGISTRY").get_audio_engine("voicestudio", deps.resolve_dep("CONFIG")).check_status()
    except Exception as exc:
        vs_status = {"online": False, "label": str(exc)}

    try:
        comfy_status = await deps.resolve_dep("REGISTRY").get_visual_engine("comfyui_flux", deps.resolve_dep("CONFIG")).check_status()
    except Exception as exc:
        comfy_status = {"online": False, "label": str(exc)}

    port = int(deps.resolve_dep("CONFIG").get("server", {}).get("port", 8000))
    lan_ip = deps.detect_lan_ip()
    return {
        "status": "ok",
        "python_version": sys.version.split()[0],
        "ffmpeg_path": ffmpeg_path,
        "nvenc_available": nvenc_available,
        "active_codec": active_codec,
        "google_session": google_session,
        "voicestudio_status": vs_status,
        "comfyui_status": comfy_status,
        "canva_status": deps.resolve_dep("CANVA_CLIENT").get_local_status(),
        "lan_url": f"http://{lan_ip}:{port}",
        "local_url": f"http://127.0.0.1:{port}",
    }

@router.post("/api/open-google-login")
@router.post("/api/open-chrome-profile")
async def api_open_google_login() -> dict[str, Any]:
    """Otwiera widoczne okno Edge/Chrome na profilu bota przez `subprocess.Popen`."""
    from config_loader import IS_VERCEL
    if IS_VERCEL:
        return {"ok": False, "message": "Okno Edge bota otwiera się tylko na lokalnym PC (http://127.0.0.1:8000 po uruchomieniu python main.py)."}

    deps.update_runtime_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))
    from engines.gemini_web_bot import GeminiWebBot, open_login_browser_process
    bot = GeminiWebBot(deps.resolve_dep("CONFIG"))
    app_url = str(deps.resolve_dep("CONFIG").get("gemini_web", {}).get("app_url", "https://gemini.google.com/app"))
    try:
        return open_login_browser_process(bot._profile_dir(), app_url=app_url)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/reset-bot")
async def api_reset_bot() -> dict[str, Any]:
    """Awaryjnie zamyka wiszące procesy bota i zwalnia blokadę kolejki."""
    from config_loader import IS_VERCEL
    if IS_VERCEL:
        return {"ok": False, "message": "Okno Edge bota otwiera się tylko na lokalnym PC (http://127.0.0.1:8000 po uruchomieniu python main.py)."}
    cancelled = deps.resolve_dep("PIPELINE").cancel_all_running_jobs()
    from engines.gemini_web_bot import reset_bot_state
    result = await reset_bot_state()
    result["cancelled_jobs"] = cancelled
    return result

@router.get("/api/styles")
async def api_styles() -> dict[str, Any]:
    """Zwraca pełny katalog stylów wizualnych dostępnych w aplikacji."""
    from engines.visual.notebooklm_engine import NotebookLMVisualEngine
    return {"styles": NotebookLMVisualEngine.NLM_SLIDE_STYLES}

@router.get("/api/fonts")
async def api_fonts() -> dict[str, Any]:
    """Zwraca wbudowane czcionki oraz własne pliki `.ttf`/`.otf`/`.woff2` z `assets/fonts/`."""
    builtin = ["Montserrat", "Poppins", "Inter", "Anton", "Bebas Neue", "Arial"]
    from engines.subtitles.pro_renderer import ProSubtitleRenderer
    custom = ProSubtitleRenderer.discover_custom_fonts(deps.resolve_dep("ASSETS_FONTS_DIR"))
    return {"builtin": builtin, "custom": custom}

@router.get("/api/music")
async def api_music() -> dict[str, Any]:
    """Zwraca listę dostępnych podkładów muzycznych z katalogu `music/`."""
    allowed_ext = {".wav", ".mp3", ".ogg", ".m4a", ".flac"}
    tracks = [
        {"filename": p.name, "size_kb": round(p.stat().st_size / 1024, 1)}
        for p in sorted(deps.resolve_dep("MUSIC_DIR").iterdir())
        if p.is_file() and p.suffix.lower() in allowed_ext
    ]
    return {"tracks": tracks}


class MusicPresetRequest(BaseModel):
    """Żądanie wygenerowania wbudowanego podkładu WAV."""

    preset_id: str = Field(..., min_length=1)


@router.get("/api/music/file/{filename}")
async def api_music_file(filename: str) -> FileResponse:
    """Serwuje wskazany podkład muzyczny z `music/` do odsłuchu w przeglądarce."""
    allowed_ext = {".wav", ".mp3", ".ogg", ".m4a", ".flac"}
    safe_name = Path(filename).name
    music_dir = deps.resolve_dep("MUSIC_DIR").resolve()
    target = (music_dir / safe_name).resolve()
    if target.parent != music_dir or not target.is_file() or target.suffix.lower() not in allowed_ext:
        raise HTTPException(status_code=404, detail="Nie znaleziono pliku podkładu muzycznego.")
    media_map = {
        ".wav": "audio/wav",
        ".mp3": "audio/mpeg",
        ".ogg": "audio/ogg",
        ".m4a": "audio/mp4",
        ".flac": "audio/flac",
    }
    return FileResponse(target, media_type=media_map.get(target.suffix.lower(), "application/octet-stream"))


@router.post("/api/music/generate-preset")
async def api_generate_music_preset(payload: MusicPresetRequest) -> dict[str, Any]:
    """Syntetyzuje lokalny podkład WAV (48 kHz Stereo) dla wskazanego presetu lub wszystkich (`all`)."""
    music_dir = deps.resolve_dep("MUSIC_DIR")
    from engines.audio.music_synth import MUSIC_PRESETS, generate_music_preset
    preset_ids = list(MUSIC_PRESETS.keys()) if payload.preset_id == "all" else [payload.preset_id]
    generated_paths: list[Path] = []
    try:
        for pid in preset_ids:
            out_path = await asyncio.to_thread(generate_music_preset, pid, music_dir, True)
            generated_paths.append(out_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    allowed_ext = {".wav", ".mp3", ".ogg", ".m4a", ".flac"}
    tracks = [
        {"filename": p.name, "size_kb": round(p.stat().st_size / 1024, 1)}
        for p in sorted(music_dir.iterdir())
        if p.is_file() and p.suffix.lower() in allowed_ext
    ]
    first_path = generated_paths[0]
    return {
        "generated": True,
        "generated_files": [p.name for p in generated_paths],
        "track": {
            "preset_id": payload.preset_id,
            "filename": first_path.name,
            "size_kb": round(first_path.stat().st_size / 1024, 1),
        },
        "tracks": tracks,
    }

@router.get("/api/sample-batch")
async def api_sample_batch() -> JSONResponse:
    """Zwraca zawartość `sample_data/sample_batch.json`."""
    sample_file = deps.resolve_dep("SAMPLE_DIR") / "sample_batch.json"
    if not sample_file.exists():
        raise HTTPException(status_code=404, detail="Brak pliku sample_data/sample_batch.json")
    data = json.loads(sample_file.read_text(encoding="utf-8"))
    return JSONResponse(content=data)

@router.get("/api/config")
async def api_get_config() -> dict[str, Any]:
    """Zwraca aktualną konfigurację `config.json`."""

    deps.update_runtime_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))
    return deps.resolve_dep("CONFIG")

@router.post("/api/config")
async def api_update_config(payload: dict[str, Any]) -> dict[str, Any]:
    """Aktualizuje i zapisuje `config.json`."""

    deps.update_runtime_config(save_config(payload, deps.resolve_dep("BASE_DIR") / "config.json"))
    return {"saved": True, "config": deps.resolve_dep("CONFIG")}

@router.get("/api/audio/export")
async def api_export_universal_audio(filename: str, fmt: Literal["wav", "mp3"] = "wav") -> FileResponse:
    """Eksportuje plik audio z Notebook Managera / temp w standardzie montażowym WAV (48kHz Stereo) lub MP3 (192k)."""
    from engines.composer.universal_media import export_universal_audio

    safe_name = Path(filename).name
    src = (deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").media_dir / safe_name).resolve()
    if src.parent != deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").media_dir.resolve() or not src.is_file():
        raise HTTPException(status_code=404, detail="Nie znaleziono źródłowego pliku audio.")
    out_path = deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE").media_dir / f"{src.stem}_48k.{fmt}"
    await asyncio.to_thread(export_universal_audio, src, out_path, fmt)
    media_type = "audio/mpeg" if fmt == "mp3" else "audio/wav"
    return FileResponse(out_path, media_type=media_type, filename=out_path.name)

