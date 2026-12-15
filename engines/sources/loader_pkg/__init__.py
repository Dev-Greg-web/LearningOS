"""
Cel pliku:
    Inicjalizator pakietu `engines/sources/loader_pkg/` eksportujący `SourceLoader`, `SourceItem` i stałe.

Format danych wejściowych:
    Brak.

Format danych wyjściowych:
    Re-eksport symboli ładowania źródeł lokalnych.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from engines.sources.loader_pkg.loader import SourceLoader
from engines.sources.loader_pkg.models import (
    AUDIO_EXTS,
    IMAGE_EXTS,
    SKIP_DIRS,
    SPREADSHEET_EXTS,
    TEXT_EXTS,
    URL_REGEX,
    SourceItem,
)

__all__ = [
    "AUDIO_EXTS",
    "IMAGE_EXTS",
    "SKIP_DIRS",
    "SPREADSHEET_EXTS",
    "TEXT_EXTS",
    "URL_REGEX",
    "SourceItem",
    "SourceLoader",
]
