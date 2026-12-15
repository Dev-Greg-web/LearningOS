"""
Cel pliku:
    Stałe rozszerzeń obsługiwanych źródeł lokalnych oraz model Pydantic `SourceItem`.

Format danych wejściowych:
    Metadane przetwarzanego pliku lub adresu URL.

Format danych wyjściowych:
    Zwalidowany obiekt `SourceItem` dla kolejki źródeł użytkownika.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import re

from pydantic import BaseModel

SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules", ".pytest_cache"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a"}
TEXT_EXTS = {".txt", ".md", ".rtf"}
SPREADSHEET_EXTS = {".xlsx", ".xls", ".csv"}

URL_REGEX = re.compile(r"https?://[^\s<>()\"'\]]+", flags=re.IGNORECASE)


class SourceItem(BaseModel):
    """Pojedyncze przetworzone źródło lokalne lub link w kolejce użytkownika."""

    id: str
    name: str
    source_type: str
    icon: str
    status: str = "ok"  # ok | error | skipped
    error: str = ""
    char_count: int = 0
    text: str = ""
    file_path: str | None = None
    is_image: bool = False
    enabled: bool = True
