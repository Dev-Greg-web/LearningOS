"""Cel pliku:
    Fasada ekstraktorow NotebookLM.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

from .extractors_pdf import ExtractorsPdfMixin
from .extractors_export import ExtractorsExportMixin
from .extractors_narration import ExtractorsNarrationMixin

class NotebookLMExtractorsMixin(ExtractorsPdfMixin, ExtractorsExportMixin, ExtractorsNarrationMixin):
    """Ekstrakcja PDF i narracji."""
    pass
