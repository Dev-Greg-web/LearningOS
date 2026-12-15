"""
Cel pliku:
    Silnik syntezy mowy `VoiceStudioAudioEngine` (CLI `voicestudio speak` + fallback `edge-tts`).

Format danych wejściowych:
    `text`, `output_path`, opcjonalny `voice` i `speed`.

Format danych wyjściowych:
    Obiekt `AudioAsset` ze ścieżką pliku audio i zmierzonym czasem trwania.

Klucze używane z `config.json`:
    `audio.voicestudio.*`.
"""

from __future__ import annotations

import json

import asyncio
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any, Callable

from engines.audio.elevenlabs_engine import ElevenLabsAudioEngine
from engines.audio.tts_mastering import master_voice_ffmpeg, normalize_polish_tts_text
from engines.audio.voicestudio_parsers import (  # noqa: F401
    DEFAULT_POLISH_VOICE_ID,
    FALLBACK_VOICESTUDIO_VOICES,
    parse_voices_cli_text,
    parse_voices_json_payload,
    resolve_voicestudio_voice_id,
)
from engines.base import AudioAsset, BaseAudioEngine

class VoiceStudioAudioEngine(BaseAudioEngine):
    """Silnik TTS oparty o oficjalne CLI `voicestudio` z awaryjnym fallbackiem `edge-tts`."""

    engine_id = "voicestudio"
    display_name = "VoiceStudio CLI / Edge-TTS"
    description = "Lokalny lektor VoiceStudio CLI (`voicestudio speak`) z awaryjnym fallbackiem `edge-tts` (pl-PL-MarekNeural)."

    DEFAULT_EDGE_VOICE = "pl-PL-MarekNeural"

    def __init__(self, config: dict[str, Any]) -> None:
        super().__init__(config)
        self._cached_cli_voice: str | None = None
        self._cached_voices_list: list[dict[str, str]] | None = None
        self._elevenlabs_engine: ElevenLabsAudioEngine | None = None

    def _settings(self) -> dict[str, Any]:
        return self.config.get("audio", {}).get("voicestudio", {})


    @staticmethod
    def parse_voices_json(raw_json: str) -> list[dict[str, Any]]:
        """Parsuje wyjście JSON z `voicestudio voices list --json`."""
        return parse_voices_json_payload(raw_json)

    async def check_status(self) -> dict[str, Any]:
        """Sprawdza dostępność CLI `voicestudio` oraz status lokalnego backendu VoiceStudio."""
        cfg = self._settings()
        cli_cmd = str(cfg.get("cli_command", "voicestudio"))
        if shutil.which(cli_cmd):
            try:
                res = await asyncio.to_thread(
                    subprocess.run, [cli_cmd, "status"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
                )
                status_text = (res.stdout or res.stderr or "").strip()
                if res.returncode == 0:
                    return {"online": True, "label": f"VoiceStudio CLI ({status_text or 'online'})", "details": {"mode": "cli", "cli_command": cli_cmd}}
                return {"online": True, "label": f"VoiceStudio offline ({status_text or f'kod {res.returncode}'}) — fallback Edge-TTS", "details": {"mode": "edge-tts", "cli_status": status_text}}
            except Exception as exc:
                return {"online": True, "label": f"VoiceStudio CLI błąd ({exc}) — fallback Edge-TTS", "details": {"mode": "edge-tts"}}
        return {"online": True, "label": f"Edge-TTS ({self.DEFAULT_EDGE_VOICE}) gotowy (brak CLI '{cli_cmd}')", "details": {"mode": "edge-tts", "voice": self.DEFAULT_EDGE_VOICE}}

    @classmethod
    def parse_voices_cli_output(cls, raw_output: str) -> list[dict[str, str]]:
        """Parsuje wyjście `voicestudio voices list` (TSV/tekst lub JSON) do {id, name, language, kind}."""
        return parse_voices_cli_text(raw_output)

    @classmethod
    async def fetch_voicestudio_voices(
        cls,
        cli_cmd: str = "voicestudio",
        timeout_sec: int = 90,
        retry_on_startup: bool = False,
    ) -> tuple[list[dict[str, str]], str, str | None]:
        """Pobiera listę głosów z `voicestudio voices list`; w razie błędu zwraca bezpieczny fallback ID."""
        if not shutil.which(cli_cmd):
            return [dict(v) for v in FALLBACK_VOICESTUDIO_VOICES], "fallback", f"Brak polecenia '{cli_cmd}' w PATH."

        attempts = 2 if retry_on_startup else 1
        last_err: str | None = None
        for attempt in range(attempts):
            for cmd in (
                [cli_cmd, "voices", "list"],
                [cli_cmd, "voices", "list", "--json", "--timeout", "90"],
            ):
                try:
                    res = await asyncio.to_thread(
                        subprocess.run,
                        cmd,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=max(2, int(timeout_sec)) + 1,
                    )
                    if res.returncode == 0:
                        parsed = cls.parse_voices_cli_output(res.stdout or "")
                        if parsed:
                            return parsed, "cli", None
                        last_err = "Polecenie `voicestudio voices list` zwróciło pustą listę."
                    else:
                        last_err = (res.stderr or res.stdout or "").strip() or f"kod wyjścia {res.returncode}"
                except Exception as exc:
                    last_err = str(exc)

            if attempt == 0 and retry_on_startup:
                await asyncio.sleep(3)

        return [dict(v) for v in FALLBACK_VOICESTUDIO_VOICES], "fallback", last_err

    async def _resolve_cli_voice(
        self,
        cli_cmd: str,
        requested_voice: str | None,
        log_cb: Callable[[str], None] | None = None,
    ) -> str:
        """Rozwiązuje nazwę/ID na aktywne 8-znakowe ID VoiceStudio z cache lub `voicestudio voices list`."""
        if not shutil.which(cli_cmd):
            raise FileNotFoundError(f"Brak polecenia '{cli_cmd}' w PATH.")

        if self._cached_voices_list is None:
            voices, source, err = await self.fetch_voicestudio_voices(cli_cmd=cli_cmd, timeout_sec=5, retry_on_startup=False)
            self._cached_voices_list = voices
            if source == "fallback" and err:
                self._log(log_cb, f"[VoiceStudio CLI] Ostrzeżenie listy głosów ({err}) — używam lokalnej mapy ID.")
        resolved_id = resolve_voicestudio_voice_id(requested_voice, voices=self._cached_voices_list, log_cb=log_cb)
        self._cached_cli_voice = resolved_id
        return resolved_id

    async def _synthesize_cli(
        self,
        text: str,
        output_path: Path,
        voice: str,
        speed: float,
        cli_cmd: str,
    ) -> None:
        """Generuje plik audio wywołaniem `voicestudio speak` przez `subprocess.run`."""
        if not shutil.which(cli_cmd):
            raise FileNotFoundError(f"Brak polecenia '{cli_cmd}' w PATH.")

        cmd = [
            cli_cmd, "speak", "--voice", voice,
            "--speed", f"{max(0.5, min(2.0, float(speed or 1.0))):.2f}",
            "--timeout", "120", "--overwrite", "-o", str(output_path), "--", text,
        ]
        res = await asyncio.to_thread(
            subprocess.run, cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=130,
        )
        if res.returncode != 0:
            for cand in (output_path, output_path.with_suffix(".mp3"), output_path.with_suffix(".wav")):
                if cand.exists() and cand.stat().st_size < 2048:
                    cand.unlink(missing_ok=True)
            err_msg = (res.stderr or res.stdout or "").strip() or f"kod wyjścia {res.returncode}"
            raise RuntimeError(err_msg)
        if not output_path.exists() or output_path.stat().st_size < 2048:
            size = output_path.stat().st_size if output_path.exists() else 0
            if output_path.exists():
                output_path.unlink(missing_ok=True)
            raise RuntimeError(f"Wygenerowany plik {output_path.name} ma nieprawidłowy rozmiar ({size} B < 2 KB).")

    async def synthesize(
        self,
        text: str,
        output_path: Path,
        voice: str | None = None,
        speed: float = 1.0,
        log_cb: Callable[[str], None] | None = None,
        tts_text: str | None = None,
    ) -> AudioAsset:
        """Syntezuje nagranie mowy przez `voicestudio speak` z awaryjnym fallbackiem `edge-tts`."""
        cfg = self._settings()
        mode = str(cfg.get("mode", "auto")).lower()
        cli_cmd = str(cfg.get("cli_command", "voicestudio"))
        target_voice = voice if voice is not None else str(cfg.get("voice", "auto"))
        target_speed = float(speed or cfg.get("speed", 1.0))
        fallback_enabled = bool(cfg.get("fallback_to_mock", True))
        clean_text = normalize_polish_tts_text(tts_text or text)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        slide_id = output_path.stem

        if ElevenLabsAudioEngine.is_elevenlabs_voice(target_voice, self.config):
            if self._elevenlabs_engine is None:
                self._elevenlabs_engine = ElevenLabsAudioEngine(self.config)
            return await self._elevenlabs_engine.synthesize(
                text=text, output_path=output_path, voice=target_voice, speed=target_speed, log_cb=log_cb, tts_text=tts_text,
            )

        if mode not in ("edge-tts", "mock") and not self._is_explicit_edge_voice(target_voice):
            try:
                resolved_voice = await self._resolve_cli_voice(cli_cmd, target_voice, log_cb=log_cb)
                await self._synthesize_cli(clean_text, output_path, resolved_voice, target_speed, cli_cmd)
                await asyncio.to_thread(master_voice_ffmpeg, output_path, output_path, bool(cfg.get("mastering_enabled", True)))
                duration = self.measure_audio_duration(output_path, clean_text, target_speed)
                self._log(log_cb, f"[VoiceStudio CLI ({resolved_voice})] Lektor dla {slide_id} -> {output_path.name} ({output_path.stat().st_size} B, {duration:.2f}s).")
                return AudioAsset(slide_id=slide_id, audio_path=str(output_path), duration_sec=duration, provider_mode="cli")
            except Exception as exc:
                if mode == "cli" and not fallback_enabled:
                    raise RuntimeError(f"Błąd VoiceStudio CLI: {exc}") from exc
                self._log(log_cb, f"[VoiceStudio] Błąd ({exc}) — przełączam awaryjnie na edge-tts")

        edge_voice = self._resolve_edge_voice(target_voice)
        mp3_path = output_path.with_suffix(".mp3")
        await self._synthesize_edge_tts(clean_text, mp3_path, edge_voice, target_speed)
        if not mp3_path.exists() or mp3_path.stat().st_size <= 2048:
            raise RuntimeError(f"Plik audio Edge-TTS ({mp3_path.name}) ma rozmiar <= 2 KB — synteza nie powiodła się.")

        duration = self.measure_audio_duration(mp3_path, clean_text, target_speed)
        self._log(log_cb, f"[Edge-TTS ({edge_voice})] Wygenerowano lektora dla {slide_id} -> {mp3_path.name} ({mp3_path.stat().st_size} B, {duration:.2f}s).")
        return AudioAsset(slide_id=slide_id, audio_path=str(mp3_path), duration_sec=duration, provider_mode="edge-tts")

    @staticmethod
    def _is_explicit_edge_voice(voice: str | None) -> bool:
        val = (voice or "").strip().lower()
        return val.startswith("pl-pl-") or val in ("edge_marek", "edge_zofia")

    @classmethod
    def _resolve_edge_voice(cls, voice: str | None) -> str:
        val = (voice or "").strip()
        if val.startswith("pl-PL-"):
            return val
        low = val.lower()
        if "zofia" in low or "natalia" in low or "female" in low or "kobieta" in low:
            return "pl-PL-ZofiaNeural"
        return cls.DEFAULT_EDGE_VOICE

    @staticmethod
    def _format_edge_rate(speed: float) -> str:
        safe_speed = max(0.5, min(2.0, float(speed or 1.0)))
        delta_pct = int(round((safe_speed - 1.0) * 100))
        return f"+{delta_pct}%" if delta_pct >= 0 else f"{delta_pct}%"

    async def _synthesize_edge_tts(self, text: str, output_path: Path, voice: str, speed: float) -> None:
        """Syntezuje polskie nagranie mowy za pomocą biblioteki `edge-tts`."""
        import edge_tts

        await edge_tts.Communicate(text=text, voice=voice, rate=self._format_edge_rate(speed)).save(str(output_path))

    @staticmethod
    def measure_audio_duration(audio_path: Path, text: str = "", speed: float = 1.0) -> float:
        """Odczytuje czas trwania pliku audio (WAV lub MP3 przez `ffprobe`)."""
        if audio_path.suffix.lower() == ".wav":
            try:
                with wave.open(str(audio_path), "rb") as wav_file:
                    frames = wav_file.getnframes()
                    rate = wav_file.getframerate()
                    if rate > 0:
                        return max(1.0, round(frames / float(rate), 2))
            except Exception:
                pass

        ffprobe_bin = shutil.which("ffprobe")
        if ffprobe_bin and audio_path.exists():
            try:
                res = subprocess.run(
                    [ffprobe_bin, "-v", "quiet", "-print_format", "json", "-show_format", str(audio_path)],
                    capture_output=True, text=True, timeout=10,
                )
                if res.returncode == 0 and res.stdout:
                    dur_val = float(json.loads(res.stdout).get("format", {}).get("duration", 0))
                    if dur_val > 0:
                        return max(1.0, round(dur_val, 2))
            except Exception:
                pass

        words = max(1, len((text or "").split()))
        safe_speed = max(0.5, min(2.0, float(speed or 1.0)))
        return max(1.5, round(words / (2.3 * safe_speed), 2))

    @staticmethod
    def _log(log_cb: Callable[[str], None] | None, message: str) -> None:
        if log_cb:
            log_cb(message)
