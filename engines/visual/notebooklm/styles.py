"""Cel pliku:
    Fasada stylow i promptow NotebookLM.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

from .styles_visual_a import VISUAL_STYLES as _STYLES_A
from .styles_visual_b import VISUAL_STYLES as _STYLES_B

from .styles_prompts import StylesPromptsMixin


class NotebookLMStylesMixin(StylesPromptsMixin):
    """Definicje stylów i promptów NotebookLM."""
    NLM_SLIDE_STYLES: list[dict[str, str]] = _STYLES_A + _STYLES_B
