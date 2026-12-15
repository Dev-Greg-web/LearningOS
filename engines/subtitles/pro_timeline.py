"""
Cel pliku:
    Budowa osi czasu i ramek słów/fraz (`build_timeline_frames`) dla silnika Pro HTML Subtitle Renderer.

Format danych wejściowych:
    `visuals`, `audios`, `SubtitleStyleConfig` oraz czas przejścia `transition_sec`.

Format danych wyjściowych:
    Lista słowników opisujących okna czasowe napisów i podświetlenia aktywnych słów.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import re
from typing import Any

from engines.base import AudioAsset, VisualAsset
from engines.subtitles.ass_generator import (
    AssSubtitleGenerator,
    SubtitleStyleConfig,
    clean_subtitle_punctuation,
    fix_polish_orphans,
)
from engines.transition_timing import transition_overlap


class ProTimelineMixin:
    """Oblicza okna czasowe fraz i pojedynczych słów pod render HTML5/CSS."""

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
