"""Cel pliku:
    Fasada sesji NotebookLM.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

from .browser_usage import BrowserUsageMixin, async_playwright
from .browser_notebooks import BrowserNotebooksMixin
from .browser_brief import BrowserBriefMixin

class NotebookLMBrowserMixin(BrowserUsageMixin, BrowserNotebooksMixin, BrowserBriefMixin):
    """Zarzadzanie profilem Playwright, limitami uzycia i czatem NotebookLM."""
    pass
