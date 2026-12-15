"""
Cel pliku:
    Lekki serwis neuronowej syntezy mowy angielskiej (`edge-tts`) dla modułu
    Learning -> Fiszki z trwałym cache'em SHA-256 na dysku (`data/tts_cache/`)
    oraz bezpiecznym sygnalizowaniem trybu fallback do `speechSynthesis`.

Format danych wejściowych:
    - Tekst angielski (`text`), identyfikator głosu (`en-GB-SoniaNeural` lub
      `en-US-AndrewNeural`) oraz prędkość odtwarzania (`speed` w zakresie 0.5–1.5).

Format danych wyjściowych:
    - Słownik JSON z `ok`, `cached`, `audio_url` (`/api/learning/tts/cache/<sha256>.mp3`)
      lub `fallback: True` w przypadku błędu sieci / braku `edge-tts`.

Klucze używane z `config.json`:
    - Brak bezpośrednich kluczy; ścieżka `data/tts_cache/` wyznaczana jest przez `PROJECT_ROOT`.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Any

from config_loader import PROJECT_ROOT

TTS_CACHE_DIR: Path = (
    Path("/tmp/learningos/data/tts_cache")
    if os.getenv("VERCEL")
    else PROJECT_ROOT / "data" / "tts_cache"
)
TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_VOICES: dict[str, str] = {
    "uk": "en-GB-SoniaNeural",
    "us": "en-US-AndrewNeural",
    "en-GB-SoniaNeural": "en-GB-SoniaNeural",
    "en-US-AndrewNeural": "en-US-AndrewNeural",
}
DEFAULT_VOICE = "en-GB-SoniaNeural"
CACHE_FILE_RE = re.compile(r"^[a-f0-9]{64}\.mp3$")


def normalize_tts_text(text: str) -> str:
    """Normalizuje tekst wejściowy do spójnego klucza cache i syntezy."""
    cleaned = re.sub(r"\s+", " ", str(text or "").strip())
    return cleaned[:500]


def resolve_tts_voice(voice: str | None) -> str:
    """Mapuje alias lub nazwę głosu na dozwolony głos Microsoft Neural."""
    raw = str(voice or "").strip()
    if raw in ALLOWED_VOICES:
        return ALLOWED_VOICES[raw]
    if raw.lower() in ALLOWED_VOICES:
        return ALLOWED_VOICES[raw.lower()]
    return DEFAULT_VOICE


def clamp_tts_speed(speed: float | None) -> float:
    """Ogranicza prędkość mowy do bezpiecznego zakresu [0.5, 1.5]."""
    try:
        val = float(speed if speed is not None else 1.0)
    except (TypeError, ValueError):
        val = 1.0
    return round(max(0.5, min(1.5, val)), 2)


def speed_to_edge_rate(speed: float) -> str:
    """Konwertuje mnożnik prędkości (np. 0.75) na format `edge-tts` (`-25%`)."""
    pct = int(round((speed - 1.0) * 100))
    return f"+{pct}%" if pct >= 0 else f"{pct}%"


def build_cache_digest(text: str, voice: str, speed: float) -> str:
    """Oblicza skrót SHA-256 dla kombinacji głos:prędkość:tekst."""
    payload = f"{voice}:{speed:.2f}:{text}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


async def synthesize_learning_tts(
    text: str,
    voice: str = DEFAULT_VOICE,
    speed: float = 1.0,
) -> dict[str, Any]:
    """Zwraca URL pliku MP3 z cache SHA-256 lub generuje nowy przez `edge-tts`."""
    normalized = normalize_tts_text(text)
    if not normalized:
        return {"ok": False, "fallback": True, "error": "Pusty tekst TTS."}

    resolved_voice = resolve_tts_voice(voice)
    clamped_speed = clamp_tts_speed(speed)
    digest = build_cache_digest(normalized, resolved_voice, clamped_speed)
    filename = f"{digest}.mp3"
    target_path = TTS_CACHE_DIR / filename

    if target_path.is_file() and target_path.stat().st_size > 256:
        return {
            "ok": True,
            "cached": True,
            "fallback": False,
            "audio_url": f"/api/learning/tts/cache/{filename}",
            "voice": resolved_voice,
            "speed": clamped_speed,
        }

    tmp_path = TTS_CACHE_DIR / f".tmp_{filename}"
    try:
        import edge_tts

        rate_str = speed_to_edge_rate(clamped_speed)
        communicate = edge_tts.Communicate(normalized, voice=resolved_voice, rate=rate_str)
        await communicate.save(str(tmp_path))
        if not tmp_path.is_file() or tmp_path.stat().st_size <= 256:
            raise RuntimeError("Wygenerowany plik MP3 jest pusty.")
        tmp_path.replace(target_path)
        return {
            "ok": True,
            "cached": False,
            "fallback": False,
            "audio_url": f"/api/learning/tts/cache/{filename}",
            "voice": resolved_voice,
            "speed": clamped_speed,
        }
    except Exception as exc:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        return {
            "ok": False,
            "cached": False,
            "fallback": True,
            "error": str(exc),
            "voice": resolved_voice,
            "speed": clamped_speed,
        }
