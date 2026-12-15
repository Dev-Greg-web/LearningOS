"""
Cel pliku:
    Cienka fasada zachowująca 100% kompatybilności wstecznej dla `from pipeline import VideoPipelineManager`.

Format danych wejściowych:
    Parametry konstruktora `VideoPipelineManager`.

Format danych wyjściowych:
    Re-eksport klasy `VideoPipelineManager` z `pipeline_pkg/`.

Klucze używane z `config.json`:
    `paths.*`, `gemini_web.*`, `audio.voicestudio.*`, `visual.*`, `composer.*`.
"""

from __future__ import annotations

from pipeline_pkg.manager import VideoPipelineManager

__all__ = ["VideoPipelineManager"]
