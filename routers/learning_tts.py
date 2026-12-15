"""
Cel pliku:
    Router FastAPI obsługujący neuronową wymowę angielską (`edge-tts` + cache SHA-256)
    oraz serwowanie zapisanych plików MP3 dla modułu Learning -> Fiszki.

Format danych wejściowych:
    - Żądania `POST /api/learning/tts` z JSON `{ text, voice, speed }`
      oraz `GET /api/learning/tts/cache/{filename}`.

Format danych wyjściowych:
    - JSON z adresem `audio_url` lub flagą `fallback: true`, oraz strumień `audio/mpeg`.

Klucze używane z `config.json`:
    - Brak bezpośrednich kluczy; korzysta z `engines.learning_os.learning_tts`.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from engines.learning_os.learning_tts import (
    CACHE_FILE_RE,
    DEFAULT_VOICE,
    TTS_CACHE_DIR,
    synthesize_learning_tts,
)

router = APIRouter(tags=["learning-tts"])


class LearningTtsRequest(BaseModel):
    text: str
    voice: str = DEFAULT_VOICE
    speed: float = 1.0


@router.post("/api/learning/tts")
async def generate_learning_tts(req: LearningTtsRequest) -> dict:
    """Generuje lub zwraca z cache plik MP3 dla angielskiej wymowy w Fiszkach."""
    return await synthesize_learning_tts(req.text, voice=req.voice, speed=req.speed)


@router.get("/api/learning/tts/cache/{filename}")
def get_cached_learning_tts(filename: str) -> FileResponse:
    """Serwuje zcache'owany plik MP3 z nagłówkiem trwałego cache przeglądarki."""
    if not CACHE_FILE_RE.match(filename):
        raise HTTPException(status_code=400, detail="Nieprawidłowa nazwa pliku cache TTS.")
    target = TTS_CACHE_DIR / filename
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Brak pliku audio w cache.")
    return FileResponse(
        path=str(target),
        media_type="audio/mpeg",
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )
