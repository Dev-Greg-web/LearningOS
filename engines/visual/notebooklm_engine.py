"""
Cel pliku:
    Cienka fasada kompatybilności wstecznej dla silnika NotebookLM (`engines.visual.notebooklm`).

Format danych wejściowych:
    Importy z `main`, `routers`, `pipeline` i `EngineRegistry`.

Format danych wyjściowych:
    Re-eksport `NotebookLMVisualEngine` oraz `close_open_dropdowns`.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

from engines.visual.notebooklm.engine import NotebookLMVisualEngine
from engines.visual.notebooklm.studio_automation import close_open_dropdowns

__all__ = ["NotebookLMVisualEngine", "close_open_dropdowns"]
