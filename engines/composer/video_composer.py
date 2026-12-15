"""
Cel pliku:
    Główna metoda `compose()` orkiestrująca Ken Burns, przejścia, napisy ASS/Pro HTML i finalne kodowanie MP4.

Format danych wejściowych:
    Slajdy `VisualAsset`, audio `AudioAsset`, ścieżka wyjściowa i styl napisów/przejść.

Format danych wyjściowych:
    Gotowy uniwersalny plik `.mp4` (`H.264 yuv420p` + `AAC-LC 48000 Hz Stereo 192k` + `+faststart`).

Klucze używane z `config.json`:
    `composer.*`.
"""

from __future__ import annotations

import asyncio

from pathlib import Path
from typing import Any, Callable

from engines.base import AudioAsset, VisualAsset, resolve_dimensions
from engines.composer.smart_transitions import resolve_smart_transitions
from engines.composer.universal_media import ensure_universal_mp4
from engines.subtitles.ass_generator import AssSubtitleGenerator, SubtitleStyleConfig
from engines.subtitles.pro_renderer import ProSubtitleRenderer
from engines.transition_timing import transition_overlap


class FFmpegVideoComposerMixin:
    """Główny proces kompozycji wideo `FFmpegComposer.compose()`."""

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

            has_comic_focus = isinstance(getattr(visual, "focus_box", None), list) and len(visual.focus_box or []) == 4
            if below_slide:
                if ken_burns:
                    up_w, up_sh = width * 2, slide_h * 2
                    zoom_step = max(0.0003, (zoom_target - 1.0) / frames)
                    if has_comic_focus:
                        fx, fy, fw, fh = [float(v) for v in visual.focus_box]
                        cx = min(0.85, max(0.15, fx + fw / 2.0))
                        cy = min(0.85, max(0.15, fy + fh / 2.0))
                        x_expr = f"max(0,min(iw-iw/zoom,(iw/2+(iw*{cx:.4f}-iw/2)*(on/{frames}))-(iw/zoom/2)))"
                        y_expr = f"max(0,min(ih-ih/zoom,(ih/2+(ih*{cy:.4f}-ih/2)*(on/{frames}))-(ih/zoom/2)))"
                    else:
                        x_expr = "iw/2-(iw/zoom/2)"
                        y_expr = "ih/2-(ih/zoom/2)"
                    vf = (
                        f"scale={up_w}:{up_sh}:force_original_aspect_ratio=decrease,"
                        f"pad={up_w}:{up_sh}:(ow-iw)/2:(oh-ih)/2:color=#090B0F,"
                        f"zoompan=z='min(zoom+{zoom_step:.6f},{zoom_target:.3f})':"
                        f"d={frames}:x='{x_expr}':y='{y_expr}':"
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
            elif ken_burns and has_comic_focus:
                # Kadr komiksu: dopasowanie bez przycinania brzegów + płynny najazd na aktywny obszar focus_box
                up_w, up_h = width * 2, height * 2
                comic_zoom = max(zoom_target, 1.14)
                zoom_step = max(0.0004, (comic_zoom - 1.0) / frames)
                fx, fy, fw, fh = [float(v) for v in visual.focus_box]
                cx = min(0.85, max(0.15, fx + fw / 2.0))
                cy = min(0.85, max(0.15, fy + fh / 2.0))
                x_expr = f"max(0,min(iw-iw/zoom,(iw/2+(iw*{cx:.4f}-iw/2)*(on/{frames}))-(iw/zoom/2)))"
                y_expr = f"max(0,min(ih-ih/zoom,(ih/2+(ih*{cy:.4f}-ih/2)*(on/{frames}))-(ih/zoom/2)))"
                vf = (
                    f"scale={up_w}:{up_h}:force_original_aspect_ratio=decrease,"
                    f"pad={up_w}:{up_h}:(ow-iw)/2:(oh-ih)/2:color=#090B0F,"
                    f"zoompan=z='min(zoom+{zoom_step:.6f},{comic_zoom:.3f})':"
                    f"d={frames}:x='{x_expr}':y='{y_expr}':"
                    f"s={width}x{height}:fps={fps},"
                    f"format=yuv420p"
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
            elif has_comic_focus:
                vf = (
                    f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                    f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=#090B0F,"
                    f"fps={fps},format=yuv420p"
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
        effective_transitions = (
            resolve_smart_transitions(visuals, audios, transitions, log_cb=log_cb)
            if transitions and len(segment_paths) > 1
            else transitions
        )
        if effective_transitions and len(segment_paths) > 1:
            merged_mp4 = await self._render_transitions(
                segment_paths,
                [max(1.0, float(a.duration_sec)) for a in audios],
                effective_transitions,
                work_dir,
                fps,
                log_cb=log_cb,
            )

        srt_path = self.build_srt(visuals, audios, work_dir / "subtitles.srt", aspect_ratio=aspect_ratio, transitions=effective_transitions)
        ass_path = AssSubtitleGenerator.generate_ass(
            visuals=visuals,
            audios=audios,
            ass_path=work_dir / "subtitles.ass",
            style=style_cfg,
            width=width,
            height=height,
            transitions=effective_transitions,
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
                        transitions=effective_transitions,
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
            seg_durations = [max(1.0, float(a.duration_sec)) for a in audios]
            total_overlap = sum(
                transition_overlap(effective_transitions, i, fps)
                for i in range(max(0, len(seg_durations) - 1))
            )
            total_duration_sec = max(1.0, sum(seg_durations) - total_overlap)
            audio_filter = self._build_audio_mix_filter(
                "0:a",
                music_idx,
                music_volume=music_volume,
                audio_ducking=audio_ducking,
                ducking_level_pct=ducking_level_pct,
                total_duration_sec=total_duration_sec,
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
