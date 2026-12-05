"""
Cel pliku:
    Inicjalizator pakietu `engines/composer/` zawierającego moduł montażu wideo FFmpeg.

Format danych wejściowych:
    - Brak bezpośredniego wejścia w pliku inicjalizacyjnym.

Format danych wyjściowych:
    - Eksportuje klasę `FFmpegComposer`.

Klucze używane z `config.json`:
    - Brak bezpośrednich odczytów w tym pliku.
"""

from engines.composer.ffmpeg_composer import FFmpegComposer

__all__ = ["FFmpegComposer"]
