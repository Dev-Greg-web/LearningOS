"""
Cel pliku:
    Stałe szablonu Canva Bulk Create, domyślne ustawienia YouTube oraz kalkulator slotów publikacji 18:00.

Format danych wejściowych:
    Zbiór zajętych dat publikacji i opcjonalny czas bieżący.

Format danych wyjściowych:
    Stałe konfiguracji i najbliższy wolny termin `datetime` na godzinę 18:00.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

CANVA_BULK_TEMPLATE_URL = "https://www.canva.com/design/DAHczVCpzf8/P_k8y6MlCldDpbbu_nGhJQ/edit"
DEFAULT_RIDDLES_PROMPT = (
    "Daj mi trzydzieści zagadek i odpowiedzi w tabeli. "
    "Dodaj zmieszaną albo pytającą emotkę na końcu pytań i dodawaj emotki do odpowiedzi, gdzie jest to możliwe."
)

SUPPORTED_VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv"}

DEFAULT_YOUTUBE_SETTINGS: dict[str, Any] = {
    "title_template": "Zagadka #{index} 🤔 Sprawdź czy zgadniesz! #shorts",
    "description_template": "Codzienna zagadka #{index} ({filename})!\n\nZaplanowano na: {scheduled_at}\n\n#zagadka #shorts #learningos",
    "tags": "zagadka,shorts,quiz,ciekawostki",
    "privacy": "unlisted",
    "interval_seconds": 60,
    "daily_limit": 30,
    "upload_mode": "youtube_studio_bot",
}


def _natural_sort_key(text: str) -> list[Any]:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]


def compute_next_18_00_slot(existing_dates: set[date], now: datetime | None = None) -> datetime:
    """
    Wyznacza najbliższy wolny termin publikacji na godzinę 18:00:
    - Jeśli dziś jest przed 18:00 i na dziś nie ma jeszcze zaplanowanego filmu -> dziś 18:00.
    - Jeśli dziś jest po 18:00 (lub o/po 18:00) albo dzisiejszy slot 18:00 jest już zajęty
      -> szuka najbliższego kolejnego dnia bez zaplanowanego filmu i zwraca 18:00 tego dnia.
    """
    ref = now or datetime.now()
    today = ref.date()
    if ref.hour < 18 and today not in existing_dates:
        return datetime(today.year, today.month, today.day, 18, 0, 0)

    candidate = today + timedelta(days=1)
    while candidate in existing_dates:
        candidate += timedelta(days=1)
    return datetime(candidate.year, candidate.month, candidate.day, 18, 0, 0)
