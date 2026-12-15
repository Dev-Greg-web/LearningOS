"""
Cel pliku:
    Współdzielone zależności, ścieżki katalogów, instancje serwisów Learning OS
    oraz resolver `resolve_dep()` zapewniający kompatybilność wsteczną z testami
    (monkeypatching atrybutów w module `main`).

Format danych wejściowych:
    - Plik konfiguracyjny `config.json` z katalogu głównego projektu.

Format danych wyjściowych:
    - Zainicjalizowane singletony (`REGISTRY`, `PIPELINE`, serwisy modułów) oraz `TEMPLATES`.

Klucze używane z `config.json`:
    - `paths.output_dir`, `paths.temp_dir`, `paths.music_dir`, `paths.sample_data_dir`
"""

from __future__ import annotations

import shutil
import socket
import sys
import os
from pathlib import Path
from typing import Any

from fastapi.templating import Jinja2Templates

from config_loader import load_config
from engines.canva import CanvaClient
from engines.engine_registry import EngineRegistry
from engines.learning_os import CanvaBulkService, DeskDashService, NotebookManagerService
from pipeline import VideoPipelineManager

BASE_DIR = Path(__file__).resolve().parents[1]
CONFIG = load_config(BASE_DIR / "config.json")
IS_VERCEL = bool(os.getenv("VERCEL"))
RUNTIME_ROOT = Path("/tmp/learningos") if IS_VERCEL else BASE_DIR
if IS_VERCEL:
    CONFIG.setdefault("paths", {}).update(
        {
            "output_dir": str(RUNTIME_ROOT / "output"),
            "temp_dir": str(RUNTIME_ROOT / "temp"),
            "music_dir": str(RUNTIME_ROOT / "music"),
            "sample_data_dir": str(RUNTIME_ROOT / "sample_data"),
            "data_dir": str(RUNTIME_ROOT / "data"),
        }
    )
RUNTIME_DATA_DIR = Path(CONFIG["paths"].get("data_dir", "data"))
if not RUNTIME_DATA_DIR.is_absolute():
    RUNTIME_DATA_DIR = BASE_DIR / RUNTIME_DATA_DIR
RUNTIME_DATA_DIR.mkdir(parents=True, exist_ok=True)
REGISTRY = EngineRegistry().discover()
PIPELINE = VideoPipelineManager(BASE_DIR, REGISTRY)
CANVA_CLIENT = CanvaClient(BASE_DIR)
DESK_DASH_SERVICE = DeskDashService(BASE_DIR, data_dir=RUNTIME_DATA_DIR)

for _dir_key, _default_name in (
    ("output_dir", "output"),
    ("temp_dir", "temp"),
    ("music_dir", "music"),
    ("sample_data_dir", "sample_data"),
):
    _target = Path(CONFIG.get("paths", {}).get(_dir_key, _default_name))
    if not _target.is_absolute():
        _target = BASE_DIR / _target
    _target.mkdir(parents=True, exist_ok=True)

STATIC_DIR = BASE_DIR / "static"
if not STATIC_DIR.is_dir() and not IS_VERCEL:
    STATIC_DIR.mkdir(parents=True, exist_ok=True)
TEMPLATES_DIR = BASE_DIR / "templates"
TEMPLATES = Jinja2Templates(directory=str(TEMPLATES_DIR)) if TEMPLATES_DIR.is_dir() else None
VOICE_PREVIEWS_DIR = RUNTIME_ROOT / "assets" / "voice_previews"
VOICE_PREVIEWS_DIR.mkdir(parents=True, exist_ok=True)
_legacy_voice_previews = STATIC_DIR / "voice_previews"
if _legacy_voice_previews.is_dir():
    for _wav in _legacy_voice_previews.glob("*.wav"):
        _dst = VOICE_PREVIEWS_DIR / _wav.name
        if not _dst.exists() and _wav.stat().st_size > 4096:
            shutil.copy2(_wav, _dst)
NOTEBOOKS_CACHE_PATH = RUNTIME_DATA_DIR / "notebooks_cache.json"
NOTEBOOKS_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
def _configured_path(key: str) -> Path:
    path = Path(CONFIG["paths"][key])
    return (path if path.is_absolute() else BASE_DIR / path).resolve()


OUTPUT_DIR = _configured_path("output_dir")
TEMP_DIR = _configured_path("temp_dir")
TEMP_ASSETS_DIR = RUNTIME_ROOT / "temp_assets"
TEMP_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
MUSIC_DIR = _configured_path("music_dir")
SAMPLE_DIR = _configured_path("sample_data_dir")
ASSETS_FONTS_DIR = RUNTIME_ROOT / "assets" / "fonts"
ASSETS_FONTS_DIR.mkdir(parents=True, exist_ok=True)
CANVA_ASSETS_DIR = OUTPUT_DIR / "canva_assets"
CANVA_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
CANVA_BULK_SERVICE = CanvaBulkService(BASE_DIR, OUTPUT_DIR / "canva_bulk_clips", temp_dir=TEMP_DIR)
NOTEBOOK_MANAGER_SERVICE = NotebookManagerService(BASE_DIR, CONFIG)
LOCAL_SOURCE_SESSIONS: dict[str, list[dict[str, Any]]] = {}
SUBTITLE_PRESETS_PATH = BASE_DIR / "config" / "subtitle_presets.json"


def resolve_dep(name: str) -> Any:
    """Pobiera zależność z `main` (jeśli załadowany/zmockowany) lub z `routers.dependencies`."""
    main_mod = sys.modules.get("main")
    if main_mod is not None and hasattr(main_mod, name):
        return getattr(main_mod, name)
    return globals()[name]


def update_runtime_config(new_cfg: dict[str, Any]) -> dict[str, Any]:
    """Aktualizuje słownik konfiguracji w `dependencies` oraz w module `main`."""
    global CONFIG
    CONFIG = new_cfg
    main_mod = sys.modules.get("main")
    if main_mod is not None:
        setattr(main_mod, "CONFIG", new_cfg)
    return new_cfg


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
