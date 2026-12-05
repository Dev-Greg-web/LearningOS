"""
Cel pliku:
    Wspólne reguły wyliczania czasu nakładania się przejść (`overlap`) między
    kolejnymi slajdami w celu precyzyjnej synchronizacji FFmpeg `xfade`,
    ścieżki audio oraz napisów `.srt` / `.ass`.

Format danych wejściowych:
    - `config` (`dict | None`): konfiguracja przejść (`enabled`, `default_type`, `duration`, `pairs`).
    - `pair_index` (`int`): indeks pary slajdów (`i -> i+1`).
    - `fps` (`int`): docelowa liczba klatek na sekundę.

Format danych wyjściowych:
    - Czas nakładania w sekundach (`float`, `0.0` dla `none`, `0.2–1.0` dla przejść).

Klucze używane z `config.json`:
    - Brak (konfiguracja przekazywana dynamicznie z projektu lub Slide Deck v2.0).
"""

from __future__ import annotations

from typing import Any


def transition_overlap(config: dict[str, Any] | None, pair_index: int, fps: int = 30) -> float:
    """Zwraca czas nakładania przejścia w sekundach dla wskazanej pary slajdów."""
    if not config or config.get("enabled") is False:
        return 0.0
    pairs = config.get("pairs") if isinstance(config.get("pairs"), dict) else {}
    pair = pairs.get(str(pair_index), pairs.get(pair_index, {})) or {}
    kind = str(pair.get("type") or config.get("default_type") or "cross_dissolve")
    if kind == "default":
        kind = str(config.get("default_type") or "cross_dissolve")
    if kind == "none":
        return 0.0
    try:
        duration = float(pair.get("duration", config.get("duration", 0.4)))
    except (TypeError, ValueError):
        duration = 0.4
    return max(0.2, min(1.0, duration))
