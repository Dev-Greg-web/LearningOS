"""
Cel pliku:
    Cienka fasada kompatybilności wstecznej re-eksportująca `ComicProcessor` oraz helpery
    z podpakietu `engines.learning_os.notebook_manager.comic`.

Format danych wejściowych:
    Zgodny z `ComicProcessor.process_comic`.

Format danych wyjściowych:
    Zgodny z `ComicProcessor.process_comic`.

Klucze używane z `config.json`:
    Brak.
"""

from engines.learning_os.notebook_manager.comic import (
    DEFAULT_COMIC_CAST,
    ComicProcessor,
    classify_bubble_role,
    detect_panels_opencv,
    normalize_comic_tts_text,
)

__all__ = [
    "ComicProcessor",
    "DEFAULT_COMIC_CAST",
    "normalize_comic_tts_text",
    "detect_panels_opencv",
    "classify_bubble_role",
]