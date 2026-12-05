"""
Cel pliku:
    Standaryzacja wynikowych plików MP4 (H.264 `yuv420p` + `AAC-LC 48 kHz Stereo 192k`
    + `faststart`) oraz bezpośredni eksport czystego audio (`.wav` PCM 16-bit 48 kHz
    Stereo lub `.mp3` `libmp3lame` 48 kHz Stereo `192k`) dla DaVinci Resolve,
    Adobe Premiere Pro i VS Code.

Format danych wejściowych:
    - `input_path` (`str | Path`): źródłowy plik MP4, WAV lub MP3.
    - `output_path` (`str | Path`): docelowa ścieżka pliku wynikowego.
    - `fmt` (`"wav" | "mp3"`): docelowy format eksportu audio.

Format danych wyjściowych:
    - `Path` do zapisanego pliku MP4 lub audio o znormalizowanych parametrach.

Klucze używane z `config.json`:
    - Brak (parametry kodowania wymuszone na poziomie standardu montażowego).
"""

from __future__ import annotations

import shutil
import subprocess
import uuid
from pathlib import Path


def ensure_universal_mp4(input_path: str | Path, output_path: str | Path) -> Path:
    """Przepisuje MP4 jako H.264/AAC-LC 48 kHz stereo CFR z metadanymi na początku."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("Nie znaleziono `ffmpeg` w zmiennej PATH.")
    src, dst = Path(input_path), Path(output_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    target = dst.with_name(f"{dst.stem}.{uuid.uuid4().hex}.tmp.mp4") if src.resolve() == dst.resolve() else dst
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(src),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-r",
            "30",
            "-vsync",
            "cfr",
            "-c:a",
            "aac",
            "-profile:a",
            "aac_low",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-movflags",
            "+faststart",
            str(target),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    if target != dst:
        target.replace(dst)
    return dst


def export_universal_audio(
    input_path: str | Path,
    output_path: str | Path,
    fmt: str = "wav",
) -> Path:
    """Konwertuje plik audio do uniwersalnego formatu montażowego WAV (PCM 16-bit 48kHz Stereo) lub MP3 (192k 48kHz Stereo)."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("Nie znaleziono `ffmpeg` w zmiennej PATH.")
    src, dst = Path(input_path), Path(output_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    clean_fmt = str(fmt or "wav").strip().lower()
    if clean_fmt == "mp3":
        codec_args = ["-c:a", "libmp3lame", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
    else:
        codec_args = ["-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2"]
    subprocess.run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-vn", *codec_args, str(dst)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    return dst
