"""
Cel pliku:
    Pakiet silnika wizualnego NotebookLM (`NotebookLMVisualEngine` + helper `close_open_dropdowns`).

Format danych wejściowych:
    Konfiguracja `visual.notebooklm.*`.

Format danych wyjściowych:
    Re-eksport `NotebookLMVisualEngine` i `close_open_dropdowns`.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

from engines.visual.notebooklm.engine import NotebookLMVisualEngine
from engines.visual.notebooklm.studio_automation import close_open_dropdowns

__all__ = ["NotebookLMVisualEngine", "close_open_dropdowns"]
