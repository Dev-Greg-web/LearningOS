"""Cel pliku:
    Fasada obslugi Studio.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

from .studio_state import StudioStateMixin
from .studio_controls import StudioControlsMixin, close_open_dropdowns

class NotebookLMStudioMixin(StudioStateMixin, StudioControlsMixin):
    """Obsluga panelu Studio."""
    pass
