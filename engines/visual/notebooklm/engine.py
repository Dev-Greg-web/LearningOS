"""Cel pliku:
    Fasada silnika wizualnego NotebookLM.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

from .notebooklm_engine_core import NotebookLMVisualEngine


__all__ = ["NotebookLMVisualEngine"]
