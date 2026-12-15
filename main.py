"""
Cel pliku:
    Główny punkt wejścia aplikacji webowej Learning OS / AI Video Factory (FastAPI + Uvicorn).
    Konfiguruje aplikację, montuje katalogi statyczne, rejestruje routery z `routers/`
    oraz uruchamia serwer Uvicorn z banerem sieciowym LAN.

Format danych wejściowych:
    - Żądania HTTP kierowane do routerów z pakietu `routers.*`.

Format danych wyjściowych:
    - Aplikacja ASGI `app` obsługująca interfejs webowy, REST API, SSE oraz zasoby statyczne.

Klucze używane z `config.json`:
    - `server.host`, `server.port`
    - `paths.output_dir`, `paths.temp_dir`, `paths.music_dir`, `paths.sample_data_dir`
"""

from __future__ import annotations

import asyncio
import os
os.environ.setdefault("VERCEL", "1") if os.getenv("VERCEL_ENV") else None

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from config_loader import IS_VERCEL, resolve_project_path

from database import init_db, run_migrations

from routers import (
    admin,
    auth,
    book_reader,
    canva,
    canva_bulk,
    dependencies as deps,
    desk_dash,
    fiszki,
    google_oauth,
    learning_tts,
    notebook_manager,
    notebook_manager_artifacts,
    remote_jobs,
    sources,
    subtitles,
    system,
    video_factory,
    voices,
)

# Re-eksport współdzielonych obiektów i ścieżek (100% kompatybilności z testami i importami)
BASE_DIR = deps.BASE_DIR
CONFIG = deps.CONFIG
REGISTRY = deps.REGISTRY
PIPELINE = deps.PIPELINE
CANVA_CLIENT = deps.CANVA_CLIENT
DESK_DASH_SERVICE = deps.DESK_DASH_SERVICE
STATIC_DIR = deps.STATIC_DIR
TEMPLATES_DIR = deps.TEMPLATES_DIR
TEMPLATES = deps.TEMPLATES
VOICE_PREVIEWS_DIR = deps.VOICE_PREVIEWS_DIR
NOTEBOOKS_CACHE_PATH = deps.NOTEBOOKS_CACHE_PATH
OUTPUT_DIR = deps.OUTPUT_DIR
TEMP_DIR = deps.TEMP_DIR
TEMP_ASSETS_DIR = deps.TEMP_ASSETS_DIR
MUSIC_DIR = deps.MUSIC_DIR
SAMPLE_DIR = deps.SAMPLE_DIR
ASSETS_FONTS_DIR = deps.ASSETS_FONTS_DIR
CANVA_ASSETS_DIR = deps.CANVA_ASSETS_DIR
CANVA_BULK_SERVICE = deps.CANVA_BULK_SERVICE
NOTEBOOK_MANAGER_SERVICE = deps.NOTEBOOK_MANAGER_SERVICE
LOCAL_SOURCE_SESSIONS = deps.LOCAL_SOURCE_SESSIONS
SUBTITLE_PRESETS_PATH = deps.SUBTITLE_PRESETS_PATH
detect_lan_ip = deps.detect_lan_ip

app = FastAPI(title="AI Video Factory", version="2.0.0")


@app.middleware("http")
async def _security_headers_middleware(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    if request.url.path.startswith("/desk-dash-app"):
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
    else:
        response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/static/") or request.url.path.startswith("/fonts/"):
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
    if request.url.path in ("/static/sw.js", "/sw.js"):
        response.headers["Service-Worker-Allowed"] = "/"
    return response

app.add_middleware(GZipMiddleware, minimum_size=500)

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

_bundled_dd = BASE_DIR / "desk_dash_dist"
_desk_dash_root = CONFIG.get("learning_os", {}).get("desk_dash", {}).get("local_dir", "../DeskDash")
_desk_dash_dist = _bundled_dd if _bundled_dd.is_dir() else (resolve_project_path(_desk_dash_root) / "dist")
if _desk_dash_dist.is_dir():
    app.mount("/desk-dash-app", StaticFiles(directory=str(_desk_dash_dist), html=True), name="desk_dash_app")

for _router in (
    admin.router,
    auth.router,
    book_reader.router,
    system.router,
    video_factory.router,
    sources.router,
    voices.router,
    subtitles.router,
    canva.router,
    canva_bulk.router,
    desk_dash.router,
    fiszki.router,
    google_oauth.router,
    learning_tts.router,
    notebook_manager.router,
    notebook_manager_artifacts.router,
    remote_jobs.router,
):
    app.include_router(_router)


@app.on_event("startup")
async def _ensure_music_presets_on_startup() -> None:
    """Inicjalizuje bazę SQLite, uruchamia migracje JSON oraz generuje brakujące presety WAV."""
    init_db()
    run_migrations()
    from pc_worker import start_pc_worker
    start_pc_worker()
    if not IS_VERCEL:
        try:
            from engines.audio.music_synth import ensure_default_music_presets
            await asyncio.to_thread(ensure_default_music_presets, MUSIC_DIR)
        except ImportError:
            pass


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
