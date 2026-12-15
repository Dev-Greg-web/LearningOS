"""
Cel pliku:
    Silnik syntezy mowy `ElevenLabsAudioEngine` (API ElevenLabs v1 Free Tier: `eleven_flash_v2_5`
    i `eleven_multilingual_v2`) z normalizacją FFmpeg do 48000 Hz Stereo oraz płynnym
    fallbackiem na darmowy Edge Neural po wyczerpaniu limitu kredytów.

Format danych wejściowych:
    Tekst narracji (`text` / `tts_text`), ścieżka docelowa (`output_path`), Voice ID lub nazwa oraz prędkość.

Format danych wyjściowych:
    Obiekt `AudioAsset` ze ścieżką do znormalizowanego pliku audio 48000 Hz Stereo.

Klucze używane z `config.json`:
    `audio.elevenlabs.api_key`, `audio.elevenlabs.model_id`, `audio.elevenlabs.output_format`, `audio.elevenlabs.custom_voices`.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any, Callable

import httpx

from engines.audio.tts_mastering import normalize_polish_tts_text
from engines.base import AudioAsset, BaseAudioEngine

_FEMALE_VOICE_HINTS = ("zofia", "rachel", "bella", "charlotte", "sarah", "natalia", "daria", "maja", "anna", "karolina", "female")
_QUOTA_FALLBACK_MSG = "[ElevenLabs] Darmowy limit 10k wykorzystany — przełączam płynnie na darmowy Edge Neural"


class ElevenLabsAudioEngine(BaseAudioEngine):
    """Opcjonalny silnik TTS oparty o REST API ElevenLabs (Free Tier) z bezpiecznikiem Edge Neural."""

    engine_id = "elevenlabs"
    display_name = "ElevenLabs API (Free Tier)"
    description = "Darmowy plan ElevenLabs TTS (Flash v2.5 / Multilingual v2) z automatycznym fallbackiem na Edge Neural."
    API_BASE_URL = "https://api.elevenlabs.io/v1/text-to-speech"

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        self._quota_exhausted = False

    def _settings(self) -> dict[str, Any]:
        return self.config.get("audio", {}).get("elevenlabs", {})

    def _api_key(self) -> str:
        cfg = self._settings()
        return str(cfg.get("api_key") or os.environ.get("ELEVENLABS_API_KEY") or "").strip()

    @classmethod
    def custom_voices(cls, config: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        raw = (config or {}).get("audio", {}).get("elevenlabs", {}).get("custom_voices", [])
        return [dict(item) for item in raw if isinstance(item, dict) and str(item.get("voice_id") or "").strip()]

    @classmethod
    def resolve_voice_id(cls, voice: str | None, config: dict[str, Any] | None = None) -> str:
        """Rozwiązuje prefiks `elevenlabs:` / `el_` lub nazwę z `custom_voices` na oryginalny Voice ID."""
        candidate = (voice or "").strip()
        for prefix in ("elevenlabs:", "elevenlabs_", "el_"):
            if candidate.lower().startswith(prefix):
                candidate = candidate[len(prefix):].strip()
                break
        voices = cls.custom_voices(config)
        if candidate:
            low = candidate.lower()
            for item in voices:
                vid, vname = str(item.get("voice_id") or "").strip(), str(item.get("name") or "").strip()
                if vid.lower() == low or (vname and vname.lower() == low):
                    return vid
            return candidate
        if voices:
            return str(voices[0]["voice_id"]).strip()
        raise ValueError("Brak Voice ID dla ElevenLabs.")

    @classmethod
    def is_elevenlabs_voice(cls, voice: str | None, config: dict[str, Any] | None = None) -> bool:
        """Sprawdza, czy wskazany identyfikator głosu należy do ElevenLabs."""
        val = (voice or "").strip()
        if not val:
            return False
        low = val.lower()
        if low.startswith(("elevenlabs:", "elevenlabs_", "el_")):
            return True
        for item in cls.custom_voices(config):
            vid = str(item.get("voice_id") or "").strip().lower()
            vname = str(item.get("name") or "").strip().lower()
            if low == vid or (vname and low == vname):
                return True
        return False

    async def check_status(self) -> dict[str, Any]:
        """Zwraca status konfiguracji klucza API i modelu ElevenLabs."""
        api_key = self._api_key()
        model_id = str(self._settings().get("model_id") or "eleven_flash_v2_5")
        if api_key:
            return {"online": True, "label": f"ElevenLabs Free ({model_id})", "details": {"model_id": model_id}}
        return {"online": False, "label": "Brak ElevenLabs API Key (opcjonalny)", "details": {"model_id": model_id}}

    @staticmethod
    def _is_quota_error(status_code: int, body: str) -> bool:
        if status_code in (401, 402, 429):
            return True
        low = (body or "").lower()
        return any(tok in low for tok in ("quota_exceeded", "exceeds your quota", "character_limit"))

    @staticmethod
    def _normalize_ffmpeg(raw_mp3: Path, output_path: Path) -> None:
        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            raise RuntimeError("Brak programu FFmpeg w PATH do normalizacji audio ElevenLabs.")
        is_mp3 = output_path.suffix.lower() == ".mp3"
        cmd = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw_mp3.resolve()), "-vn", "-ar", "48000", "-ac", "2"]
        cmd.extend(["-c:a", "libmp3lame", "-b:a", "192k"] if is_mp3 else ["-c:a", "pcm_s16le"])
        cmd.append(str(output_path.resolve()))
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if res.returncode != 0 or not output_path.exists() or output_path.stat().st_size <= 2048:
            raise RuntimeError(f"Błąd normalizacji FFmpeg dla ElevenLabs: {(res.stderr or res.stdout or '').strip() or res.returncode}")

    @staticmethod
    def _measure_duration(audio_path: Path, text: str, speed: float) -> float:
        if audio_path.suffix.lower() == ".wav":
            try:
                with wave.open(str(audio_path), "rb") as wf:
                    if wf.getframerate() > 0:
                        return max(1.0, round(wf.getnframes() / float(wf.getframerate()), 2))
            except Exception:
                pass
        ffprobe_bin = shutil.which("ffprobe")
        if ffprobe_bin and audio_path.exists():
            try:
                res = subprocess.run([ffprobe_bin, "-v", "quiet", "-print_format", "json", "-show_format", str(audio_path)], capture_output=True, text=True, timeout=10)
                if res.returncode == 0 and res.stdout:
                    dur = float(json.loads(res.stdout).get("format", {}).get("duration", 0))
                    if dur > 0:
                        return max(1.0, round(dur, 2))
            except Exception:
                pass
        words = max(1, len((text or "").split()))
        return max(1.5, round(words / (2.3 * max(0.5, min(2.0, float(speed or 1.0)))), 2))

    async def _fallback_edge_tts(
        self, clean_text: str, output_path: Path, voice: str | None, speed: float, log_cb: Callable[[str], None] | None = None,
    ) -> AudioAsset:
        import edge_tts

        low = (voice or "").lower()
        edge_voice = "pl-PL-ZofiaNeural" if any(h in low for h in _FEMALE_VOICE_HINTS) else "pl-PL-MarekNeural"
        delta = int(round((max(0.5, min(2.0, float(speed or 1.0))) - 1.0) * 100))
        rate = f"+{delta}%" if delta >= 0 else f"{delta}%"
        mp3_path = output_path.with_suffix(".mp3")
        await edge_tts.Communicate(text=clean_text, voice=edge_voice, rate=rate).save(str(mp3_path))
        duration = self._measure_duration(mp3_path, clean_text, speed)
        if log_cb:
            log_cb(f"[Edge-TTS Fallback ({edge_voice})] {mp3_path.name} ({duration:.2f}s).")
        return AudioAsset(slide_id=output_path.stem, audio_path=str(mp3_path), duration_sec=duration, provider_mode="edge-tts-fallback")

    async def synthesize(
        self, text: str, output_path: Path, voice: str | None = None, speed: float = 1.0,
        log_cb: Callable[[str], None] | None = None, tts_text: str | None = None,
    ) -> AudioAsset:
        """Generuje mowę przez API ElevenLabs (`eleven_flash_v2_5` / `eleven_multilingual_v2`) z fallbackiem na Edge Neural."""
        clean_text = normalize_polish_tts_text(tts_text or text)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        if self._quota_exhausted:
            return await self._fallback_edge_tts(clean_text, output_path, voice, speed, log_cb=log_cb)

        api_key = self._api_key()
        if not api_key:
            raise RuntimeError("Brak klucza ElevenLabs API Key w Ustawieniach (audio.elevenlabs.api_key).")

        cfg = self._settings()
        voice_id = self.resolve_voice_id(voice, self.config)
        model_id = str(cfg.get("model_id") or "eleven_flash_v2_5")
        output_format = str(cfg.get("output_format") or "mp3_44100_128")
        raw_mp3 = output_path.with_name(f"{output_path.stem}.el_raw.mp3")
        url = f"{self.API_BASE_URL}/{voice_id}?output_format={output_format}"
        headers = {"xi-api-key": api_key, "Accept": "audio/mpeg", "Content-Type": "application/json"}
        payload = {"text": clean_text, "model_id": model_id, "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}}

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code >= 400:
                if self._is_quota_error(resp.status_code, resp.text):
                    self._quota_exhausted = True
                    if log_cb:
                        log_cb(_QUOTA_FALLBACK_MSG)
                    return await self._fallback_edge_tts(clean_text, output_path, voice, speed, log_cb=log_cb)
                raise RuntimeError(f"ElevenLabs API HTTP {resp.status_code}: {resp.text.strip()[:300]}")
            if len(resp.content) <= 1024:
                raise RuntimeError("ElevenLabs API zwróciło pusty lub uszkodzony strumień audio.")
            raw_mp3.write_bytes(resp.content)
            await asyncio.to_thread(self._normalize_ffmpeg, raw_mp3, output_path)
        finally:
            raw_mp3.unlink(missing_ok=True)

        duration = self._measure_duration(output_path, clean_text, speed)
        if log_cb:
            log_cb(f"[ElevenLabs ({voice_id}, {model_id})] {output_path.name} ({duration:.2f}s).")
        return AudioAsset(slide_id=output_path.stem, audio_path=str(output_path), duration_sec=duration, provider_mode="elevenlabs")
