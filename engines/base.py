"""
Cel pliku:
    Definiuje ścisłe kontrakty abstrakcyjne (Strategy/Plugin Pattern) dla silników
    wizualnych (`BaseVisualEngine`) i audio (`BaseAudioEngine`) oraz modele danych
    Pydantic dla schematu `batch.json`, zasobów pośrednich i zadań renderowania.

Format danych wejściowych:
    - Słownik konfiguracyjny z `config.json`, słownik lub URL źródła slajdów,
      parametry formatu (`16:9` / `9:16`) oraz tekst narracji.

Format danych wyjściowych:
    - Zwalidowane obiekty Pydantic: `BatchSpec`, `SlideSpec`, `VisualAsset`,
      `AudioAsset`, `JobState` oraz słowniki metadanych silników.

Klucze używane z `config.json`:
    - Przekazuje pełny słownik konfiguracji do konstruktorów podklas (`visual.*`,
      `audio.*`, `paths.*`).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field

TTS_POLONIZATION_RULES: str = (
    "Zasady obowiązkowe dla pola `tts_text` (wersja fonetyczna pod polskiego lektora AI):\n"
    "- Zapisuj wszystkie daty, lata i liczby słownie z poprawną polską odmianą "
    '(np. "1902 roku" -> "tysiąc dziewięćset drugim roku").\n'
    "- Zapisuj obcojęzyczne nazwy, terminy i skrótowce fonetycznie po polsku "
    '(np. "Riffle Shuffle" -> "rifl szafl", "AI" -> "ej aj", "YouTube" -> "Jutub").\n'
    '- Rozwijaj polskie skróty (np. "np." -> "na przykład", "itd." -> "i tak dalej", "ok." -> "około").\n'
    "- Nie zmieniaj znaczenia ani rytmu zdań, żeby czas trwania audio pasował do `subtitle_text`."
)


class SlideSpec(BaseModel):
    """Pojedynczy slajd w strukturze `batch.json`."""

    id: str = Field(..., description="Unikalny identyfikator slajdu, np. slide_01")
    template: Literal["stat", "bullets", "quote"] = "bullets"
    title: str = ""
    stat_value: str = ""
    stat_label: str = ""
    bullets: list[str] = Field(default_factory=list)
    quote: str = ""
    author: str = ""
    accent_color: str = "#F59E0B"
    narration: str = ""
    subtitle_text: str = ""
    tts_text: str = ""
    flux_prompt: str = ""

    @property
    def resolved_subtitle_text(self) -> str:
        """Zwraca tekst do napisów na ekranie (`subtitle_text` z fallbackiem na `narration`)."""
        return (self.subtitle_text or self.narration or "").strip()

    @property
    def resolved_tts_text(self) -> str:
        """Zwraca tekst fonetyczny do lektora (`tts_text` z fallbackiem na `subtitle_text` i `narration`)."""
        return (self.tts_text or self.subtitle_text or self.narration or "").strip()


class BatchSpec(BaseModel):
    """Pełny wsad `batch.json` przekazywany do silników opartych o JSON."""

    project_title: str = "AI Video Factory Project"
    language: str = "pl"
    slides: list[SlideSpec] = Field(default_factory=list, min_length=1)


class VisualAsset(BaseModel):
    """Wyrenderowany obraz slajdu wraz z przypisaną narracją."""

    slide_id: str
    index: int
    image_path: str
    narration: str = ""
    subtitle_text: str = ""
    tts_text: str = ""
    title: str = ""
    width: int = 1920
    height: int = 1080
    dialogues: list[dict[str, Any]] = Field(default_factory=list)
    focus_box: list[float] | None = None

    def get_subtitle_text(self) -> str:
        """Zwraca wyłącznie tekst napisów na ekranie (z zachowaniem zgodności dla starszego `narration`)."""
        return (self.subtitle_text or self.narration or "").strip()

    def get_tts_text(self) -> str:
        """Zwraca fonetyczny tekst dla lektora TTS (z fallbackiem na `subtitle_text` / `narration` / `title`)."""
        return (self.tts_text or self.subtitle_text or self.narration or self.title or "").strip()


class AudioAsset(BaseModel):
    """Wygenerowany plik lektora dla pojedynczego slajdu."""

    slide_id: str
    audio_path: str
    duration_sec: float
    provider_mode: str = "mock"


class JobState(BaseModel):
    """Stan zadania renderowania transmitowany przez API i SSE."""

    job_id: str
    status: Literal["queued", "running", "completed", "failed"] = "queued"
    stage: str = "Oczekiwanie w kolejce"
    progress: int = 0
    visual_engine: str = "tailwind"
    audio_engine: str = "voicestudio"
    aspect_ratio: Literal["16:9", "9:16"] = "16:9"
    burn_subtitles: bool = True
    music_track: str | None = None
    topics: list[str] = Field(default_factory=list)
    current_topic: str = ""
    completed_topics: int = 0
    total_topics: int = 0
    preview_image_url: str | None = None
    output_filename: str | None = None
    output_url: str | None = None
    output_files: list[dict[str, Any]] = Field(default_factory=list)
    canva_thumbnail_url: str | None = None
    canva_edit_url: str | None = None
    canva_assets: list[dict[str, Any]] = Field(default_factory=list)
    error: str | None = None
    logs: list[str] = Field(default_factory=list)


class BaseVisualEngine(ABC):
    """Abstrakcyjna klasa bazowa dla wszystkich silników generujących slajdy PNG."""

    engine_id: str = ""
    display_name: str = ""
    description: str = ""
    input_type: Literal["batch_json", "url"] = "batch_json"
    supports_status_check: bool = False
    ui_fields: list[dict[str, Any]] = []

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    @abstractmethod
    async def render_slides(
        self,
        source: dict[str, Any] | str,
        output_dir: Path,
        aspect_ratio: str = "16:9",
        log_cb: Callable[[str], None] | None = None,
    ) -> list[VisualAsset]:
        """Generuje pliki PNG dla kolejnych slajdów i zwraca listę `VisualAsset`."""

    async def check_status(self) -> dict[str, Any]:
        """Zwraca bieżący status dostępności silnika dla interfejsu webowego."""
        return {"online": True, "label": "Gotowy", "details": {}}

    @classmethod
    def get_metadata(cls) -> dict[str, Any]:
        """Zwraca metadane silnika wykorzystywane przez frontend."""
        return {
            "engine_id": cls.engine_id,
            "display_name": cls.display_name,
            "description": cls.description,
            "input_type": cls.input_type,
            "supports_status_check": cls.supports_status_check,
            "ui_fields": cls.ui_fields,
        }


class BaseAudioEngine(ABC):
    """Abstrakcyjna klasa bazowa dla wszystkich silników syntezy mowy (TTS)."""

    engine_id: str = ""
    display_name: str = ""
    description: str = ""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    @abstractmethod
    async def synthesize(
        self,
        text: str,
        output_path: Path,
        voice: str | None = None,
        speed: float = 1.0,
        log_cb: Callable[[str], None] | None = None,
    ) -> AudioAsset:
        """Syntezuje plik audio WAV dla podanego tekstu narracji."""

    async def check_status(self) -> dict[str, Any]:
        """Zwraca stan połączenia z backendem TTS."""
        return {"online": True, "label": "Gotowy", "details": {}}

    @classmethod
    def get_metadata(cls) -> dict[str, Any]:
        """Zwraca metadane silnika audio."""
        return {
            "engine_id": cls.engine_id,
            "display_name": cls.display_name,
            "description": cls.description,
        }


def resolve_dimensions(aspect_ratio: str) -> tuple[int, int]:
    """Mapuje proporcje obrazu (`16:9` lub `9:16`) na wymiary pikselowe."""
    if aspect_ratio == "9:16":
        return (1080, 1920)
    return (1920, 1080)
