"""
Cel pliku:
    Pakiet generatora napisów: szybki silnik `.ass` (`AssSubtitleGenerator`)
    oraz profesjonalny silnik 1:1 HTML5/CSS Overlay (`ProSubtitleRenderer`)
    wspierający gradienty tekstu, Glow, Tracking, Active Word Pill, własne
    fonty z `assets/fonts/` i krzywe `cubic-bezier`.

Format danych wejściowych:
    - Konfiguracja stylu napisów (`SubtitleStyleConfig`), listy slajdów (`VisualAsset`),
      plików audio (`AudioAsset`), opcjonalne timestampy słów i katalog fontów.

Format danych wyjściowych:
    - Pliki `.ass` lub przezroczysty strumień wideo RGBA `.mov` (`subtitles_overlay.mov`)
      nakładany przez filtr FFmpeg `overlay=0:0`.

Klucze używane z `config.json`:
    - Brak (ustawienia przekazywane per zadanie przez `SubtitleStyleConfig`).
"""

from __future__ import annotations

from engines.subtitles.ass_generator import (
    BUILTIN_SUBTITLE_PRESETS,
    AssSubtitleGenerator,
    SubtitlePresetStore,
    SubtitleStyleConfig,
    hex_to_ass_bgr,
    hex_to_ass_color,
)
from engines.subtitles.pro_renderer import ProSubtitleRenderer

__all__ = [
    "BUILTIN_SUBTITLE_PRESETS",
    "AssSubtitleGenerator",
    "ProSubtitleRenderer",
    "SubtitlePresetStore",
    "SubtitleStyleConfig",
    "hex_to_ass_bgr",
    "hex_to_ass_color",
]
