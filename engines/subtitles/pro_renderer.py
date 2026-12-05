"""
Cel pliku:
    Silnik renderowania napisów 1:1 („Pro Engine HTML/CSS Overlay”): wykorzystuje
    ten sam układ HTML5/CSS co Live Preview (przez bezgłowy Chromium/Playwright
    z przezroczystym tłem `omit_background=True`), aby wygenerować przezroczystą
    warstwę napisów w docelowej rozdzielczości wideo z pełnym wsparciem dla:
    gradientów tekstu, wielowarstwowego Neon Glow, Active Word Pill, Tracking,
    zaokrąglonych boxów, własnych fontów z `assets/fonts/` oraz krzywych
    animacji (`ease-out`, `spring_overshoot`, `linear`).

Format danych wejściowych:
    - `visuals` (`list[VisualAsset]`), `audios` (`list[AudioAsset]`), `SubtitleStyleConfig`,
      docelowy `work_dir`, wymiary (`width`, `height`), `fps` oraz opcjonalny `fonts_dir`.

Format danych wyjściowych:
    - Przezroczysty plik wideo RGBA (`subtitles_overlay.mov`) gotowy do nałożenia
      w FFmpeg filtrem `[0:v][1:v]overlay=0:0:eof_action=pass[vout]`.

Klucze używane z `config.json`:
    - Brak (parametry stylu przekazywane przez `SubtitleStyleConfig`).
"""

from __future__ import annotations

import asyncio
import html
import json
import math
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from engines.base import AudioAsset, VisualAsset
from engines.transition_timing import transition_overlap
from engines.subtitles.ass_generator import (
    AssSubtitleGenerator,
    SubtitleStyleConfig,
    clean_subtitle_punctuation,
    fix_polish_orphans,
)

FONT_EXTS = {".ttf", ".otf", ".woff2"}


class ProSubtitleRenderer:
    """Renderuje napisy 1:1 przez HTML5/CSS w bezgłowym Chromium na przezroczystą warstwę RGBA."""

    @staticmethod
    def discover_custom_fonts(fonts_dir: Path | None = None) -> list[dict[str, str]]:
        """Skanuje folder `assets/fonts/` w poszukiwaniu własnych fontów `.ttf`/`.otf`/`.woff2`."""
        target_dir = fonts_dir or (Path(__file__).resolve().parents[2] / "assets" / "fonts")
        if not target_dir.exists() or not target_dir.is_dir():
            return []
        fonts: list[dict[str, str]] = []
        for item in sorted(target_dir.iterdir()):
            if not item.is_file() or item.suffix.lower() not in FONT_EXTS:
                continue
            family = item.stem.replace("_", " ").strip()
            fonts.append(
                {
                    "family": family,
                    "filename": item.name,
                    "url": f"/fonts/{item.name}",
                    "path": str(item.resolve()),
                }
            )
        return fonts

    EASING_BEZIER_MAP: dict[str, tuple[float, float, float, float]] = {
        "ease-out": (0.16, 1.0, 0.3, 1.0),
        "spring_overshoot": (0.34, 1.56, 0.64, 1.0),
        "ease_out_expo": (0.16, 1.0, 0.3, 1.0),
        "ease_in_out_expo": (0.87, 0.0, 0.13, 1.0),
        "ease_out_quint": (0.22, 1.0, 0.36, 1.0),
        "ease_in_out_cubic": (0.65, 0.0, 0.35, 1.0),
        "snappy_ui": (0.2, 0.9, 0.2, 1.0),
        "back_out_soft": (0.34, 1.35, 0.64, 1.0),
        "back_in_out": (0.68, -0.55, 0.265, 1.55),
        "anticipate_in": (0.36, 0.0, 0.66, -0.56),
        "whip_pan": (0.95, 0.05, 0.15, 0.95),
    }

    @staticmethod
    def _cubic_bezier_y(x1: float, y1: float, x2: float, y2: float, t: float) -> float:
        """Rozwiązuje krzywą Beziera `cubic-bezier(x1, y1, x2, y2)` dla czasu `t` w [0, 1]."""
        u_target = max(0.0, min(1.0, float(t)))
        if u_target <= 0.0:
            return 0.0
        if u_target >= 1.0:
            return 1.0

        def _sample(a1: float, a2: float, s: float) -> float:
            return ((1.0 - 3.0 * a2 + 3.0 * a1) * s + (3.0 * a2 - 6.0 * a1)) * s * s + 3.0 * a1 * s

        def _slope(a1: float, a2: float, s: float) -> float:
            return 3.0 * (1.0 - 3.0 * a2 + 3.0 * a1) * s * s + 2.0 * (3.0 * a2 - 6.0 * a1) * s + 3.0 * a1

        s = u_target
        for _ in range(6):
            err = _sample(x1, x2, s) - u_target
            if abs(err) < 1e-6:
                return _sample(y1, y2, s)
            d = _slope(x1, x2, s)
            if abs(d) < 1e-6:
                break
            s = max(0.0, min(1.0, s - err / d))

        lo, hi = 0.0, 1.0
        for _ in range(14):
            mid = 0.5 * (lo + hi)
            val = _sample(x1, x2, mid)
            if abs(val - u_target) < 1e-6:
                s = mid
                break
            if val < u_target:
                lo = mid
            else:
                hi = mid
            s = mid
        return _sample(y1, y2, s)

    @classmethod
    def evaluate_easing(
        cls,
        easing: str,
        t: float,
        custom_bezier: list[float] | None = None,
    ) -> float:
        """Oblicza postęp animacji dla nazwanych krzywych, `steps_retro` lub `custom_spline`."""
        u = max(0.0, min(1.0, float(t)))
        if easing == "linear":
            return u
        if easing == "steps_retro":
            if u >= 1.0:
                return 1.0
            return math.floor(u * 6.0) / 6.0
        if easing == "custom_spline":
            pts = custom_bezier if (isinstance(custom_bezier, (list, tuple)) and len(custom_bezier) == 4) else [0.25, 1.0, 0.5, 1.0]
            x1 = max(0.0, min(1.0, float(pts[0])))
            y1 = max(-0.6, min(1.6, float(pts[1])))
            x2 = max(0.0, min(1.0, float(pts[2])))
            y2 = max(-0.6, min(1.6, float(pts[3])))
            return cls._cubic_bezier_y(x1, y1, x2, y2, u)
        if easing in cls.EASING_BEZIER_MAP:
            x1, y1, x2, y2 = cls.EASING_BEZIER_MAP[easing]
            return cls._cubic_bezier_y(x1, y1, x2, y2, u)
        return cls._cubic_bezier_y(0.16, 1.0, 0.3, 1.0, u)

    @staticmethod
    def _hex_to_rgba(hex_color: str, opacity_pct: float = 100.0) -> str:
        clean = (hex_color or "#000000").strip().lstrip("#")
        if len(clean) == 3:
            clean = "".join(c * 2 for c in clean)
        if len(clean) != 6:
            clean = "000000"
        r = int(clean[0:2], 16)
        g = int(clean[2:4], 16)
        b = int(clean[4:6], 16)
        a = max(0.0, min(1.0, float(opacity_pct) / 100.0))
        return f"rgba({r}, {g}, {b}, {a:.3f})"

    @classmethod
    def build_timeline_frames(
        cls,
        visuals: list[VisualAsset],
        audios: list[AudioAsset],
        style: SubtitleStyleConfig,
        word_timings: list[list[dict[str, Any]]] | None = None,
        transitions: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Tworzy sekwencję klatek czasowych (puste przerwy + animacje wejścia/wyjścia + Karaoke)."""
        frames: list[dict[str, Any]] = []
        cursor = 0.0
        max_words = max(1, int(style.max_words_per_caption))
        in_dur = 0.22 if style.animation != "none" else 0.0
        out_dur = 0.15 if style.exit_animation != "none" else 0.0
        in_steps = 5 if in_dur > 0 else 0
        out_steps = 4 if out_dur > 0 else 0
        base_tracking = float(style.tracking)

        def _make_frame(
            state_key: str,
            words_list: list[str],
            active_idx: int,
            in_prog: float,
            duration: float,
            pose: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            p = pose or {}
            return {
                "state_key": state_key,
                "words": words_list,
                "active_idx": active_idx,
                "in_prog": round(float(in_prog), 3),
                "opacity": round(float(p.get("opacity", 1.0)), 3),
                "scale": round(float(p.get("scale", 1.0)), 3),
                "scale_y": round(float(p.get("scale_y", 1.0)), 3),
                "offset_x": round(float(p.get("offset_x", 0.0)), 2),
                "offset_y": round(float(p.get("offset_y", 0.0)), 2),
                "offset_y_pct": round(float(p.get("offset_y_pct", 0.0)), 2),
                "rotate_deg": round(float(p.get("rotate_deg", 0.0)), 2),
                "rotate_x_deg": round(float(p.get("rotate_x_deg", 0.0)), 2),
                "skew_x_deg": round(float(p.get("skew_x_deg", 0.0)), 2),
                "blur": round(float(p.get("blur", 0.0)), 2),
                "clip_path": str(p.get("clip_path", "none")),
                "letter_spacing_em": round(float(p.get("letter_spacing_em", base_tracking)), 4),
                "duration": duration,
            }

        for idx, (visual, audio) in enumerate(zip(visuals, audios)):
            dur = max(1.0, float(audio.duration_sec))
            if idx < len(visuals) - 1:
                dur = max(0.1, dur - transition_overlap(transitions, idx))
            sub_txt = visual.get_subtitle_text()
            if style.clean_punctuation:
                sub_txt = clean_subtitle_punctuation(sub_txt)
            raw_text = fix_polish_orphans(sub_txt)
            if style.all_caps:
                raw_text = raw_text.upper()
            words = [w for w in re.split(r"[ \t\r\n]+", raw_text.strip()) if w]
            if not words:
                frames.append(_make_frame("blank", [], -1, 1.0, dur, {"opacity": 0.0}))
                cursor += dur
                continue

            slide_timings = word_timings[idx] if (word_timings and idx < len(word_timings)) else None
            usable_start = cursor + 0.06
            usable_end = max(usable_start + 0.3, cursor + dur - 0.06)
            if usable_start > cursor:
                frames.append(_make_frame("blank", [], -1, 1.0, usable_start - cursor, {"opacity": 0.0}))

            word_windows = AssSubtitleGenerator._build_word_windows(
                words, usable_start, usable_end, provided_timings=slide_timings
            )

            for g_start_idx in range(0, len(word_windows), max_words):
                group = word_windows[g_start_idx : g_start_idx + max_words]
                grp_words = [w[0] for w in group]
                grp_start = group[0][1]
                grp_end = group[-1][2]
                grp_span = max(0.12, grp_end - grp_start)

                eff_in = min(in_dur, grp_span * 0.28) if in_steps else 0.0
                eff_out = min(out_dur, grp_span * 0.22) if out_steps else 0.0

                def _anim_pose(kind: str, prog: float, is_exit: bool) -> dict[str, Any]:
                    e = cls.evaluate_easing(style.easing, prog, style.custom_bezier)
                    e_01 = max(0.0, min(1.0, e))
                    pose: dict[str, Any] = {
                        "opacity": 1.0,
                        "scale": 1.0,
                        "scale_y": 1.0,
                        "offset_x": 0.0,
                        "offset_y": 0.0,
                        "offset_y_pct": 0.0,
                        "rotate_deg": 0.0,
                        "rotate_x_deg": 0.0,
                        "skew_x_deg": 0.0,
                        "blur": 0.0,
                        "clip_path": "none",
                        "letter_spacing_em": base_tracking,
                    }
                    if is_exit:
                        e_inv = max(0.0, min(1.0, 1.0 - e))
                        if kind == "fade":
                            pose["opacity"] = e_inv
                        elif kind == "blur_out":
                            pose["opacity"] = e_inv
                            pose["blur"] = max(0.0, 12.0 * e)
                        elif kind in ("pop_out", "zoom_out_vanish"):
                            pose["opacity"] = e_inv
                            pose["scale"] = 1.0 - 0.25 * e
                        elif kind == "zoom_in_out":
                            pose["opacity"] = e_inv
                            pose["scale"] = 1.0 + 0.30 * e
                        elif kind in ("slide_up", "slide_up_out"):
                            pose["opacity"] = e_inv
                            pose["offset_y"] = (-32.0 if kind == "slide_up" else -28.0) * e
                        elif kind == "slide_down":
                            pose["opacity"] = e_inv
                            pose["offset_y"] = 32.0 * e
                        elif kind == "mask_hide_down":
                            pose["clip_path"] = f"inset({max(0.0, min(100.0, 100.0 * e)):.1f}% 0 0 0)"
                            pose["offset_y_pct"] = 40.0 * e
                        elif kind == "mask_hide_right":
                            pose["clip_path"] = f"inset(0 0 0 {max(0.0, min(100.0, 100.0 * e)):.1f}%)"
                        elif kind == "flip_3d_out":
                            pose["opacity"] = e_inv
                            pose["rotate_x_deg"] = 75.0 * e
                        elif kind == "tracking_disperse":
                            pose["opacity"] = e_inv
                            pose["letter_spacing_em"] = base_tracking + (0.40 - base_tracking) * e
                        elif kind == "glitch_out":
                            if e <= 0.45:
                                p = max(0.0, e / 0.45)
                                pose["opacity"] = 1.0 - 0.2 * p
                                pose["skew_x_deg"] = -18.0 * p
                                pose["offset_x"] = 8.0 * p
                            else:
                                p = min(1.0, (e - 0.45) / 0.55)
                                pose["opacity"] = max(0.0, 0.8 * (1.0 - p))
                                pose["skew_x_deg"] = -18.0 + 30.0 * p
                                pose["offset_x"] = 8.0 * (1.0 - p)
                        elif kind == "drop_gravity":
                            pose["opacity"] = e_inv
                            pose["offset_y"] = 32.0 * e
                            pose["rotate_deg"] = 3.0 * e
                        return pose

                    if kind == "fade":
                        pose["opacity"] = e_01
                    elif kind == "pop_bounce":
                        pose["opacity"] = min(1.0, prog * 1.8)
                        pose["scale"] = 0.72 + 0.28 * e
                    elif kind == "slide_up":
                        pose["opacity"] = min(1.0, prog * 1.5)
                        pose["offset_y"] = 34.0 * (1.0 - e)
                    elif kind == "slide_down":
                        pose["opacity"] = min(1.0, prog * 1.5)
                        pose["offset_y"] = -34.0 * (1.0 - e)
                    elif kind == "blur_in":
                        pose["opacity"] = e_01
                        pose["blur"] = max(0.0, 10.0 * (1.0 - e))
                    elif kind == "mask_reveal_up":
                        pose["clip_path"] = f"inset({max(0.0, min(100.0, 100.0 * (1.0 - e))):.1f}% 0 0 0)"
                        pose["offset_y_pct"] = 40.0 * (1.0 - e)
                    elif kind == "mask_reveal_left":
                        pose["clip_path"] = f"inset(0 {max(0.0, min(100.0, 100.0 * (1.0 - e))):.1f}% 0 0)"
                    elif kind == "zoom_in_cinema":
                        pose["opacity"] = e_01
                        pose["scale"] = 0.85 + 0.15 * e
                    elif kind == "zoom_out_punch":
                        pose["opacity"] = min(1.0, prog * 2.0)
                        pose["scale"] = 1.35 - 0.35 * e
                    elif kind == "flip_3d_x":
                        pose["opacity"] = min(1.0, prog * 1.6)
                        pose["rotate_x_deg"] = -75.0 * (1.0 - e)
                    elif kind == "swing_in":
                        pose["opacity"] = min(1.0, prog * 1.6)
                        pose["rotate_deg"] = -6.0 * (1.0 - e)
                        pose["offset_y"] = 18.0 * (1.0 - e)
                    elif kind == "tracking_expand":
                        pose["opacity"] = e_01
                        pose["letter_spacing_em"] = -0.15 + (base_tracking + 0.15) * e
                    elif kind == "tracking_contract":
                        pose["opacity"] = e_01
                        pose["letter_spacing_em"] = 0.35 + (base_tracking - 0.35) * e
                    elif kind == "glitch_snap":
                        if e <= 0.5:
                            p = max(0.0, e / 0.5)
                            pose["opacity"] = max(0.0, min(1.0, p))
                            pose["skew_x_deg"] = 16.0 - 24.0 * p
                            pose["offset_x"] = -8.0 + 12.0 * p
                        else:
                            p = min(1.0, (e - 0.5) / 0.5)
                            pose["skew_x_deg"] = -8.0 * (1.0 - p)
                            pose["offset_x"] = 4.0 * (1.0 - p)
                    elif kind == "elastic_drop":
                        if e <= 0.65:
                            p = max(0.0, e / 0.65)
                            pose["opacity"] = max(0.0, min(1.0, p))
                            pose["offset_y"] = -32.0 + 36.0 * p
                            pose["scale_y"] = 1.18 + (0.94 - 1.18) * p
                        else:
                            p = min(1.0, (e - 0.65) / 0.35)
                            pose["offset_y"] = 4.0 * (1.0 - p)
                            pose["scale_y"] = 0.94 + (1.0 - 0.94) * p
                    return pose

                def _active_at(ts: float) -> int:
                    if not style.karaoke_enabled:
                        return -1
                    for wi, (_, ws, we) in enumerate(group):
                        if ws <= ts <= we:
                            return wi
                    return len(group) - 1

                cur_t = grp_start
                # 1) Klatki wejścia
                if eff_in > 0:
                    step_d = eff_in / in_steps
                    for s in range(in_steps):
                        prog = (s + 0.5) / in_steps
                        pose = _anim_pose(style.animation, prog, is_exit=False)
                        ai = _active_at(cur_t)
                        frames.append(
                            _make_frame(f"{'|'.join(grp_words)}#{ai}#in{s}", grp_words, ai, prog, step_d, pose)
                        )
                        cur_t += step_d

                # 2) Środek grupy (Karaoke po słowach lub statyczna klatka)
                mid_end = grp_end - eff_out
                if mid_end > cur_t + 0.01:
                    if style.karaoke_enabled:
                        for wi, (_, ws, we) in enumerate(group):
                            seg_s = max(cur_t, ws)
                            seg_e = min(mid_end, we)
                            if seg_e > seg_s + 0.01:
                                frames.append(
                                    _make_frame(f"{'|'.join(grp_words)}#{wi}#mid", grp_words, wi, 1.0, seg_e - seg_s)
                                )
                    else:
                        frames.append(
                            _make_frame(f"{'|'.join(grp_words)}#-1#mid", grp_words, -1, 1.0, mid_end - cur_t)
                        )
                    cur_t = mid_end

                # 3) Klatki wyjścia
                if eff_out > 0 and grp_end > cur_t + 0.01:
                    step_d = (grp_end - cur_t) / out_steps
                    for s in range(out_steps):
                        prog = (s + 0.5) / out_steps
                        pose = _anim_pose(style.exit_animation, prog, is_exit=True)
                        ai = _active_at(cur_t)
                        frames.append(
                            _make_frame(f"{'|'.join(grp_words)}#{ai}#out{s}", grp_words, ai, 1.0, step_d, pose)
                        )
                        cur_t += step_d

            slide_end = cursor + dur
            if slide_end > usable_end:
                frames.append(_make_frame("blank", [], -1, 1.0, slide_end - usable_end, {"opacity": 0.0}))
            cursor = slide_end

        return frames

    @classmethod
    def build_html_document(
        cls,
        style: SubtitleStyleConfig,
        width: int,
        height: int,
        fonts_dir: Path | None = None,
    ) -> str:
        """Buduje dokument HTML5/CSS identyczny z Live Preview dla bezgłowego Chromium."""
        custom_fonts = cls.discover_custom_fonts(fonts_dir)
        font_faces = "\n".join(
            f"@font-face {{ font-family: '{f['family']}'; src: url('{Path(f['path']).resolve().as_uri()}'); font-display: swap; }}"
            for f in custom_fonts
        )

        # Skalowanie rozmiaru czcionki do docelowej rozdzielczości wideo
        scale_factor = min(width, height) / 1080.0
        px_size = max(16, int(round(style.font_size * scale_factor)))
        is_below_slide = getattr(style, "subtitle_layout", "overlay") == "below_slide"
        top_pct = 91.5 if is_below_slide else style.pos_y_pct
        if is_below_slide:
            px_size = min(px_size, max(20, int(round(height * 0.048))))
        stroke_px = round(style.outline_width * scale_factor, 2)

        # Kierunkowy cień + 2-warstwowy Ambient Shadow + wielowarstwowy Neon Glow
        shadows: list[str] = []
        if style.shadow_depth > 0 or style.shadow_distance > 0:
            rad = math.radians(style.shadow_angle)
            dist = style.shadow_distance * scale_factor
            sx = round(math.cos(rad) * dist, 2)
            sy = round(math.sin(rad) * dist, 2)
            blur = round(max(style.shadow_blur, style.shadow_depth) * scale_factor, 2)
            shadows.append(f"{sx}px {sy}px {blur}px {cls._hex_to_rgba(style.shadow_color, 90)}")

        if style.ambient_shadow:
            s1_y = round(2.0 * scale_factor, 2)
            s1_b = round(6.0 * scale_factor, 2)
            s2_y = round(8.0 * scale_factor, 2)
            s2_b = round(24.0 * scale_factor, 2)
            shadows.append(f"0 {s1_y}px {s1_b}px rgba(0, 0, 0, 0.68)")
            shadows.append(f"0 {s2_y}px {s2_b}px rgba(0, 0, 0, 0.45)")

        if style.glow_enabled:
            r1 = round(max(4.0, style.glow_radius * 0.5) * scale_factor, 2)
            r2 = round(max(8.0, style.glow_radius) * scale_factor, 2)
            r3 = round(max(16.0, style.glow_radius * 1.8) * scale_factor, 2)
            alpha_pct = min(100.0, max(20.0, style.glow_intensity * 85.0))
            glow_rgba = cls._hex_to_rgba(style.glow_color, alpha_pct)
            shadows.extend([f"0 0 {r1}px {glow_rgba}", f"0 0 {r2}px {glow_rgba}", f"0 0 {r3}px {glow_rgba}"])

        text_shadow_css = ", ".join(shadows) if shadows else "none"
        box_bg_css = cls._hex_to_rgba(style.box_color, style.box_opacity) if style.box_enabled else "transparent"
        box_pad = f"{int(round(style.box_padding * scale_factor))}px {int(round(style.box_padding * 1.5 * scale_factor))}px" if style.box_enabled else "0"
        box_radius = f"{int(round(style.box_border_radius * scale_factor))}px" if style.box_enabled else "0"
        box_glass_css = (
            "backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px); border: 1px solid rgba(255, 255, 255, 0.16);"
            if (style.box_enabled and style.box_glass)
            else ""
        )

        gradient_css = ""
        if style.color_mode == "gradient":
            gradient_css = (
                f"background-image: linear-gradient({style.gradient_angle}deg, {style.gradient_color_1}, {style.gradient_color_2});"
                "-webkit-background-clip: text; background-clip: text; color: transparent;"
            )

        justify_css = {"left": "flex-start", "right": "flex-end"}.get(style.horizontal_align, "center")

        style_json = json.dumps(
            {
                "activeColor": style.active_word_color,
                "baseColor": style.text_color,
                "activeScale": style.active_word_scale / 100.0,
                "activePill": style.active_word_pill,
                "pillColor": style.active_word_pill_color,
                "pillRadius": int(round(style.active_word_pill_radius * scale_factor)),
                "pillPadX": max(6, int(round(10 * scale_factor))),
                "pillPadY": max(2, int(round(4 * scale_factor))),
                "gradientMode": style.color_mode == "gradient",
                "gradientCss": gradient_css,
                "maxWords": max(1, int(style.max_words_per_caption)),
                "wordStagger": bool(style.word_stagger),
                "activeWordTilt": bool(style.active_word_tilt),
                "dimUpcoming": bool(style.dim_upcoming_words),
                "dimOpacity": round(max(15, min(80, int(style.dim_upcoming_opacity))) / 100.0, 2),
                "smartHighlightNumbers": bool(style.smart_highlight_numbers),
                "numberColor": style.number_highlight_color,
                "numberScale": round(max(100, min(130, int(style.number_highlight_scale))) / 100.0, 2),
                "baseTracking": float(style.tracking),
                "easing": style.easing,
                "customBezier": list(style.custom_bezier),
            }
        )

        google_fonts_url = (
            "https://fonts.googleapis.com/css2?family=Anton&family=Bebas+Neue&"
            "family=Inter:wght@400;600;700;800&family=Montserrat:wght@600;700;800&"
            "family=Poppins:wght@500;600;700;800&display=swap"
        )

        return f"""<!DOCTYPE html>
<html lang="pl">
<head>
  <meta charset="UTF-8" />
  <link href="{html.escape(google_fonts_url)}" rel="stylesheet" />
  <style>
    {font_faces}
    html, body {{
      margin: 0;
      padding: 0;
      width: {width}px;
      height: {height}px;
      background: transparent !important;
      overflow: hidden;
    }}
    #stage {{
      position: relative;
      width: {width}px;
      height: {height}px;
      background: transparent;
    }}
    #caption-wrap {{
      position: absolute;
      left: {style.pos_x_pct:.2f}%;
      top: {top_pct:.2f}%;
      max-width: 90%;
      {'max-height: 15%; overflow: hidden;' if is_below_slide else ''}
      display: inline-flex;
      flex-wrap: wrap;
      justify-content: {justify_css};
      align-items: center;
      column-gap: 0.38em;
      row-gap: 0.18em;
      text-wrap: balance;
      text-align: {style.horizontal_align};
      font-family: '{html.escape(style.font_family)}', 'Montserrat', sans-serif;
      font-weight: {800 if style.bold else 500};
      font-size: {px_size}px;
      letter-spacing: {style.tracking:.3f}em;
      line-height: {style.line_height:.2f};
      color: {style.text_color};
      -webkit-text-stroke: {stroke_px}px {style.outline_color};
      paint-order: stroke fill;
      text-shadow: {text_shadow_css};
      background: {box_bg_css};
      padding: {box_pad};
      border-radius: {box_radius};
      {box_glass_css}
      transform-origin: center center;
    }}
    .karaoke-pill {{
      position: absolute;
      left: 0;
      top: 0;
      z-index: 0;
      pointer-events: none;
      opacity: 0;
      border-radius: {int(round(style.active_word_pill_radius * scale_factor))}px;
      background-color: {style.active_word_pill_color};
    }}
    .w-tok {{
      position: relative;
      z-index: 1;
      display: inline-block;
    }}
    .orphan-pair {{
      position: static;
      display: inline-flex;
      align-items: center;
      gap: 0.35em;
      white-space: nowrap;
    }}
  </style>
</head>
<body>
  <div id="stage">
    <div id="caption-wrap"></div>
  </div>
  <script>
    const CFG = {style_json};
    const NUMBER_TOKEN_RE = /^\\d+([.,]\\d+)?(%|zł|€|\\$|k|m|gb|mb|px|ms|s|h|r)?$/i;
    function isNumToken(w) {{
      const s = String(w || '').trim().replace(/^[^\\p{{L}}\\p{{N}}€$]+|[^\\p{{L}}\\p{{N}}€$%]+$/gu, '');
      return Boolean(s && NUMBER_TOKEN_RE.test(s));
    }}
    window.renderFrame = function(frame) {{
      const el = document.getElementById('caption-wrap');
      if (!frame || !frame.words || frame.words.length === 0 || frame.opacity <= 0.01) {{
        el.style.opacity = '0';
        el.innerHTML = '';
        return;
      }}
      el.style.opacity = String(frame.opacity);
      el.style.filter = frame.blur > 0 ? `blur(${{frame.blur}}px)` : 'none';
      el.style.clipPath = frame.clip_path && frame.clip_path !== 'none' ? frame.clip_path : 'none';
      const lsEm = typeof frame.letter_spacing_em === 'number' ? frame.letter_spacing_em : CFG.baseTracking;
      el.style.letterSpacing = `${{lsEm.toFixed(3)}}em`;

      const txParts = ['translate(-50%, -50%)'];
      if (frame.rotate_x_deg) txParts.push(`perspective(600px) rotateX(${{frame.rotate_x_deg}}deg)`);
      if (frame.offset_x) txParts.push(`translateX(${{frame.offset_x}}px)`);
      const oyCss = frame.offset_y_pct
        ? `calc(${{frame.offset_y || 0}}px + ${{frame.offset_y_pct}}%)`
        : `${{frame.offset_y || 0}}px`;
      if (frame.offset_y || frame.offset_y_pct) txParts.push(`translateY(${{oyCss}})`);
      if (frame.rotate_deg) txParts.push(`rotate(${{frame.rotate_deg}}deg)`);
      if (frame.skew_x_deg) txParts.push(`skewX(${{frame.skew_x_deg}}deg)`);
      if (frame.scale !== undefined && frame.scale !== 1) txParts.push(`scale(${{frame.scale}})`);
      if (frame.scale_y !== undefined && frame.scale_y !== 1) txParts.push(`scaleY(${{frame.scale_y}})`);
      el.style.transform = txParts.join(' ');

      const words = frame.words;
      const inProg = typeof frame.in_prog === 'number' ? frame.in_prog : 1.0;
      const tokensHtml = words.map((word, idx) => {{
        const isActive = idx === frame.active_idx;
        const isUpcoming = CFG.dimUpcoming && frame.active_idx >= 0 && idx > frame.active_idx;
        const dimOpacityCss = isUpcoming ? `opacity: ${{CFG.dimOpacity}};` : 'opacity: 1;';
        const tiltDeg = (isActive && CFG.activeWordTilt) ? (idx % 2 === 0 ? -2 : 2) : 0;

        const parts = String(word).split(/[\\u00A0\\s]+/).filter(Boolean);
        if (parts.length > 1) {{
          const scVal = isActive ? CFG.activeScale : 1;
          const extraMargin = (isActive && scVal > 1.0) ? `margin-inline: ${{((scVal - 1.0) * 0.55).toFixed(3)}}em;` : '';
          let staggerStyle = '';
          if (CFG.wordStagger && inProg < 1.0) {{
            const wp = Math.max(0, Math.min(1, (inProg - idx * 0.14) / 0.55));
            const wy = (1 - wp) * 14;
            staggerStyle = `opacity: ${{(isUpcoming ? wp * CFG.dimOpacity : wp).toFixed(3)}}; transform: translateY(${{wy.toFixed(1)}}px) scale(${{scVal}}) rotate(${{tiltDeg}}deg);`;
          }} else {{
            staggerStyle = `${{dimOpacityCss}} transform: scale(${{scVal}}) rotate(${{tiltDeg}}deg);`;
          }}
          const inner = parts.map((p) => {{
            const numPart = !isActive && CFG.smartHighlightNumbers && isNumToken(p);
            const pColor = isActive
              ? `color: ${{CFG.activeColor}}; -webkit-background-clip: border-box; background-image: none;`
              : (numPart
                ? `color: ${{CFG.numberColor}}; -webkit-background-clip: border-box; background-image: none; display: inline-block; transform: scale(${{CFG.numberScale}});`
                : (CFG.gradientMode ? CFG.gradientCss : `color: ${{CFG.baseColor}};`));
            const ep = p.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
            return `<span style="${{pColor}}">${{ep}}</span>`;
          }}).join('');
          return `<span class="w-tok orphan-pair" data-word-idx="${{idx}}" style="${{extraMargin}} ${{staggerStyle}}">${{inner}}</span>`;
        }}

        const isNumSingle = !isActive && CFG.smartHighlightNumbers && isNumToken(word);
        const colorStyle = isActive
          ? `color: ${{CFG.activeColor}}; -webkit-background-clip: border-box; background-image: none;`
          : (isNumSingle
            ? `color: ${{CFG.numberColor}}; -webkit-background-clip: border-box; background-image: none;`
            : (CFG.gradientMode ? CFG.gradientCss : `color: ${{CFG.baseColor}};`));
        const scVal = isActive ? CFG.activeScale : (isNumSingle ? CFG.numberScale : 1);
        const extraMargin = (scVal > 1.0) ? `margin-inline: ${{((scVal - 1.0) * 0.55).toFixed(3)}}em;` : '';
        let staggerStyle = '';
        if (CFG.wordStagger && inProg < 1.0) {{
          const wp = Math.max(0, Math.min(1, (inProg - idx * 0.14) / 0.55));
          const wy = (1 - wp) * 14;
          staggerStyle = `opacity: ${{(isUpcoming ? wp * CFG.dimOpacity : wp).toFixed(3)}}; transform: translateY(${{wy.toFixed(1)}}px) scale(${{scVal}}) rotate(${{tiltDeg}}deg);`;
        }} else {{
          staggerStyle = `${{dimOpacityCss}} transform: scale(${{scVal}}) rotate(${{tiltDeg}}deg);`;
        }}
        const esc = String(word).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
        return `<span class="w-tok" data-word-idx="${{idx}}" style="${{colorStyle}} ${{extraMargin}} ${{staggerStyle}}">${{esc}}</span>`;
      }}).join('');

      el.innerHTML = `<span class="karaoke-pill"></span>` + tokensHtml;

      const pill = el.querySelector('.karaoke-pill');
      if (pill && CFG.activePill && frame.active_idx >= 0) {{
        const activeEl = el.querySelector(`.w-tok[data-word-idx="${{frame.active_idx}}"]`);
        if (activeEl) {{
          pill.style.opacity = '1';
          pill.style.left = `${{activeEl.offsetLeft - CFG.pillPadX}}px`;
          pill.style.top = `${{activeEl.offsetTop - CFG.pillPadY}}px`;
          pill.style.width = `${{activeEl.offsetWidth + CFG.pillPadX * 2}}px`;
          pill.style.height = `${{activeEl.offsetHeight + CFG.pillPadY * 2}}px`;
          pill.style.backgroundColor = CFG.pillColor;
          pill.style.borderRadius = `${{CFG.pillRadius}}px`;
        }}
      }}
    }};
  </script>
</body>
</html>"""

    @classmethod
    async def render_overlay_video(
        cls,
        visuals: list[VisualAsset],
        audios: list[AudioAsset],
        work_dir: Path,
        style: SubtitleStyleConfig | dict[str, Any] | None = None,
        width: int = 1920,
        height: int = 1080,
        fps: int = 30,
        fonts_dir: Path | None = None,
        log_cb: Callable[[str], None] | None = None,
        transitions: dict[str, Any] | None = None,
    ) -> Path:
        """Renderuje przezroczystą warstwę napisów HTML5/CSS (`.mov` RGBA) gotową pod `overlay` w FFmpeg."""
        from playwright.async_api import async_playwright

        cfg = style if isinstance(style, SubtitleStyleConfig) else SubtitleStyleConfig(**(style or {}))
        frames = cls.build_timeline_frames(visuals, audios, cfg, transitions=transitions)
        overlay_dir = work_dir / "pro_sub_frames"
        overlay_dir.mkdir(parents=True, exist_ok=True)

        html_doc = cls.build_html_document(cfg, width=width, height=height, fonts_dir=fonts_dir)
        html_path = overlay_dir / "renderer.html"
        html_path.write_text(html_doc, encoding="utf-8")

        if log_cb:
            log_cb(f"[ProSubtitles] Renderowanie warstwy 1:1 HTML5/CSS ({len(frames)} klatek czasowych, {width}x{height})...")

        rendered_cache: dict[str, Path] = {}
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
            try:
                await page.goto(html_path.resolve().as_uri(), wait_until="domcontentloaded", timeout=30000)
                try:
                    await page.evaluate("() => document.fonts.ready")
                except Exception:
                    pass

                for frame in frames:
                    key = str(frame["state_key"])
                    if key in rendered_cache:
                        continue
                    png_file = overlay_dir / f"frame_{len(rendered_cache):04d}.png"
                    await page.evaluate("(f) => window.renderFrame(f)", frame)
                    await page.screenshot(path=str(png_file), omit_background=True, full_page=False)
                    rendered_cache[key] = png_file
            finally:
                await browser.close()

        concat_lines: list[str] = []
        last_png: Path | None = None
        for frame in frames:
            png_file = rendered_cache[str(frame["state_key"])]
            dur = max(0.033, float(frame["duration"]))
            concat_lines.append(f"file '{png_file.name}'")
            concat_lines.append(f"duration {dur:.4f}")
            last_png = png_file
        if last_png is not None:
            concat_lines.append(f"file '{last_png.name}'")

        concat_file = overlay_dir / "overlay_concat.txt"
        concat_file.write_text("\n".join(concat_lines), encoding="utf-8")

        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            raise RuntimeError("Nie znaleziono `ffmpeg` w PATH.")

        overlay_mov = work_dir / "subtitles_overlay.mov"
        cmd = [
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
            concat_file.name,
            "-vf",
            f"fps={fps},format=rgba",
            "-c:v",
            "png",
            "-pix_fmt",
            "rgba",
            str(overlay_mov.resolve()),
        ]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=str(overlay_dir),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        if proc.returncode != 0:
            err = (stderr or stdout or b"").decode("utf-8", errors="ignore").strip()
            raise RuntimeError(f"FFmpeg nie złożył warstwy napisów Pro Overlay: {err}")
        return overlay_mov
