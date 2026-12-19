"""Cel pliku:
    Fasada modali Studio.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

from .studio_dialogs import StudioDialogsMixin
from .studio_generation import StudioGenerationMixin

class NotebookLMStudioModalsMixin(StudioDialogsMixin, StudioGenerationMixin):
    """Automatyzacja modali NotebookLM."""
    pass
