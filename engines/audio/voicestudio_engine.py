"""
Cel pliku:
    Silnik syntezy mowy integrujący lokalny program VoiceStudio wyłącznie przez
    oficjalne CLI (`voicestudio voices list --json`, `voicestudio speak`) oraz
    awaryjny polski lektor neuralny `edge-tts` (`pl-PL-MarekNeural`), gdy CLI
    zwróci niezerowy kod wyjścia.

Format danych wejściowych:
    - `text` (`str`): treść narracji do przeczytania.
    - `output_path` (`Path`): docelowa ścieżka pliku audio (`.wav` / `.mp3`).
    - `voice` (`str | None`), `speed` (`float`): opcjonalne parametry lektora.

Format danych wyjściowych:
    - `AudioAsset`: ścieżka do wygenerowanego pliku audio (> 2 KB),
      rzeczywisty czas trwania w sekundach oraz użyty tryb (`cli`, `edge-tts`).

Klucze używane z `config.json`:
    - `audio.voicestudio.mode` (`"auto" | "cli" | "edge-tts"`)
    - `audio.voicestudio.cli_command`
    - `audio.voicestudio.voice`
    - `audio.voicestudio.speed`
    - `audio.voicestudio.timeout_sec`
    - `audio.voicestudio.fallback_to_mock`
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any, Callable

from engines.base import AudioAsset, BaseAudioEngine

DEFAULT_POLISH_VOICE_ID = "53a45846"

FALLBACK_VOICESTUDIO_VOICES: list[dict[str, str]] = [
    {"id": "ac40cdf6", "name": "Natalia", "language": "Polish", "kind": "clone"},
    {"id": "ebe9e232", "name": "Bartek", "language": "Polish", "kind": "clone"},
    {"id": "6ba08ea7", "name": "Ola", "language": "Polish", "kind": "clone"},
    {"id": "e92f7e3f", "name": "Kuba", "language": "Polish", "kind": "clone"},
    {"id": "53a45846", "name": "Marek", "language": "Polish", "kind": "clone"},
    {"id": "d77572db", "name": "Zuzanna", "language": "Polish", "kind": "clone"},
    {"id": "71567259", "name": "Lektor 2", "language": "Polish", "kind": "clone"},
    {"id": "aad2554b", "name": "Lektor 1", "language": "Polish", "kind": "clone"},
    {"id": "04279f83", "name": "Polish Explainer", "language": "Polish", "kind": "design"},
    {"id": "91f28acb", "name": "Polish Narrator", "language": "Polish", "kind": "design"},
]


def resolve_voicestudio_voice_id(
    voice_input: str | None,
    voices: list[dict[str, Any]] | None = None,
    log_cb: Callable[[str], None] | None = None,
) -> str:
    """Zamienia nazwę, ID lub pusty/stary głos na istniejące 8-znakowe ID z bazy VoiceStudio."""
    voice_list = [dict(v) for v in (voices or []) if isinstance(v, dict) and str(v.get("id") or "").strip()]
    if not voice_list:
        voice_list = [dict(v) for v in FALLBACK_VOICESTUDIO_VOICES]

    candidate = (voice_input or "").strip()
    if candidate and candidate.lower() not in ("auto", "pl_default", "default"):
        for item in voice_list:
            vid = str(item.get("id") or "").strip()
            if vid.lower() == candidate.lower():
                return vid
        for item in voice_list:
            vname = str(item.get("name") or "").strip()
            vid = str(item.get("id") or "").strip()
            if vname and vname.lower() == candidate.lower() and vid:
                if log_cb:
                    log_cb(f"[VoiceStudio CLI] Zmapowano nazwę głosu „{candidate}” -> ID {vid}.")
                return vid
        if log_cb:
            log_cb(
                f"[VoiceStudio CLI] Głos „{candidate}” nie istnieje w aktualnej bazie VoiceStudio — "
                "wybieram domyślny polski głos."
            )

    for item in voice_list:
        if str(item.get("id") or "").strip().lower() == DEFAULT_POLISH_VOICE_ID.lower():
            vid = str(item["id"]).strip()
            vname = str(item.get("name") or "Marek").strip()
            if log_cb:
                log_cb(f"[VoiceStudio CLI] Wybrano domyślny polski głos: {vname} (ID: {vid}).")
            return vid

    for item in voice_list:
        lang = str(item.get("language") or "").strip().lower()
        if "polish" in lang or lang in ("pl", "pl-pl", "polski"):
            vid = str(item["id"]).strip()
            vname = str(item.get("name") or vid).strip()
            if log_cb:
                log_cb(f"[VoiceStudio CLI] Wybrano pierwszy polski głos: {vname} (ID: {vid}).")
            return vid

    first = voice_list[0]
    vid = str(first["id"]).strip()
    vname = str(first.get("name") or vid).strip()
    if log_cb:
        log_cb(f"[VoiceStudio CLI] Wybrano pierwszy dostępny głos: {vname} (ID: {vid}).")
    return vid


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

    def _settings(self) -> dict[str, Any]:
        return self.config.get("audio", {}).get("voicestudio", {})

    @staticmethod
    def parse_voices_json(raw_json: str) -> list[dict[str, Any]]:
        """Parsuje wyjście JSON z `voicestudio voices list --json` (lista lub słownik z listą głosów)."""
        text = (raw_json or "").strip()
        if not text:
            return []
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return []

        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        if isinstance(payload, dict):
            for key in ("voices", "items", "data", "results"):
                val = payload.get(key)
                if isinstance(val, list):
                    return [item for item in val if isinstance(item, dict)]
        return []

    async def check_status(self) -> dict[str, Any]:
        """Sprawdza dostępność CLI `voicestudio` oraz status lokalnego backendu VoiceStudio."""
        cfg = self._settings()
        cli_cmd = str(cfg.get("cli_command", "voicestudio"))
        if shutil.which(cli_cmd):
            try:
                res = await asyncio.to_thread(
                    subprocess.run,
                    [cli_cmd, "status"],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=5,
                )
                status_text = (res.stdout or res.stderr or "").strip()
                if res.returncode == 0:
                    return {
                        "online": True,
                        "label": f"VoiceStudio CLI ({status_text or 'online'})",
                        "details": {"mode": "cli", "cli_command": cli_cmd},
                    }
                return {
                    "online": True,
                    "label": f"VoiceStudio offline ({status_text or f'kod {res.returncode}'}) — fallback Edge-TTS",
                    "details": {"mode": "edge-tts", "cli_status": status_text},
                }
            except Exception as exc:
                return {
                    "online": True,
                    "label": f"VoiceStudio CLI błąd ({exc}) — fallback Edge-TTS",
                    "details": {"mode": "edge-tts"},
                }

        return {
            "online": True,
            "label": f"Edge-TTS ({self.DEFAULT_EDGE_VOICE}) gotowy (brak CLI '{cli_cmd}')",
            "details": {"mode": "edge-tts", "voice": self.DEFAULT_EDGE_VOICE},
        }

    @classmethod
    def parse_voices_cli_output(cls, raw_output: str) -> list[dict[str, str]]:
        """Parsuje wyjście `voicestudio voices list` (TSV/tekst lub JSON) do `{id, name, language, kind}`."""
        text = (raw_output or "").strip()
        if not text:
            return []

        json_items = cls.parse_voices_json(text)
        parsed: list[dict[str, str]] = []
        seen_ids: set[str] = set()
        if json_items:
            for item in json_items:
                vid = str(item.get("id") or "").strip()
                name = str(item.get("name") or vid).strip()
                if not vid:
                    continue
                key = vid.lower()
                if key in seen_ids:
                    continue
                seen_ids.add(key)
                parsed.append(
                    {
                        "id": vid,
                        "name": name or vid,
                        "language": str(item.get("language") or "Polish").strip() or "Polish",
                        "kind": str(item.get("kind") or item.get("type") or "clone").strip() or "clone",
                    }
                )
            return parsed

        for line in text.splitlines():
            raw_line = line.strip()
            if not raw_line or set(raw_line) <= {"-", "=", "|", "+", " "}:
                continue
            if "\t" in line:
                cols = [c.strip() for c in line.split("\t")]
            elif "|" in raw_line:
                cols = [c.strip() for c in raw_line.strip("|").split("|")]
            else:
                cols = [c.strip() for c in re.split(r"\s{2,}", raw_line) if c.strip()]

            if len(cols) < 2:
                continue
            vid = cols[0].strip()
            name = cols[1].strip()
            if not vid or vid.lower() in ("id", "voice_id") or not re.fullmatch(r"[a-zA-Z0-9_-]{4,32}", vid):
                continue
            key = vid.lower()
            if key in seen_ids:
                continue
            seen_ids.add(key)
            language = (cols[2].strip() if len(cols) >= 3 and cols[2].strip() else "Polish")
            kind = (cols[3].strip() if len(cols) >= 4 and cols[3].strip() else "clone")
            parsed.append(
                {
                    "id": vid,
                    "name": name or vid,
                    "language": language,
                    "kind": kind,
                }
            )
        return parsed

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
                        timeout=max(15, int(timeout_sec)) + 5,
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
            voices, source, err = await self.fetch_voicestudio_voices(
                cli_cmd=cli_cmd, timeout_sec=90, retry_on_startup=True
            )
            self._cached_voices_list = voices
            if source == "fallback" and err:
                self._log(log_cb, f"[VoiceStudio CLI] Ostrzeżenie listy głosów ({err}) — używam lokalnej mapy ID.")

        resolved_id = resolve_voicestudio_voice_id(
            requested_voice,
            voices=self._cached_voices_list,
            log_cb=log_cb,
        )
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
            cli_cmd,
            "speak",
            "--voice",
            voice,
            "--speed",
            f"{max(0.5, min(2.0, float(speed or 1.0))):.2f}",
            "--timeout",
            "120",
            "--overwrite",
            "-o",
            str(output_path),
            "--",
            text,
        ]
        res = await asyncio.to_thread(
            subprocess.run,
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=130,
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
        clean_text = (tts_text or text or "").strip() or "Slajd prezentacji."

        output_path.parent.mkdir(parents=True, exist_ok=True)
        slide_id = output_path.stem

        if mode not in ("edge-tts", "mock"):
            try:
                resolved_voice = await self._resolve_cli_voice(cli_cmd, target_voice, log_cb=log_cb)
                await self._synthesize_cli(clean_text, output_path, resolved_voice, target_speed, cli_cmd)
                duration = self.measure_audio_duration(output_path, clean_text, target_speed)
                self._log(
                    log_cb,
                    f"[VoiceStudio CLI ({resolved_voice})] Lektor dla {slide_id} -> {output_path.name} "
                    f"({output_path.stat().st_size} B, {duration:.2f}s).",
                )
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
        self._log(
            log_cb,
            f"[Edge-TTS ({edge_voice})] Wygenerowano lektora dla {slide_id} -> {mp3_path.name} "
            f"({mp3_path.stat().st_size} B, {duration:.2f}s).",
        )
        return AudioAsset(slide_id=slide_id, audio_path=str(mp3_path), duration_sec=duration, provider_mode="edge-tts")

    @classmethod
    def _resolve_edge_voice(cls, voice: str | None) -> str:
        val = (voice or "").strip()
        if val.startswith("pl-PL-"):
            return val
        if "zofia" in val.lower():
            return "pl-PL-ZofiaNeural"
        return cls.DEFAULT_EDGE_VOICE

    @staticmethod
    def _format_edge_rate(speed: float) -> str:
        safe_speed = max(0.5, min(2.0, float(speed or 1.0)))
        delta_pct = int(round((safe_speed - 1.0) * 100))
        return f"+{delta_pct}%" if delta_pct >= 0 else f"{delta_pct}%"

    async def _synthesize_edge_tts(
        self,
        text: str,
        output_path: Path,
        voice: str,
        speed: float,
    ) -> None:
        """Syntezuje polskie nagranie mowy za pomocą biblioteki `edge-tts`."""
        import edge_tts

        rate = self._format_edge_rate(speed)
        communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
        await communicate.save(str(output_path))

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
                    [
                        ffprobe_bin,
                        "-v",
                        "quiet",
                        "-print_format",
                        "json",
                        "-show_format",
                        str(audio_path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=10,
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
