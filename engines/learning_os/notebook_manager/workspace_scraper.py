"""
Cel pliku:
    Otwieranie i scrapowanie obszaru roboczego notatnika NotebookLM (źródła, artefakty Studio, tworzenie z tematu/źródeł).

Format danych wejściowych:
    Adres URL notatnika, temat lub lista źródeł lokalnych / linków.

Format danych wyjściowych:
    Zsynchronizowany stan cache notatnika z listą źródeł i artefaktów.

Klucze używane z `config.json`:
    `visual.notebooklm.profile_dir`, `visual.notebooklm.timeout_ms`.
"""

from __future__ import annotations

from .workspace_scrape import WorkspaceScrapeMixin
from .workspace_actions import WorkspaceActionsMixin
from .workspace_actions import *

class NotebookWorkspaceScraperMixin(WorkspaceScrapeMixin, WorkspaceActionsMixin):
    """Obsługa obszaru roboczego NotebookLM."""
    pass
