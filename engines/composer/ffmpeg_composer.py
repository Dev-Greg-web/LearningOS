"""
Cel pliku:
    Kompozytor wideo oparty bezpośrednio o binarkę `ffmpeg` (przez `subprocess`)
    z automatycznym wykrywaniem akceleracji sprzętowej NVIDIA (`h264_nvenc` + fallback
    na `libx264`), efektem Ken Burns, generowaniem i wypalaniem napisów `.srt`
    oraz zapętlonym podkładem muzycznym z katalogu `music/`.

Format danych wejściowych:
    - `visuals` (`list[VisualAsset]`): wyrenderowane slajdy PNG + teksty narracji.
    - `audios` (`list[AudioAsset]`): dopasowane pliki audio `.wav` z czasem trwania.
    - `output_path` (`Path`): docelowy plik `.mp4` w katalogu `output/`.
    - `work_dir` (`Path`): katalog tymczasowy zadania na segmenty i plik `subtitles.srt`.
    - `aspect_ratio` (`"16:9" | "9:16"`), `burn_subtitles` (`bool`), `music_path` (`Path | None`).

Format danych wyjściowych:
    - Plik wynikowy `.mp4` (H.264 `yuv420p` + AAC + `faststart`) pod `output_path`
      oraz wygenerowany plik `subtitles.srt` w `work_dir`.

Klucze używane z `config.json`:
    - `composer.prefer_nvenc`
    - `composer.nvenc_preset`
    - `composer.x264_preset`
    - `composer.crf`
    - `composer.fps`
    - `composer.ken_burns_enabled`
    - `composer.ken_burns_zoom`
    - `composer.music_volume`
    - `composer.subtitle_font_size`
"""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import textwrap
from pathlib import Path
from typing import Any, Callable

from engines.base import AudioAsset, VisualAsset, resolve_dimensions
from engines.subtitles.ass_generator import AssSubtitleGenerator, SubtitleStyleConfig
from engines.subtitles.pro_renderer import ProSubtitleRenderer


class FFmpegComposer:
    """Montuje finalny film `.mp4` z PNG, plików audio WAV, napisów SRT i muzyki."""

    _nvenc_cached: bool | None = None

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    def _cfg(self) -> dict[str, Any]:
        return self.config.get("composer", {})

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
            FFmpegComposer._nvenc_cached = res.returncode == 0
        except Exception:
            FFmpegComposer._nvenc_cached = False
        return bool(FFmpegComposer._nvenc_cached)

    def active_video_codec(self) -> str:
        """Zwraca aktywny kodek wideo (`h264_nvenc` lub `libx264`)."""
        prefer_nvenc = bool(self._cfg().get("prefer_nvenc", True))
        if prefer_nvenc and self.detect_nvenc():
            return "h264_nvenc"
        return "libx264"

    def _codec_args(self, codec: str) -> list[str]:
        cfg = self._cfg()
        if codec == "h264_nvenc":
            preset = str(cfg.get("nvenc_preset", "p4"))
            return ["-c:v", "h264_nvenc", "-preset", preset, "-rc", "vbr", "-cq", "21", "-b:v", "0"]
        preset = str(cfg.get("x264_preset", "medium"))
        crf = str(cfg.get("crf", 20))
        return ["-c:v", "libx264", "-preset", preset, "-crf", crf]

    @staticmethod
    def format_srt_timestamp(seconds: float) -> str:
        """Formatuje sekundy do znacznika czasu SRT (`HH:MM:SS,mmm`)."""
        ms_total = max(0, int(round(seconds * 1000)))
        hours = ms_total // 3_600_000
        minutes = (ms_total % 3_600_000) // 60_000
        secs = (ms_total % 60_000) // 1000
        millis = ms_total % 1000
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    @staticmethod
    def _split_narration_segments(text: str, max_words_per_cue: int = 7) -> list[str]:
        """Dzieli narrację na krótkie, czytelne segmenty po max 6-8 słów (1-2 krótkie linie)."""
        words = [w for w in (text or "").strip().split() if w]
        if not words:
            return []
        segments: list[str] = []
        for idx in range(0, len(words), max_words_per_cue):
            chunk = words[idx : idx + max_words_per_cue]
            if len(chunk) > 4:
                mid = (len(chunk) + 1) // 2
                segments.append(" ".join(chunk[:mid]) + "\n" + " ".join(chunk[mid:]))
            else:
                segments.append(" ".join(chunk))
        return segments

    def build_srt(
        self,
        visuals: list[VisualAsset],
        audios: list[AudioAsset],
        srt_path: Path,
        aspect_ratio: str = "16:9",
    ) -> Path:
        """Generuje plik napisów `.srt` z krótkimi segmentami (max 7 słów) zsynchronizowanymi z audio."""
        entries: list[str] = []
        cursor = 0.0
        cue_idx = 1

        for visual, audio in zip(visuals, audios):
            dur = max(1.0, float(audio.duration_sec))
            text = visual.get_subtitle_text()
            segments = self._split_narration_segments(text, max_words_per_cue=7)
            if segments:
                usable_start = cursor + 0.08
                usable_end = max(usable_start + 0.4, cursor + dur - 0.08)
                usable_span = usable_end - usable_start
                weights = [max(1, len(seg.replace("\n", " "))) for seg in segments]
                total_weight = sum(weights)

                seg_start = usable_start
                for i, (seg_text, w) in enumerate(zip(segments, weights)):
                    if i == len(segments) - 1:
                        seg_end = usable_end
                    else:
                        seg_end = seg_start + usable_span * (w / total_weight)
                    start_ts = self.format_srt_timestamp(seg_start)
                    end_ts = self.format_srt_timestamp(seg_end)
                    entries.append(f"{cue_idx}\n{start_ts} --> {end_ts}\n{seg_text}\n")
                    cue_idx += 1
                    seg_start = seg_end
            cursor += dur

        srt_path.write_text("\n".join(entries), encoding="utf-8")
        return srt_path

    @staticmethod
    def escape_ffmpeg_filter_path(path: Path) -> str:
        """Escapuje ścieżkę (szczególnie Windowsową z literą dysku `C:/...`) pod filtr FFmpeg `ass=`."""
        raw = str(path.resolve()).replace("\\", "/")
        raw = raw.replace(":", "\\:").replace("'", "\\'")
        return raw

    @staticmethod
    def _is_valid_segment(seg_path: Path) -> bool:
        """Sprawdza, czy istniejący segment MP4 ma poprawny rozmiar (> 10 KB) i czytelny strumień."""
        if not seg_path.exists() or not seg_path.is_file():
            return False
        if seg_path.stat().st_size <= 10240:
            return False
        ffprobe_bin = shutil.which("ffprobe")
        if ffprobe_bin:
            try:
                res = subprocess.run(
                    [
                        ffprobe_bin,
                        "-v",
                        "error",
                        "-show_entries",
                        "format=duration",
                        "-of",
                        "default=noprint_wrappers=1:nokey=1",
                        str(seg_path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=8,
                )
                if res.returncode != 0 or float((res.stdout or "0").strip() or "0") <= 0.1:
                    return False
            except Exception:
                return False
        return True

    async def compose(
        self,
        visuals: list[VisualAsset],
        audios: list[AudioAsset],
        output_path: Path,
        work_dir: Path,
        aspect_ratio: str = "16:9",
        burn_subtitles: bool = True,
        music_path: Path | None = None,
        log_cb: Callable[[str], None] | None = None,
        subtitle_style: dict[str, Any] | SubtitleStyleConfig | None = None,
        resume_from_cache: bool = True,
    ) -> Path:
        """Składa segmenty slajdów, dodaje podkład muzyczny, napisy ASS/SRT i eksportuje MP4."""
        if not visuals or len(visuals) != len(audios):
            raise ValueError("Liczba slajdów wizualnych i ścieżek audio musi być zgodna i większa od 0.")

        cfg = self._cfg()
        ffmpeg_bin = self.find_ffmpeg()
        codec = self.active_video_codec()
        fps = int(cfg.get("fps", 30))
        ken_burns = bool(cfg.get("ken_burns_enabled", True))
        zoom_target = float(cfg.get("ken_burns_zoom", 1.08))
        music_volume = float(cfg.get("music_volume", 0.15))
        font_size = int(cfg.get("subtitle_font_size", 22))
        width, height = resolve_dimensions(aspect_ratio)

        work_dir.mkdir(parents=True, exist_ok=True)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        if log_cb:
            log_cb(f"[FFmpeg] Wybrany enkoder wideo: {codec} ({width}x{height} @ {fps}fps).")

        segment_paths: list[Path] = []
        total = len(visuals)

        for idx, (visual, audio) in enumerate(zip(visuals, audios), start=1):
            seg_path = work_dir / f"seg_{idx:03d}.mp4"
            legacy_seg_path = work_dir / f"segment_{idx:03d}.mp4"
            duration = max(1.0, float(audio.duration_sec))
            frames = max(fps, int(round(duration * fps)))

            cached_seg = next(
                (cand for cand in (seg_path, legacy_seg_path) if resume_from_cache and self._is_valid_segment(cand)),
                None,
            )
            if cached_seg is not None:
                segment_paths.append(cached_seg)
                if log_cb:
                    log_cb(f"[Resume] Segment wideo {cached_seg.name} już istnieje — pomijam montaż ({idx}/{total}).")
                continue

            if ken_burns:
                # Podwójne przeskalowanie wejścia eliminuje drgania podczas powolnego zoompan
                up_w, up_h = width * 2, height * 2
                zoom_step = max(0.0003, (zoom_target - 1.0) / frames)
                vf = (
                    f"scale={up_w}:{up_h}:force_original_aspect_ratio=increase,"
                    f"crop={up_w}:{up_h},"
                    f"zoompan=z='min(zoom+{zoom_step:.6f},{zoom_target:.3f})':"
                    f"d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                    f"s={width}x{height}:fps={fps},"
                    f"format=yuv420p"
                )
            else:
                vf = (
                    f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                    f"crop={width}:{height},fps={fps},format=yuv420p"
                )

            cmd = [
                ffmpeg_bin,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-loop",
                "1",
                "-i",
                str(Path(visual.image_path).resolve()),
                "-i",
                str(Path(audio.audio_path).resolve()),
                "-vf",
                vf,
                "-t",
                f"{duration:.3f}",
                *self._codec_args(codec),
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                "44100",
                "-ac",
                "2",
                "-pix_fmt",
                "yuv420p",
                "-shortest",
                seg_path.name,
            ]
            await self._run_ffmpeg(cmd, cwd=work_dir)
            segment_paths.append(seg_path)
            if log_cb:
                log_cb(f"[FFmpeg] Zmontowano segment {idx}/{total} ({duration:.2f}s).")

        concat_txt = work_dir / "concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{seg.name}'" for seg in segment_paths),
            encoding="utf-8",
        )
        merged_mp4 = work_dir / "merged_raw.mp4"
        concat_cmd = [
            ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            concat_txt.name,
            "-c",
            "copy",
            merged_mp4.name,
        ]
        await self._run_ffmpeg(concat_cmd, cwd=work_dir)

        style_cfg = (
            subtitle_style
            if isinstance(subtitle_style, SubtitleStyleConfig)
            else SubtitleStyleConfig(**(subtitle_style or {}))
        )
        srt_path = self.build_srt(visuals, audios, work_dir / "subtitles.srt", aspect_ratio=aspect_ratio)
        ass_path = AssSubtitleGenerator.generate_ass(
            visuals=visuals,
            audios=audios,
            ass_path=work_dir / "subtitles.ass",
            style=style_cfg,
            width=width,
            height=height,
        )
        has_subs = burn_subtitles and style_cfg.enabled and ass_path.exists() and ass_path.stat().st_size > 0
        has_music = music_path is not None and music_path.exists()

        if not has_subs and not has_music:
            shutil.copy2(merged_mp4, output_path)
            if log_cb:
                log_cb(f"[FFmpeg] Zapisano gotowy plik {output_path.name}.")
            return output_path

        overlay_mov: Path | None = None
        if has_subs and style_cfg.render_engine == "pro_html":
            try:
                overlay_mov = await ProSubtitleRenderer.render_overlay_video(
                    visuals=visuals,
                    audios=audios,
                    work_dir=work_dir,
                    style=style_cfg,
                    width=width,
                    height=height,
                    fps=fps,
                    log_cb=log_cb,
                )
            except Exception as exc:
                overlay_mov = None
                if log_cb:
                    log_cb(f"[FFmpeg] Pro HTML Overlay niedostępny ({exc}) — przełączam na silnik .ass.")

        # Finalne przejście: nałożenie warstwy Pro Overlay lub wypalenie napisów ASS i/lub miks muzyki w tle
        if log_cb:
            extras = []
            if has_music:
                extras.append(f"podkład '{music_path.name}'")
            if has_subs:
                sub_mode = "Pro HTML Overlay" if overlay_mov else "ASS"
                extras.append(f"napisy {sub_mode} ({style_cfg.preset_id}, {style_cfg.animation})")
            log_cb(f"[FFmpeg] Finalny mastering ({', '.join(extras)})...")

        final_cmd = [
            ffmpeg_bin,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            merged_mp4.name,
        ]
        if overlay_mov is not None:
            final_cmd.extend(["-i", overlay_mov.name])
        if has_music:
            final_cmd.extend(["-stream_loop", "-1", "-i", str(music_path.resolve())])

        escaped_ass = self.escape_ffmpeg_filter_path(ass_path)

        if overlay_mov is not None and has_music:
            final_cmd.extend(
                [
                    "-filter_complex",
                    (
                        "[0:v][1:v]overlay=0:0:eof_action=pass[vout];"
                        f"[2:a]volume={music_volume:.2f}[bg];"
                        "[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]"
                    ),
                    "-map",
                    "[vout]",
                    "-map",
                    "[aout]",
                    *self._codec_args(codec),
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-shortest",
                ]
            )
        elif overlay_mov is not None:
            final_cmd.extend(
                [
                    "-filter_complex",
                    "[0:v][1:v]overlay=0:0:eof_action=pass[vout]",
                    "-map",
                    "[vout]",
                    "-map",
                    "0:a",
                    *self._codec_args(codec),
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "copy",
                ]
            )
        elif has_subs and has_music:
            # Łączymy wideo (ass) i audio (amix) w jednym -filter_complex
            final_cmd.extend(
                [
                    "-filter_complex",
                    (
                        f"[0:v]ass='{escaped_ass}'[vout];"
                        f"[1:a]volume={music_volume:.2f}[bg];"
                        f"[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]"
                    ),
                    "-map",
                    "[vout]",
                    "-map",
                    "[aout]",
                    *self._codec_args(codec),
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-shortest",
                ]
            )
        elif has_subs:
            final_cmd.extend(["-vf", f"ass='{escaped_ass}'"])
            final_cmd.extend(self._codec_args(codec))
            final_cmd.extend(["-pix_fmt", "yuv420p", "-c:a", "copy"])
        elif has_music:
            final_cmd.extend(
                [
                    "-filter_complex",
                    f"[1:a]volume={music_volume:.2f}[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2[aout]",
                    "-map",
                    "0:v:0",
                    "-map",
                    "[aout]",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-shortest",
                ]
            )

        final_cmd.extend(["-movflags", "+faststart", str(output_path.resolve())])
        await self._run_ffmpeg(final_cmd, cwd=work_dir)

        if log_cb:
            log_cb(f"[FFmpeg] Ukończono eksport wideo: {output_path.name}.")
        return output_path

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
