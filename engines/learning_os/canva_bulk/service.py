"""
Cel pliku:
    Główny serwis `CanvaBulkService` łączący trwały stan kolejki, auto-unzip `.zip` oraz publikację YouTube.

Format danych wejściowych:
    Katalog bazowy projektu `base_dir` oraz opcjonalny katalog klipów `uploads_dir`.

Format danych wyjściowych:
    Instancja serwisu Canva Bulk Create gotowa dla routerów FastAPI.

Klucze używane z `config.json`:
    `learning_os.canva_bulk.*`, `gemini_web.cdp_url`.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from config_loader import load_config, save_config
from engines.learning_os.canva_bulk.constants import (
    CANVA_BULK_TEMPLATE_URL,
    DEFAULT_RIDDLES_PROMPT,
    DEFAULT_YOUTUBE_SETTINGS,
)
from engines.learning_os.canva_bulk.youtube_uploader import CanvaBulkPublisherMixin
from engines.learning_os.canva_bulk.zip_watcher import CanvaBulkZipMixin


class CanvaBulkService(CanvaBulkZipMixin, CanvaBulkPublisherMixin):
    """Zarządza ścieżkami folderów, auto-unzip `.zip`, zgodą na przeniesienie i kolejką YouTube 18:00."""

    def __init__(
        self,
        base_dir: Path,
        uploads_dir: Path | None = None,
        temp_dir: Path | None = None,
    ) -> None:
        self.base_dir = Path(base_dir)
        self.config_path = self.base_dir / "config.json"
        runtime_temp_dir = Path(temp_dir) if temp_dir is not None else self.base_dir / "temp"
        self.queue_file = runtime_temp_dir / "canva_bulk_queue.json"
        self.queue_file.parent.mkdir(parents=True, exist_ok=True)
        self.staging_dir = runtime_temp_dir / "canva_bulk_unzipped"
        self.staging_dir.mkdir(parents=True, exist_ok=True)
        self.uploads_dir = Path(uploads_dir or (self.base_dir / "output" / "canva_bulk_clips"))
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

        self._pause_event = asyncio.Event()
        self._pause_event.set()
        self._stop_requested = False
        self._publisher_task: asyncio.Task[None] | None = None
        self._publisher_state = "idle"
        self._current_clip_id = ""
        self._published_today = 0
        self._logs: list[str] = []

        self._state = self._load_state()

    def _load_state(self) -> dict[str, Any]:
        default_state: dict[str, Any] = {
            "prompt": DEFAULT_RIDDLES_PROMPT,
            "processed_zips": {},
            "pending_move": [],
            "clips": [],
            "settings": dict(DEFAULT_YOUTUBE_SETTINGS),
        }
        if not self.queue_file.exists():
            return default_state
        try:
            loaded = json.loads(self.queue_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                settings = {**DEFAULT_YOUTUBE_SETTINGS, **(loaded.get("settings") or {})}
                return {
                    "prompt": str(loaded.get("prompt") or DEFAULT_RIDDLES_PROMPT),
                    "processed_zips": dict(loaded.get("processed_zips") or {}),
                    "pending_move": list(loaded.get("pending_move") or []),
                    "clips": list(loaded.get("clips") or []),
                    "settings": settings,
                }
        except Exception:
            pass
        return default_state

    def _save_state(self) -> None:
        self.queue_file.parent.mkdir(parents=True, exist_ok=True)
        self.queue_file.write_text(
            json.dumps(self._state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _append_log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._logs.append(f"[{ts}] {msg}")
        if len(self._logs) > 250:
            self._logs = self._logs[-250:]

    def get_folder_config(self) -> dict[str, Any]:
        """Zwraca zapisane ścieżki folderu pobierania i docelowego folderu klipów wideo."""
        cfg = load_config(self.config_path)
        cb_cfg = dict(cfg.get("learning_os", {}).get("canva_bulk", {}) or {})
        raw_dl = str(cb_cfg.get("downloads_dir") or "").strip()
        default_downloads = str(Path.home() / "Downloads")
        default_target = str(self.uploads_dir)
        downloads_dir = raw_dl or default_downloads
        target_video_dir = str(cb_cfg.get("target_video_dir") or default_target).strip() or default_target
        auto_watch = bool(cb_cfg.get("auto_watch", True))
        return {
            "downloads_dir": downloads_dir,
            "target_video_dir": target_video_dir,
            "auto_watch": auto_watch,
            "configured": bool(raw_dl),
        }

    def save_folder_config(
        self,
        downloads_dir: str,
        target_video_dir: str,
        auto_watch: bool | None = None,
    ) -> dict[str, Any]:
        """Zapisuje trwale ścieżkę pobierania i docelowy folder wideo w `config.json`."""
        cfg = load_config(self.config_path)
        learning_os = dict(cfg.get("learning_os") or {})
        current = self.get_folder_config()
        clean_dl = str(downloads_dir or "").strip() or current["downloads_dir"]
        clean_target = str(target_video_dir or "").strip() or current["target_video_dir"]
        watch_flag = current["auto_watch"] if auto_watch is None else bool(auto_watch)

        learning_os["canva_bulk"] = {
            "downloads_dir": clean_dl,
            "target_video_dir": clean_target,
            "auto_watch": watch_flag,
        }
        cfg["learning_os"] = learning_os
        save_config(cfg, self.config_path)
        self._append_log(f"Zapisano trwałe ścieżki: Pobieranie='{clean_dl}', Wideo='{clean_target}'.")
        return self.get_state()

    def get_state(self) -> dict[str, Any]:
        """Zwraca pełny stan modułu Canva Bulk Create dla UI i API."""
        clips = self._state.get("clips", [])
        pending_move = self._state.get("pending_move", [])
        folder_cfg = self.get_folder_config()
        ready_statuses = {"Gotowy plik", "Zaplanowano (Gotowy plik)"}
        counts = {
            "total": len(clips),
            "pending_move": len(pending_move),
            "ready": sum(1 for c in clips if c.get("status") in ready_statuses),
            "uploaded": sum(1 for c in clips if c.get("status") == "Wysłano na YouTube"),
            "error": sum(1 for c in clips if c.get("status") == "Błąd"),
        }
        return {
            "template_url": CANVA_BULK_TEMPLATE_URL,
            "default_prompt": DEFAULT_RIDDLES_PROMPT,
            "prompt": self._state.get("prompt", DEFAULT_RIDDLES_PROMPT),
            "folder_config": folder_cfg,
            "pending_move": pending_move,
            "clips": clips,
            "counts": counts,
            "processed_zips_count": len(self._state.get("processed_zips", {})),
            "settings": self._state.get("settings", dict(DEFAULT_YOUTUBE_SETTINGS)),
            "publisher": {
                "state": self._publisher_state,
                "current_clip_id": self._current_clip_id,
                "published_today": self._published_today,
                "logs": list(self._logs),
            },
        }
