"""
Cel pliku:
    Inicjalizator pakietu `engines/learning_os/canva_bulk/` eksportujący `CanvaBulkService` i stałe.

Format danych wejściowych:
    Brak.

Format danych wyjściowych:
    Re-eksport symboli Canva Bulk Create.

Klucze używane z `config.json`:
    `learning_os.canva_bulk.*`.
"""

from __future__ import annotations

from engines.learning_os.canva_bulk.constants import (
    CANVA_BULK_TEMPLATE_URL,
    DEFAULT_RIDDLES_PROMPT,
    DEFAULT_YOUTUBE_SETTINGS,
    SUPPORTED_VIDEO_EXTS,
    compute_next_18_00_slot,
)
from engines.learning_os.canva_bulk.service import CanvaBulkService

__all__ = [
    "CANVA_BULK_TEMPLATE_URL",
    "DEFAULT_RIDDLES_PROMPT",
    "DEFAULT_YOUTUBE_SETTINGS",
    "SUPPORTED_VIDEO_EXTS",
    "CanvaBulkService",
    "compute_next_18_00_slot",
]
