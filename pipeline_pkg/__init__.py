"""
Cel pliku:
    Inicjalizator pakietu `pipeline_pkg/` eksportujący `VideoPipelineManager`.

Format danych wejściowych:
    Brak.

Format danych wyjściowych:
    Re-eksport `VideoPipelineManager`.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from pipeline_pkg.manager import VideoPipelineManager

__all__ = ["VideoPipelineManager"]
