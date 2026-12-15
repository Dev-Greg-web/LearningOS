"""
Cel pliku:
    Moduł odpowiedzialny za wczytywanie, scalanie z wartościami domyślnymi oraz
    zapisywanie centralnej konfiguracji aplikacji w pliku `config.json`.

Format danych wejściowych:
    - Ścieżka do pliku JSON (`Path | str`) lub słownik (`dict`) z częściowymi
      ustawieniami przy aktualizacji konfiguracji.

Format danych wyjściowych:
    - Słownik konfiguracyjny Pythona (`dict[str, Any]`) gwarantujący obecność
      wszystkich sekcji wymaganych przez silniki oraz serwer FastAPI.

Klucze używane z `config.json`:
    - `server`, `paths`, `audio`, `visual`, `composer` (cała struktura główna).
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

PROJECT_ROOT: Path = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.json"
IS_VERCEL: bool = (
    os.getenv("VERCEL") == "1"
    or os.getenv("IS_VERCEL") == "1"
    or bool(os.getenv("VERCEL_ENV"))
    or not os.access(PROJECT_ROOT, os.W_OK)
)

_WRITABLE_ROOT_PREFIXES = (
    "temp",
    "temp_assets",
    "data",
    "books",
    "output",
    "music",
    "chrome_nlm_profile",
    "chrome_profile",
    "logs",
)


def resolve_project_path(raw_path: str | Path) -> Path:
    """Rozwiązuje ścieżkę względem `PROJECT_ROOT` lub `/tmp` w środowisku read-only (Vercel)."""
    path = Path(raw_path)
    if path.is_absolute():
        return path
    clean = str(raw_path).lstrip("./\\").replace("\\", "/")
    if IS_VERCEL and any(clean == p or clean.startswith(f"{p}/") for p in _WRITABLE_ROOT_PREFIXES):
        return (Path("/tmp") / clean).resolve()
    return (PROJECT_ROOT / path).resolve()


DEFAULT_CONFIG: dict[str, Any] = {
    "server": {
        "host": "0.0.0.0",
        "port": 8000,
    },
    "paths": {
        "output_dir": "output",
        "temp_dir": "temp",
        "music_dir": "music",
        "templates_dir": "templates_slides",
        "sample_data_dir": "sample_data",
    },
    "audio": {
        "default_engine": "voicestudio",
        "voicestudio": {
            "mode": "auto",
            "api_url": "http://127.0.0.1:5002",
            "api_endpoint": "/api/tts",
            "cli_command": "voicestudio",
            "voice": "pl_default",
            "default_narrator_voice": "91f28acb",
            "speed": 1.0,
            "timeout_sec": 30,
            "fallback_to_mock": True,
            "mastering_enabled": True,
        },
        "elevenlabs": {
            "api_key": "",
            "model_id": "eleven_flash_v2_5",
            "output_format": "mp3_44100_128",
            "custom_voices": [],
        },
    },
    "gemini_web": {
        "api_key": "",
        "model": "gemini-2.5-flash",
        "app_url": "https://gemini.google.com/app",
        "cdp_url": "http://127.0.0.1:9222",
        "profile_dir": "./chrome_nlm_profile",
        "headless": False,
        "chunk_size": 15,
        "response_timeout_ms": 180000,
    },
    "visual": {
        "default_engine": "tailwind",
        "tailwind": {
            "templates_dir": "templates_slides",
            "headless": True,
            "device_scale_factor": 1,
        },
        "notebooklm": {
            "profile_dir": "./chrome_nlm_profile",
            "daily_limit": 20,
            "usage_file": "temp/nlm_usage.json",
            "headless": False,
            "timeout_ms": 180000,
        },
        "comfyui": {
            "api_url": "http://127.0.0.1:8188",
            "workflow_path": "workflows/flux_workflow_api.json",
            "poll_interval_sec": 1.5,
            "timeout_sec": 180,
        },
    },
    "composer": {
        "prefer_nvenc": True,
        "nvenc_preset": "p4",
        "x264_preset": "medium",
        "crf": 20,
        "fps": 30,
        "ken_burns_enabled": True,
        "ken_burns_zoom": 1.08,
        "music_volume": 0.15,
        "subtitle_font_size": 22,
    },
    "learning_os": {
        "desk_dash": {
            "app_url": "/desk-dash-app/",
            "local_dir": "../DeskDash",
        },
        "canva_bulk": {
            "downloads_dir": "",
            "target_video_dir": "",
            "auto_watch": True,
        },
    },
}


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Rekurencyjnie scala słownik `override` ze słownikiem bazowym `base`."""
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_config(config_path: Path | str = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """Wczytuje `config.json` i uzupełnia brakujące klucze wartościami domyślnymi."""
    requested_path = Path(config_path)
    runtime_path = resolve_project_path(f"data/{requested_path.name}") if IS_VERCEL else requested_path
    path = runtime_path if runtime_path.is_file() else requested_path
    if not path.exists():
        if not IS_VERCEL:
            save_config(DEFAULT_CONFIG, path)
        return copy.deepcopy(DEFAULT_CONFIG)

    with path.open("r", encoding="utf-8") as handle:
        raw = json.load(handle)

    if not isinstance(raw, dict):
        return copy.deepcopy(DEFAULT_CONFIG)
    return deep_merge(DEFAULT_CONFIG, raw)


def save_config(config: dict[str, Any], config_path: Path | str = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """Zapisuje pełny słownik konfiguracji do pliku JSON na dysku."""
    path = Path(config_path)
    if IS_VERCEL:
        path = resolve_project_path(f"data/{path.name}")
    merged = deep_merge(DEFAULT_CONFIG, config)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(merged, handle, indent=2, ensure_ascii=False)
    return merged
