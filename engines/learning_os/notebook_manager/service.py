"""
Cel pliku:
    Główny serwis `NotebookManagerService` łączący cache, Chat Bridge, Studio Runner, Mapę Myśli v2 i 1-Click Pipelines.

Format danych wejściowych:
    `base_dir`, opcjonalna konfiguracja `config.json`.

Format danych wyjściowych:
    Instancja serwisu gotowa dla routerów FastAPI.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from config_loader import load_config
from engines.learning_os.notebook_manager.cache_store import NotebookCacheStoreMixin
from engines.learning_os.notebook_manager.chat_bridge import NotebookChatBridgeMixin
from engines.learning_os.notebook_manager.custom_generators import NotebookCustomGeneratorsMixin
from engines.learning_os.notebook_manager.mindmap_v2 import NotebookMindMapV2Mixin
from engines.learning_os.notebook_manager.infographic_magic import NotebookInfographicMagicMixin
from engines.learning_os.notebook_manager.pipelines import NotebookPipelinesMixin
from engines.learning_os.notebook_manager.studio_dialogs import NotebookStudioDialogsMixin
from engines.learning_os.notebook_manager.studio_runner import NotebookStudioRunnerMixin
from engines.learning_os.notebook_manager.workspace_scraper import NotebookWorkspaceScraperMixin
from engines.visual.notebooklm_engine import NotebookLMVisualEngine


class NotebookManagerService(
    NotebookCacheStoreMixin,
    NotebookWorkspaceScraperMixin,
    NotebookChatBridgeMixin,
    NotebookCustomGeneratorsMixin,
    NotebookMindMapV2Mixin,
    NotebookStudioDialogsMixin,
    NotebookStudioRunnerMixin,
    NotebookPipelinesMixin,
    NotebookInfographicMagicMixin,
):
    """Zarządza notatnikami NotebookLM, zadaniami Studio, Mapą Myśli v2 i mostami Learning OS."""

    def __init__(self, base_dir: Path, config: dict[str, Any] | None = None) -> None:
        self.base_dir = Path(base_dir)
        self.config_path = self.base_dir / "config.json"
        paths = (config or {}).get("paths", {})
        temp_dir = Path(paths.get("temp_dir", "temp"))
        if not temp_dir.is_absolute():
            temp_dir = self.base_dir / temp_dir
        data_dir = Path(paths.get("data_dir", "data"))
        if not data_dir.is_absolute():
            data_dir = self.base_dir / data_dir
        self.data_dir = data_dir
        self.cache_dir = temp_dir / "notebook_manager_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.media_dir = temp_dir / "notebook_manager_media"
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self._config = config
        self._studio_tasks: dict[str, dict[str, Any]] = {}

    def _get_config(self) -> dict[str, Any]:
        return load_config(self.config_path) if self.config_path.exists() else (self._config or {})

    def _nlm_engine(self) -> NotebookLMVisualEngine:
        return NotebookLMVisualEngine(self._get_config())

    async def chat(self, notebook_url: str, prompt: str, mode_chip: str | None = None) -> dict[str, Any]:
        """Obsługuje czat wywoływany przez lokalnego workera."""
        return await self.send_chat_message(notebook_url, prompt, mode_chip=mode_chip)

    async def ensure_nm_playable_media(self, notebook_url: str, artifact_id: str, kind: str) -> dict[str, Any]:
        """Sprawdza wynik lokalnej syntezy przed zgłoszeniem sukcesu."""
        state = await self.ensure_custom_media(notebook_url, artifact_id)
        art = next((a for a in state.get("artifacts", []) if a.get("id") == artifact_id), {})
        url = str(art.get("media_url") or "")
        expected = (".mp4",) if kind == "video_overview" else (".wav", ".mp3", ".m4a")
        filename = url.rsplit("/", 1)[-1]
        if not url or not filename.lower().endswith(expected) or not (self.media_dir / filename).is_file():
            raise RuntimeError("Nie utworzono pliku " + ("MP4." if kind == "video_overview" else "audio.") +
                               " Sprawdź dostępność syntezy mowy i FFmpeg.")
        return state

    async def generate_studio_artifact(
        self, notebook_url: str, artifact_type: str, mode: str = "notebooklm",
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Czeka na wynik Studio w procesie lokalnego workera."""
        task = self.start_studio_generation(notebook_url, artifact_type, mode=mode, options=options)
        if task.get("mode") == "custom" and artifact_type in ("audio_overview", "video_overview"):
            artifacts = (task.get("state") or {}).get("artifacts") or []
            if artifacts:
                task["state"] = await self.ensure_nm_playable_media(notebook_url, artifacts[0]["id"], artifact_type)
        while task.get("status") not in ("completed", "failed"):
            await asyncio.sleep(1)
            task = self.get_studio_task(task["task_id"])
        if task["status"] == "failed":
            raise RuntimeError(task.get("message") or "Generowanie Studio nie powiodło się.")
        return task
