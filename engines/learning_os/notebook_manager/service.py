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
