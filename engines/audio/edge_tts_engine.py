"""
Cel pliku:
    Dedykowany silnik syntezy mowy `EdgeNeuralAudioEngine` (Microsoft Edge Neural TTS — Marek / Zofia).

Format danych wejściowych:
    `text`, `output_path`, opcjonalny `voice` (`pl-PL-MarekNeural` lub `pl-PL-ZofiaNeural`) i `speed`.

Format danych wyjściowych:
    Obiekt `AudioAsset` ze ścieżką pliku MP3 i zmierzonym czasem trwania.

Klucze używane z `config.json`:
    `audio.edge_tts.*` (opcjonalnie).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from engines.audio.tts_mastering import PRONUNCIATION_MAP, normalize_polish_tts_text  # noqa: F401
from engines.audio.voicestudio_engine import VoiceStudioAudioEngine
from engines.base import AudioAsset, BaseAudioEngine


class EdgeNeuralAudioEngine(BaseAudioEngine):
    """Naturalny, bezpłatny lektor neuralny Microsoft Edge (Marek / Zofia)."""

    engine_id = "edge_tts"
    display_name = "Edge Neural TTS (Marek / Zofia — Naturalny)"
    description = "Studyjny, naturalny polski głos neuralny bez zacięć (MarekNeural / ZofiaNeural)."

    DEFAULT_VOICE = "pl-PL-MarekNeural"

    @staticmethod
    def _resolve_voice(voice: str | None) -> str:
        val = (voice or "").strip()
        if val.startswith("pl-PL-"):
            return val
        if "zofia" in val.lower() or "female" in val.lower() or "kobieta" in val.lower():
            return "pl-PL-ZofiaNeural"
        return "pl-PL-MarekNeural"

    @staticmethod
    def _format_rate(speed: float) -> str:
        safe_speed = max(0.5, min(2.0, float(speed or 1.0)))
        delta_pct = int(round((safe_speed - 1.0) * 100))
        return f"+{delta_pct}%" if delta_pct >= 0 else f"{delta_pct}%"

    async def check_status(self) -> dict[str, Any]:
        try:
            import edge_tts  # noqa: F401
            return {
                "online": True,
                "label": "Edge Neural TTS (Marek / Zofia) gotowy",
                "details": {"voices": ["pl-PL-MarekNeural", "pl-PL-ZofiaNeural"]},
            }
        except ImportError:
            return {
                "online": False,
                "label": "Brak pakietu edge-tts (uruchom: pip install edge-tts)",
                "details": {},
            }

    async def synthesize(
        self,
        text: str,
        output_path: Path,
        voice: str | None = None,
        speed: float = 1.0,
        log_cb: Callable[[str], None] | None = None,
        tts_text: str | None = None,
    ) -> AudioAsset:
        import edge_tts

        clean_text = normalize_polish_tts_text(tts_text or text)
        target_voice = self._resolve_voice(voice)
        rate = self._format_rate(speed)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        mp3_path = output_path.with_suffix(".mp3")

        communicate = edge_tts.Communicate(text=clean_text, voice=target_voice, rate=rate)
        await communicate.save(str(mp3_path))

        if not mp3_path.exists() or mp3_path.stat().st_size <= 2048:
            raise RuntimeError(f"Plik audio Edge-TTS ({mp3_path.name}) jest pusty lub uszkodzony.")

        duration = VoiceStudioAudioEngine.measure_audio_duration(mp3_path, clean_text, speed)
        if log_cb:
            log_cb(
                f"[Edge Neural ({target_voice})] Lektor dla {output_path.stem} -> {mp3_path.name} "
                f"({mp3_path.stat().st_size} B, {duration:.2f}s)."
            )
        return AudioAsset(
            slide_id=output_path.stem,
            audio_path=str(mp3_path),
            duration_sec=duration,
            provider_mode="edge-tts",
        )