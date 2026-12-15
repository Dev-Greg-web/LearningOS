"""
Cel pliku:
    Łączenie segmentów slajdów z wybranymi przejściami `xfade` (biblioteka 25 przejść) w FFmpeg.

Format danych wejściowych:
    Lista ścieżek segmentów, czasów trwania, lista przejść per para slajdów oraz parametry wyjścia.

Format danych wyjściowych:
    Złożony strumień wideo `concat_video` z nałożonymi przejściami i zsynchronizowanym audio.

Klucze używane z `config.json`:
    `composer.fps`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from engines.transition_timing import transition_overlap


class FFmpegTransitionsMixin:
    """Renderowanie przejść `xfade` między slajdami w FFmpeg."""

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

