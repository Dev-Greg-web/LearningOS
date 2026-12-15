"""
Cel pliku:
    Cienka fasada zachowująca kompatybilność wsteczną dla `engines.learning_os.canva_bulk_service`.

Format danych wejściowych:
    Katalog bazowy projektu i konfiguracja folderów Canva Bulk Create.

Format danych wyjściowych:
    Re-eksport `CanvaBulkService`, `compute_next_18_00_slot` oraz stałych.

Klucze używane z `config.json`:
    `learning_os.canva_bulk.*`, `gemini_web.cdp_url`.
"""

from __future__ import annotations

from engines.learning_os.canva_bulk import (
    CANVA_BULK_TEMPLATE_URL,
    DEFAULT_RIDDLES_PROMPT,
    DEFAULT_YOUTUBE_SETTINGS,
    SUPPORTED_VIDEO_EXTS,
    CanvaBulkService,
    compute_next_18_00_slot,
)

__all__ = [
    "CANVA_BULK_TEMPLATE_URL",
    "DEFAULT_RIDDLES_PROMPT",
    "DEFAULT_YOUTUBE_SETTINGS",
    "SUPPORTED_VIDEO_EXTS",
    "CanvaBulkService",
    "compute_next_18_00_slot",
]
