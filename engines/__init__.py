"""
Cel pliku:
    Inicjalizator pakietu `engines` udostępniający klasy bazowe oraz rejestr silników
    dla reszty aplikacji.

Format danych wejściowych:
    - Brak bezpośredniego wejścia; pakiet importuje kontrakty i rejestrator.

Format danych wyjściowych:
    - Eksportuje `BaseVisualEngine`, `BaseAudioEngine`, `EngineRegistry`,
      `VisualAsset`, `AudioAsset`, `BatchSpec`, `SlideSpec`.

Klucze używane z `config.json`:
    - Brak bezpośrednich odczytów `config.json` w tym pliku inicjalizacyjnym.
"""

from engines.base import AudioAsset, BaseAudioEngine, BaseVisualEngine, BatchSpec, SlideSpec, VisualAsset
from engines.engine_registry import EngineRegistry

__all__ = [
    "AudioAsset",
    "BaseAudioEngine",
    "BaseVisualEngine",
    "BatchSpec",
    "EngineRegistry",
    "SlideSpec",
    "VisualAsset",
]
