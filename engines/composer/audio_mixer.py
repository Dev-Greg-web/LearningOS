"""
Cel pliku:
    Wykrywanie binarki FFmpeg/NVENC, dobór kodeków oraz budowa filtrów miksu audio (`amix`/ducking).

Format danych wejściowych:
    Ścieżki plików audio/wideo oraz flagi akceleracji NVENC.

Format danych wyjściowych:
    Argumenty kodeków wideo, filtry FFmpeg i zdekodowane metadane strumieni `ffprobe`.

Klucze używane z `config.json`:
    `composer.prefer_nvenc`, `composer.nvenc_preset`, `composer.x264_preset`, `composer.crf`, `composer.music_volume`.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable


class FFmpegAudioMixerMixin:
    """Obsługa FFmpeg/ffprobe, akceleracji NVENC i filtrów audio."""

    @staticmethod
    def find_ffmpeg() -> str:
        """Zwraca ścieżkę do wykonywalnego programu `ffmpeg`."""
        found = shutil.which("ffmpeg")
        if not found:
            raise RuntimeError("Nie znaleziono `ffmpeg` w zmiennej PATH.")
        return found

    def detect_nvenc(self, force_recheck: bool = False) -> bool:
        """Wykrywa dostępność sprzętowego enkodera `h264_nvenc` (RTX 2060)."""
        if self._nvenc_cached is not None and not force_recheck:
            return self._nvenc_cached

        ffmpeg_bin = self.find_ffmpeg()
        cmd = [
            ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=256x256:d=0.1",
            "-c:v",
            "h264_nvenc",
            "-f",
            "null",
            "-",
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            type(self)._nvenc_cached = res.returncode == 0
        except Exception:
            type(self)._nvenc_cached = False
        return bool(type(self)._nvenc_cached)

    def active_video_codec(self) -> str:
        """Zwraca aktywny kodek wideo (`h264_nvenc` lub `libx264`)."""
        prefer_nvenc = bool(self._cfg().get("prefer_nvenc", True))
        if prefer_nvenc and self.detect_nvenc():
            return "h264_nvenc"
        return "libx264"

    def _codec_args(self, codec: str, fps: int = 30) -> list[str]:
        cfg = self._cfg()
        if codec == "h264_nvenc":
            preset = str(cfg.get("nvenc_preset", "p4"))
            return [
                "-c:v", "h264_nvenc", "-preset", preset, "-rc", "vbr", "-cq", "21", "-b:v", "0",
                "-pix_fmt", "yuv420p", "-r", str(fps),
            ]
        preset = str(cfg.get("x264_preset", "medium"))
        crf = str(cfg.get("crf", 20))
        return [
            "-c:v", "libx264", "-preset", preset, "-crf", crf,
            "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p", "-r", str(fps),
        ]

    @staticmethod
    def _build_audio_mix_filter(
        voice_input: str,
        music_input: str | None,
        music_volume: float,
        audio_ducking: bool = True,
        ducking_level_pct: int = 20,
        total_duration_sec: float | None = None,
    ) -> str:
        """Buduje filtr FFmpeg normalizujący lektora (48kHz Stereo), Intro Swell, Fade-Out i opcjonalny sidechain ducking."""
        voice_norm = f"[{voice_input}]aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo"
        if music_input is None:
            return f"{voice_norm}[aout]"

        duck_pct = max(5, min(60, int(ducking_level_pct)))
        music_norm = f"[{music_input}]aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo,afade=t=in:st=0:d=0.8"
        fade_out_chain = ""
        if total_duration_sec is not None and total_duration_sec > 0.0:
            fade_out_d = min(2.2, float(total_duration_sec))
            fade_out_st = max(0.0, float(total_duration_sec) - fade_out_d)
            fade_out_chain = f",afade=t=out:st={fade_out_st:.3f}:d={fade_out_d:.3f}"

        if audio_ducking:
            idle_vol = max(0.22, min(0.55, (duck_pct / 100.0) * 1.8))
            ratio = max(3.0, min(14.0, (100.0 / max(8.0, float(duck_pct))) * 1.4))
            return (
                f"{voice_norm},asplit=2[voice_main][voice_sc];"
                f"{music_norm},volume={idle_vol:.2f}[bg_pre];"
                f"[bg_pre][voice_sc]sidechaincompress=threshold=0.02:ratio={ratio:.1f}:attack=25:release=350:makeup=1{fade_out_chain}[bg_ducked];"
                f"[voice_main][bg_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,alimiter=limit=0.95[aout]"
            )

        fixed_vol = max(0.05, min(0.60, (duck_pct / 100.0) if ducking_level_pct else music_volume))
        return (
            f"{voice_norm}[voice_main];"
            f"{music_norm},volume={fixed_vol:.2f}{fade_out_chain}[bg_fixed];"
            f"[voice_main][bg_fixed]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,alimiter=limit=0.95[aout]"
        )

    @staticmethod
    def _probe_media_streams(output_path: Path) -> dict[str, Any]:
        """Sprawdza strumienie wideo i audio w pliku MP4 przez `ffprobe`."""
        ffprobe_bin = shutil.which("ffprobe")
        if not ffprobe_bin or not output_path.exists():
            return {}
        try:
            res = subprocess.run(
                [
                    ffprobe_bin,
                    "-v",
                    "error",
                    "-show_entries",
                    "stream=codec_type,codec_name,sample_rate,channels,pix_fmt",
                    "-of",
                    "json",
                    str(output_path),
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if res.returncode != 0:
                return {}
            streams = json.loads(res.stdout or "{}").get("streams", [])
            v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
            a_stream = next((s for s in streams if s.get("codec_type") == "audio"), {})
            return {
                "video_codec": str(v_stream.get("codec_name") or ""),
                "pix_fmt": str(v_stream.get("pix_fmt") or ""),
                "audio_codec": str(a_stream.get("codec_name") or ""),
                "sample_rate": str(a_stream.get("sample_rate") or ""),
                "channels": int(a_stream.get("channels") or 0),
            }
        except Exception:
            return {}

    async def _run_ffmpeg_with_fallback(
        self,
        cmd: list[str],
        codec: str,
        fps: int,
        cwd: Path,
        log_cb: Callable[[str], None] | None = None,
    ) -> None:
        try:
            await self._run_ffmpeg(cmd, cwd=cwd)
        except RuntimeError as exc:
            if codec != "h264_nvenc" or "h264_nvenc" not in cmd:
                raise
            if log_cb:
                log_cb(f"[FFmpeg] NVENC niedostępny ({exc}) — przełączam bezpiecznie na libx264.")
            nvenc_args = self._codec_args("h264_nvenc", fps=fps)
            idx = cmd.index("-c:v")
            rebuilt = [*cmd[:idx], *self._codec_args("libx264", fps=fps), *cmd[idx + len(nvenc_args) :]]
            await self._run_ffmpeg(rebuilt, cwd=cwd)

    @staticmethod
    async def _run_ffmpeg(cmd: list[str], cwd: Path) -> None:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=str(cwd),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            err = (stderr or stdout or b"").decode("utf-8", errors="ignore").strip()
            raise RuntimeError(f"FFmpeg zakończył się błędem ({proc.returncode}): {err}")
