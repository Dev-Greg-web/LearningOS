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
import json
import shutil
import subprocess
import textwrap
from pathlib import Path
from typing import Any, Callable

from engines.base import AudioAsset, VisualAsset, resolve_dimensions
from engines.subtitles.ass_generator import AssSubtitleGenerator, SubtitleStyleConfig
from engines.subtitles.pro_renderer import ProSubtitleRenderer
from engines.composer.universal_media import ensure_universal_mp4
from engines.transition_timing import transition_overlap


class FFmpegComposer:
    """Montuje finalny film `.mp4` z PNG, plików audio WAV, napisów SRT i muzyki."""

    _nvenc_cached: bool | None = None
    TRANSITION_XFADE_MAP: dict[str, str] = {
        "cross_dissolve": "fade",
        "dip_to_black": "fadeblack",
        "dip_to_white": "fadewhite",
        "brand_color_dip": "fadeblack",
        "additive_dissolve": "fade",
        "luma_fade": "fadegrays",
        "subtle_light_leak": "fade",
        "smooth_push": "smoothleft",
        "vertical_push": "slideup",
        "slide_over": "coverleft",
        "uncover": "revealleft",
        "parallax_slide": "smoothleft",
        "card_deck": "slideleft",
        "squeeze_slide": "squeezeh",
        "whip_pan": "slideleft",
        "soft_linear_wipe": "wipeleft",
        "diagonal_soft_wipe": "diagtl",
        "split_reveal": "horzopen",
        "radial_reveal": "circleopen",
        "subtle_zoom_dissolve": "zoomin",
        "zoom_out_reveal": "fade",
        "blur_dissolve": "hblur",
        "directional_blur": "fade",
        "micro_tilt": "fade",
        "clean_rgb_glitch": "fade",
    }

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
    ) -> str:
        """Buduje filtr FFmpeg normalizujący lektora (48kHz Stereo) i opcjonalny sidechain ducking muzyki."""
        voice_norm = f"[{voice_input}]aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo"
        if music_input is None:
            return f"{voice_norm}[aout]"

        duck_pct = max(5, min(60, int(ducking_level_pct)))
        music_norm = f"[{music_input}]aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo"
        if audio_ducking:
            idle_vol = max(0.22, min(0.55, (duck_pct / 100.0) * 1.8))
            ratio = max(3.0, min(14.0, (100.0 / max(8.0, float(duck_pct))) * 1.4))
            return (
                f"{voice_norm},asplit=2[voice_main][voice_sc];"
                f"{music_norm},volume={idle_vol:.2f}[bg_pre];"
                f"[bg_pre][voice_sc]sidechaincompress=threshold=0.02:ratio={ratio:.1f}:attack=25:release=350:makeup=1[bg_ducked];"
                f"[voice_main][bg_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,alimiter=limit=0.95[aout]"
            )

        fixed_vol = max(0.05, min(0.60, (duck_pct / 100.0) if ducking_level_pct else music_volume))
        return (
            f"{voice_norm}[voice_main];"
            f"{music_norm},volume={fixed_vol:.2f}[bg_fixed];"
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
        transitions: dict[str, Any] | None = None,
    ) -> Path:
        """Generuje plik napisów `.srt` z krótkimi segmentami (max 7 słów) zsynchronizowanymi z audio."""
        entries: list[str] = []
        cursor = 0.0
        cue_idx = 1

        for slide_idx, (visual, audio) in enumerate(zip(visuals, audios)):
            dur = max(1.0, float(audio.duration_sec))
            overlap = transition_overlap(transitions, slide_idx, 30) if slide_idx < len(visuals) - 1 else 0.0
            visible_dur = max(0.1, dur - overlap)
            text = visual.get_subtitle_text()
            segments = self._split_narration_segments(text, max_words_per_cue=7)
            if segments:
                usable_start = cursor + 0.08
                usable_end = max(usable_start + 0.2, cursor + visible_dur - 0.08)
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
            cursor += visible_dur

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
        transitions: dict[str, Any] | None = None,
        audio_ducking: bool = True,
        ducking_level_pct: int = 20,
    ) -> Path:
        """Składa segmenty slajdów, dodaje podkład muzyczny (z sidechain duckingiem), napisy ASS/SRT i eksportuje uniwersalny MP4."""
        if not visuals or len(visuals) != len(audios):
            raise ValueError("Liczba slajdów wizualnych i ścieżek audio musi być zgodna i większa od 0.")

        cfg = self._cfg()
        ffmpeg_bin = self.find_ffmpeg()
        codec = self.active_video_codec()
        fps = int(cfg.get("fps", 30))
        ken_burns = bool(cfg.get("ken_burns_enabled", True))
        zoom_target = float(cfg.get("ken_burns_zoom", 1.08))
        music_volume = float(cfg.get("music_volume", 0.15))
        width, height = resolve_dimensions(aspect_ratio)

        style_cfg = (
            subtitle_style
            if isinstance(subtitle_style, SubtitleStyleConfig)
            else SubtitleStyleConfig(**(subtitle_style or {}))
        )
        below_slide = bool(burn_subtitles and style_cfg.enabled and style_cfg.subtitle_layout == "below_slide")
        slide_h = (int(round(height * 0.84)) // 2) * 2

        work_dir.mkdir(parents=True, exist_ok=True)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        if log_cb:
            layout_label = "pod slajdem (bez zasłaniania)" if below_slide else "klasyczny overlay"
            log_cb(f"[FFmpeg] Wybrany enkoder wideo: {codec} ({width}x{height} @ {fps}fps, napisy: {layout_label}).")

        segment_paths: list[Path] = []
        total = len(visuals)

        for idx, (visual, audio) in enumerate(zip(visuals, audios), start=1):
            seg_path = work_dir / (f"seg_{idx:03d}_bs.mp4" if below_slide else f"seg_{idx:03d}.mp4")
            legacy_seg_path = work_dir / f"segment_{idx:03d}.mp4"
            duration = max(1.0, float(audio.duration_sec))
            frames = max(fps, int(round(duration * fps)))

            candidates = (seg_path,) if below_slide else (seg_path, legacy_seg_path)
            cached_seg = next(
                (cand for cand in candidates if resume_from_cache and self._is_valid_segment(cand)),
                None,
            )
            if cached_seg is not None:
                segment_paths.append(cached_seg)
                if log_cb:
                    log_cb(f"[Resume] Segment wideo {cached_seg.name} już istnieje — pomijam montaż ({idx}/{total}).")
                continue

            if below_slide:
                if ken_burns:
                    up_w, up_sh = width * 2, slide_h * 2
                    zoom_step = max(0.0003, (zoom_target - 1.0) / frames)
                    vf = (
                        f"scale={up_w}:{up_sh}:force_original_aspect_ratio=decrease,"
                        f"pad={up_w}:{up_sh}:(ow-iw)/2:(oh-ih)/2:color=#090B0F,"
                        f"zoompan=z='min(zoom+{zoom_step:.6f},{zoom_target:.3f})':"
                        f"d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                        f"s={width}x{slide_h}:fps={fps},"
                        f"pad={width}:{height}:0:0:color=#090B0F,"
                        f"format=yuv420p"
                    )
                else:
                    vf = (
                        f"scale={width}:{slide_h}:force_original_aspect_ratio=decrease,"
                        f"pad={width}:{height}:(ow-iw)/2:({slide_h}-ih)/2:color=#090B0F,"
                        f"fps={fps},format=yuv420p"
                    )
            elif ken_burns:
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
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-vf",
                vf,
                "-t",
                f"{duration:.3f}",
                *self._codec_args(codec, fps=fps),
                "-c:a",
                "aac",
                "-profile:a",
                "aac_low",
                "-af",
                "aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo",
                "-b:a",
                "192k",
                "-ar",
                "48000",
                "-ac",
                "2",
                "-pix_fmt",
                "yuv420p",
                "-shortest",
                seg_path.name,
            ]
            await self._run_ffmpeg_with_fallback(cmd, codec=codec, fps=fps, cwd=work_dir, log_cb=log_cb)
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
        if transitions and len(segment_paths) > 1:
            merged_mp4 = await self._render_transitions(
                segment_paths,
                [max(1.0, float(a.duration_sec)) for a in audios],
                transitions,
                work_dir,
                fps,
                log_cb=log_cb,
            )

        srt_path = self.build_srt(visuals, audios, work_dir / "subtitles.srt", aspect_ratio=aspect_ratio, transitions=transitions)
        ass_path = AssSubtitleGenerator.generate_ass(
            visuals=visuals,
            audios=audios,
            ass_path=work_dir / "subtitles.ass",
            style=style_cfg,
            width=width,
            height=height,
            transitions=transitions,
        )
        has_subs = burn_subtitles and style_cfg.enabled and ass_path.exists() and ass_path.stat().st_size > 0
        has_music = music_path is not None and music_path.exists()

        if not has_subs and not has_music:
            await asyncio.to_thread(ensure_universal_mp4, merged_mp4, output_path)
        else:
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
                        transitions=transitions,
                    )
                except Exception as exc:
                    overlay_mov = None
                    if log_cb:
                        log_cb(f"[FFmpeg] Pro HTML Overlay niedostępny ({exc}) — przełączam na silnik .ass.")

            if log_cb:
                extras = []
                if has_music:
                    duck_tag = f"ducking {ducking_level_pct}%" if audio_ducking else "bez duckingu"
                    extras.append(f"podkład '{music_path.name}' ({duck_tag})")
                if has_subs:
                    sub_mode = "Pro HTML Overlay" if overlay_mov else "ASS"
                    extras.append(f"napisy {sub_mode} ({style_cfg.preset_id}, {style_cfg.subtitle_layout})")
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
            music_idx = "2:a" if (overlay_mov is not None and has_music) else ("1:a" if has_music else None)
            audio_filter = self._build_audio_mix_filter(
                "0:a",
                music_idx,
                music_volume=music_volume,
                audio_ducking=audio_ducking,
                ducking_level_pct=ducking_level_pct,
            )

            if overlay_mov is not None:
                video_filter = "[0:v][1:v]overlay=0:0:eof_action=pass[vout]"
            elif has_subs:
                video_filter = f"[0:v]ass='{escaped_ass}',format=yuv420p[vout]"
            else:
                video_filter = "[0:v]format=yuv420p[vout]"

            final_cmd.extend(
                [
                    "-filter_complex",
                    f"{video_filter};{audio_filter}",
                    "-map",
                    "[vout]",
                    "-map",
                    "[aout]",
                    *self._codec_args(codec, fps=fps),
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
                    str(output_path.resolve()),
                ]
            )
            await self._run_ffmpeg_with_fallback(final_cmd, codec=codec, fps=fps, cwd=work_dir, log_cb=log_cb)

        probe = self._probe_media_streams(output_path)
        if probe and (
            probe.get("video_codec") != "h264"
            or probe.get("pix_fmt") != "yuv420p"
            or probe.get("audio_codec") != "aac"
            or str(probe.get("sample_rate")) != "48000"
            or int(probe.get("channels") or 0) != 2
        ):
            await asyncio.to_thread(ensure_universal_mp4, output_path, output_path)
            probe = self._probe_media_streams(output_path)

        if log_cb:
            if probe:
                ch_label = "stereo" if probe.get("channels") == 2 else f"{probe.get('channels')}ch"
                log_cb(
                    f"[FFmpeg][ffprobe] Zweryfikowano MP4: wideo={probe.get('video_codec')} {probe.get('pix_fmt')} "
                    f"| audio={probe.get('audio_codec')} {probe.get('sample_rate')}Hz {ch_label}"
                )
            log_cb(f"[FFmpeg] Ukończono eksport wideo: {output_path.name}.")
        return output_path

    async def _render_transitions(
        self,
        segments: list[Path],
        durations: list[float],
        config: dict[str, Any],
        work_dir: Path,
        fps: int,
        log_cb: Callable[[str], None] | None = None,
    ) -> Path:
        """Łączy klipy przez `xfade`/`acrossfade` dla pełnej biblioteki 25 przejść z bezpiecznym fallbackiem."""
        if config.get("enabled") is False:
            return work_dir / "merged_raw.mp4"
        ffmpeg = self.find_ffmpeg()
        mapping = self.TRANSITION_XFADE_MAP
        pair_cfg = config.get("pairs") if isinstance(config.get("pairs"), dict) else {}
        default_type = str(config.get("default_type") or "cross_dissolve")
        default_duration = max(0.2, min(1.0, float(config.get("duration", 0.4))))
        normalized_pairs: dict[str, dict[str, Any]] = {}
        for idx in range(len(segments) - 1):
            pair = pair_cfg.get(str(idx), pair_cfg.get(idx, {})) or {}
            kind = str(pair.get("type") or default_type)
            if kind == "default":
                kind = default_type
            try:
                duration = max(0.2, min(1.0, float(pair.get("duration", default_duration))))
            except (TypeError, ValueError):
                duration = default_duration
            normalized_pairs[str(idx)] = {**pair, "type": kind, "duration": duration}
        pair_cfg = normalized_pairs

        def _build_cmd(force_fade: bool = False) -> Path | tuple[list[str], Path]:
            graph: list[str] = []
            windows: list[tuple[str, float, float]] = []
            elapsed = durations[0]
            video_label, audio_label = "0:v", "0:a"
            cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
            for segment in segments:
                cmd.extend(["-i", str(segment.resolve())])
            for idx in range(len(segments) - 1):
                pair = pair_cfg.get(str(idx), {})
                kind = str(pair.get("type") or default_type)
                if kind == "none":
                    vout, aout = f"vx{idx+1}", f"ax{idx+1}"
                    graph.append(f"[{video_label}][{idx+1}:v]concat=n=2:v=1:a=0[{vout}]")
                    graph.append(f"[{audio_label}][{idx+1}:a]concat=n=2:v=0:a=1[{aout}]")
                    elapsed += durations[idx + 1]
                else:
                    overlap = max(1.0 / max(1, fps), min(1.0, float(pair.get("duration", default_duration))))
                    xfade_type = "fade" if force_fade else mapping.get(kind, "fade")
                    offset = max(0.0, elapsed - overlap)
                    windows.append((kind, offset, overlap))
                    vout, aout = f"vx{idx+1}", f"ax{idx+1}"
                    graph.append(
                        f"[{video_label}][{idx+1}:v]xfade=transition={xfade_type}:duration={overlap:.4f}:offset={offset:.4f}[{vout}]"
                    )
                    graph.append(f"[{audio_label}][{idx+1}:a]acrossfade=d={overlap:.4f}:c1=tri:c2=tri[{aout}]")
                    elapsed = elapsed + durations[idx + 1] - overlap
                video_label, audio_label = vout, aout

            if not force_fade:
                post_effects = {
                    "blur_dissolve": ("vblur", "gblur=sigma=8"),
                    "additive_dissolve": ("vadd", "eq=brightness=0.14:contrast=1.08"),
                    "whip_pan": ("vwhip", "gblur=sigma=14:sigmaV=0.5"),
                    "directional_blur": ("vdblur", "gblur=sigma=12:sigmaV=0.5"),
                    "luma_fade": ("vluma", "eq=gamma=1.18:contrast=1.08"),
                    "subtle_light_leak": ("vleak", "colorbalance=rs=0.22:gs=0.10:bs=-0.08,eq=brightness=0.10"),
                    "brand_color_dip": ("vbrand", "colorbalance=bs=0.28:bm=0.18:gs=-0.05:rs=-0.10"),
                    "clean_rgb_glitch": ("vrgb", "rgbashift=rh=7:bh=-7:rv=1:bv=-1"),
                }
                for effect_kind, (out_lbl, filt_expr) in post_effects.items():
                    matching = [(o, d) for k, o, d in windows if k == effect_kind]
                    if matching:
                        gates = "+".join(f"between(t,{o:.4f},{o + d:.4f})" for o, d in matching)
                        parts = [p.strip() for p in filt_expr.split(",")]
                        gated = ",".join(f"{p}:enable='{gates}'" for p in parts)
                        graph.append(f"[{video_label}]{gated}[{out_lbl}]")
                        video_label = out_lbl

                for t_idx, (k, o, d) in enumerate(windows):
                    if k == "micro_tilt":
                        out_lbl = f"vtilt{t_idx}"
                        graph.append(
                            f"[{video_label}]rotate='0.06*sin(PI*(t-{o:.4f})/{d:.4f})':fillcolor=#090B0F:enable='between(t,{o:.4f},{o + d:.4f})'[{out_lbl}]"
                        )
                        video_label = out_lbl

            out = work_dir / "transitioned.mp4"
            cmd.extend([
                "-filter_complex", ";".join(graph),
                "-map", f"[{video_label}]",
                "-map", f"[{audio_label}]",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(fps),
                "-c:a", "aac", "-profile:a", "aac_low", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                "-movflags", "+faststart", str(out),
            ])
            return cmd, out

        cmd, out = _build_cmd(force_fade=False)
        try:
            await self._run_ffmpeg(cmd, cwd=work_dir)
            return out
        except RuntimeError as exc:
            if log_cb:
                log_cb(f"[FFmpeg] Ostrzeżenie przejść ({exc}) — przełączam bezpiecznie na standardowe Cross Dissolve.")
            fallback_cmd, fallback_out = _build_cmd(force_fade=True)
            try:
                await self._run_ffmpeg(fallback_cmd, cwd=work_dir)
                return fallback_out
            except RuntimeError as fb_exc:
                if log_cb:
                    log_cb(f"[FFmpeg] Fallback Cross Dissolve nie powiódł się ({fb_exc}) — używam czystych cięć.")
                return work_dir / "merged_raw.mp4"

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
