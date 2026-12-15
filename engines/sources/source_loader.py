"""
Cel pliku:
    Cienka fasada zachowująca kompatybilność wsteczną dla `engines.sources.source_loader`.

Format danych wejściowych:
    Ścieżki plików, foldery i adresy URL przekazywane do `SourceLoader`.

Format danych wyjściowych:
    Re-eksport `SourceLoader`, `SourceItem` oraz stałych rozszerzeń.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from engines.sources.loader_pkg import (
    AUDIO_EXTS,
    IMAGE_EXTS,
    SKIP_DIRS,
    SPREADSHEET_EXTS,
    TEXT_EXTS,
    URL_REGEX,
    SourceItem,
    SourceLoader,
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
