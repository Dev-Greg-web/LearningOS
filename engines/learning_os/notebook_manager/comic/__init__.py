"""
Cel pliku:
    Re-eksport głównych klas i funkcji podpakietu przetwarzania komiksów (`comic`).

Format danych wejściowych:
    Brak (moduł eksportujący).

Format danych wyjściowych:
    Eksport `ComicProcessor`, `DEFAULT_COMIC_CAST`, `normalize_comic_tts_text`, `detect_panels_opencv`, `classify_bubble_role`.

Klucze używane z `config.json`:
    Brak.
"""

from engines.learning_os.notebook_manager.comic.panel_vision import classify_bubble_role, detect_panels_opencv
from engines.learning_os.notebook_manager.comic.processor import DEFAULT_COMIC_CAST, ComicProcessor
from engines.learning_os.notebook_manager.comic.text_ocr import normalize_comic_tts_text

__all__ = [
    "ComicProcessor",
    "DEFAULT_COMIC_CAST",
    "normalize_comic_tts_text",
    "detect_panels_opencv",
    "classify_bubble_role",
]