"""
Cel pliku:
    Pakiet modułów ładowania i ekstrakcji treści z lokalnych źródeł użytkownika
    (dokumenty, arkusze, prezentacje, obrazy, audio oraz linki YouTube / WWW).

Format danych wejściowych:
    - Ścieżki plików, foldery lokalne lub listy URL przekazywane do `SourceLoader`.

Format danych wyjściowych:
    - Ustrukturyzowane obiekty `SourceItem` oraz połączony kontekst tekstowy gotowy
      do wstrzyknięcia w prompt generatora scenariusza LLM lub do NotebookLM.

Klucze używane z `config.json`:
    - Brak bezpośrednich kluczy konfiguracyjnych (moduł pomocniczy bezstanowy).
"""

from __future__ import annotations

from engines.sources.source_loader import SourceItem, SourceLoader

__all__ = ["SourceItem", "SourceLoader"]
