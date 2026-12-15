"""
Cel pliku:
    Generator stylizowanych napisów `.ass` (`AssSubtitleGenerator`) z animacjami, Karaoke i obsługą UTF-8.

Format danych wejściowych:
    `SubtitleStyleConfig`, listy `VisualAsset` i `AudioAsset`, opcjonalne timestampy słów i rozdzielczość.

Format danych wyjściowych:
    Kompletny plik `.ass` oraz re-eksport modeli i presetów z `models.py` i `presets.py`.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from engines.base import AudioAsset, VisualAsset
from engines.subtitles.models import (  # noqa: F401
    _NUMBER_TOKEN_RE,
    _POLISH_ORPHAN_RE,
    SubtitleStyleConfig,
    _normalize_hex,
    clean_subtitle_punctuation,
    fix_polish_orphans,
    hex_to_ass_bgr,
    hex_to_ass_color,
    is_number_highlight_token,
    wrap_caption_two_lines,
)
from engines.subtitles.presets import BUILTIN_SUBTITLE_PRESETS, SubtitlePresetStore  # noqa: F401
from engines.transition_timing import transition_overlap

class AssSubtitleGenerator:
    """Tworzy kompletne napisy `.ass` ze stylami, animacjami i Karaoke."""

    @staticmethod
    def format_ass_timestamp(seconds: float) -> str:
        """Formatuje sekundy do formatu ASS `H:MM:SS.cs` (setne sekundy)."""
        cs_total = max(0, int(round(seconds * 100)))
        hours = cs_total // 360_000
        minutes = (cs_total % 360_000) // 6000
        secs = (cs_total % 6000) // 100
        centis = cs_total % 100
        return f"{hours}:{minutes:02d}:{secs:02d}.{centis:02d}"

    @staticmethod
    def resolve_alignment(vertical: str, horizontal: str) -> int:
        """Mapuje układ pionowy/poziomy na numer wyrównania ASS (1–9)."""
        h_offset = {"left": 1, "center": 2, "right": 3}.get(horizontal, 2)
        v_base = {"bottom": 0, "middle": 3, "top": 6}.get(vertical, 0)
        return v_base + h_offset

    @staticmethod
    def _escape_ass_text(text: str) -> str:
        return (text or "").replace("{", "(").replace("}", ")").replace("\n", r"\N")

    @staticmethod
    def _animation_tags(
        cfg: SubtitleStyleConfig,
        width: int,
        height: int,
        margin_v: int,
    ) -> str:
        anim = cfg.animation
        if anim == "fade":
            return r"\fad(180,150)"
        if anim == "pop_bounce":
            return r"\fscx75\fscy75\t(0,110,\fscx110\fscy110)\t(110,180,\fscx100\fscy100)"
        if anim == "blur_in":
            return r"\blur8\t(0,180,\blur0)"
        if anim == "zoom_in_cinema":
            return r"\fscx85\fscy85\fad(180,120)\t(0,220,\fscx100\fscy100)"
        if anim == "zoom_out_punch":
            return r"\fscx135\fscy135\fad(140,120)\t(0,200,\fscx100\fscy100)"
        if anim == "flip_3d_x":
            return r"\frx-75\fad(160,120)\t(0,220,\frx0)"
        if anim == "swing_in":
            return r"\frz6\fad(160,120)\t(0,220,\frz0)"
        if anim == "tracking_expand":
            return r"\fsp-6\fad(160,120)\t(0,220,\fsp0)"
        if anim == "tracking_contract":
            return r"\fsp12\fad(160,120)\t(0,220,\fsp0)"
        if anim == "glitch_snap":
            return r"\fax0.28\fad(80,100)\t(0,110,\fax-0.14)\t(110,200,\fax0)"
        if anim == "elastic_drop":
            return r"\fscy118\fad(140,120)\t(0,140,\fscy94)\t(140,220,\fscy100)"
        if anim in ("mask_reveal_up", "mask_reveal_left"):
            return r"\fad(180,120)"
        if anim in ("slide_up", "slide_down"):
            x_map = {"left": int(width * 0.12), "center": width // 2, "right": int(width * 0.88)}
            target_x = x_map.get(cfg.horizontal_align, width // 2)
            if cfg.vertical_align == "top":
                target_y = margin_v + int(cfg.font_size * 0.8)
            elif cfg.vertical_align == "middle":
                target_y = height // 2
            else:
                target_y = max(40, height - margin_v - int(cfg.font_size * 0.4))
            offset_y = 34 if anim == "slide_up" else -34
            return rf"\move({target_x},{target_y + offset_y},{target_x},{target_y},0,180)\fad(150,120)"
        return ""

    @staticmethod
    def _build_word_windows(
        words: list[str],
        start_sec: float,
        end_sec: float,
        provided_timings: list[dict[str, Any]] | None = None,
    ) -> list[tuple[str, float, float]]:
        """Zwraca listę (słowo, start, end) z realnych timestampów lub proporcjonalnego fallbacku."""
        if provided_timings and len(provided_timings) == len(words):
            out: list[tuple[str, float, float]] = []
            for w, t in zip(words, provided_timings):
                ws = float(t.get("start", start_sec))
                we = max(ws + 0.06, float(t.get("end", ws + 0.25)))
                out.append((w, ws, we))
            return out

        weights = [max(1, len(re.sub(r"\W+", "", w)) or len(w)) for w in words]
        total_w = max(1, sum(weights))
        span = max(0.2, end_sec - start_sec)
        cur = start_sec
        out = []
        for idx, (word, w) in enumerate(zip(words, weights)):
            if idx == len(words) - 1:
                w_end = end_sec
            else:
                w_end = min(end_sec, cur + span * (w / total_w))
            out.append((word, cur, max(cur + 0.05, w_end)))
            cur = w_end
        return out

    @classmethod
    def generate_ass(
        cls,
        visuals: list[VisualAsset],
        audios: list[AudioAsset],
        ass_path: Path,
        style: SubtitleStyleConfig | dict[str, Any] | None = None,
        width: int = 1920,
        height: int = 1080,
        word_timings: list[list[dict[str, Any]]] | None = None,
        transitions: dict[str, Any] | None = None,
    ) -> Path:
        """Generuje plik `.ass` w UTF-8 na podstawie konfiguracji stylu i czasu trwania slajdów."""
        cfg = style if isinstance(style, SubtitleStyleConfig) else SubtitleStyleConfig(**(style or {}))
        alignment = cls.resolve_alignment(cfg.vertical_align, cfg.horizontal_align)
        margin_v = max(12, int(round(height * cfg.margin_y_pct / 100.0)))
        margin_lr = max(24, int(round(width * 0.05)))

        scaled_font = max(18, int(round(cfg.font_size * (min(width, height) / 1080.0))))
        if cfg.subtitle_layout == "below_slide":
            # Strefa napisów wyłącznie w dolnym pasie (~16% kadru) bez zasłaniania slajdu
            alignment = cls.resolve_alignment("bottom", cfg.horizontal_align)
            has_dialogues = any(bool(getattr(v, "dialogues", None)) for v in visuals)
            if has_dialogues or cfg.font_size <= 28:
                margin_v = max(60, int(round(height * 0.056)))
                scaled_font = min(scaled_font, 28) if cfg.font_size <= 28 else min(scaled_font, max(22, int(round(height * 0.052))))
            else:
                margin_v = max(14, int(round(height * 0.035)))
                scaled_font = min(scaled_font, max(22, int(round(height * 0.052))))

        primary_col = hex_to_ass_color(cfg.text_color, 100.0)
        secondary_col = hex_to_ass_color(cfg.active_word_color, 100.0)
        if cfg.box_enabled:
            border_style = 3
            outline_col = hex_to_ass_color(cfg.box_color, float(cfg.box_opacity))
            back_col = hex_to_ass_color(cfg.box_color, float(cfg.box_opacity))
            outline_px = max(6.0, round(cfg.outline_width + 6.0, 1))
            shadow_px = 0.0
        else:
            border_style = 1
            outline_col = hex_to_ass_color(cfg.outline_color, 100.0)
            back_col = hex_to_ass_color(cfg.shadow_color, 85.0)
            outline_px = round(cfg.outline_width, 1)
            shadow_px = round(cfg.shadow_depth, 1)

        bold_flag = -1 if cfg.bold else 0

        header_lines = [
            "[Script Info]",
            "ScriptType: v4.00+",
            "WrapStyle: 2",
            "ScaledBorderAndShadow: yes",
            f"PlayResX: {width}",
            f"PlayResY: {height}",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
            "Alignment, MarginL, MarginR, MarginV, Encoding",
            (
                f"Style: Default,{cfg.font_family},{scaled_font},{primary_col},{secondary_col},"
                f"{outline_col},{back_col},{bold_flag},0,0,0,100,100,0,0,{border_style},"
                f"{outline_px},{shadow_px},{alignment},{margin_lr},{margin_lr},{margin_v},1"
            ),
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]

        base_bgr = hex_to_ass_bgr(cfg.text_color)
        active_bgr = hex_to_ass_bgr(cfg.active_word_color)
        num_bgr = hex_to_ass_bgr(cfg.number_highlight_color)
        scale_val = int(cfg.active_word_scale)
        num_scale_val = int(cfg.number_highlight_scale)
        dim_alpha = int(round((100.0 - max(15, min(80, int(cfg.dim_upcoming_opacity)))) * 255.0 / 100.0))
        max_words = max(1, int(cfg.max_words_per_caption))

        def _format_inactive_word(word_txt: str, extra_alpha: str = r"\1a&H00&") -> str:
            if cfg.smart_highlight_numbers and is_number_highlight_token(word_txt):
                return f"{{{extra_alpha}\\1c{num_bgr}\\fscx{num_scale_val}\\fscy{num_scale_val}}}{word_txt}{{\\1a&H00&\\1c{base_bgr}\\fscx100\\fscy100}}"
            return f"{{{extra_alpha}\\1c{base_bgr}\\fscx100\\fscy100}}{word_txt}"

        events: list[str] = []
        cursor = 0.0

        for idx, (visual, audio) in enumerate(zip(visuals, audios)):
            dur = max(1.0, float(audio.duration_sec))
            if idx < len(visuals) - 1:
                dur = max(0.1, dur - transition_overlap(transitions, idx))

            anim_prefix = cls._animation_tags(cfg, width, height, margin_v)
            anim_block = f"{{{anim_prefix}}}" if anim_prefix else ""

            timed_dialogues = [
                d for d in (getattr(visual, "dialogues", None) or [])
                if isinstance(d, dict)
                and d.get("start_offset") is not None
                and d.get("end_offset") is not None
                and str(d.get("subtitle_text") or d.get("text") or "").strip()
            ]
            if timed_dialogues:
                for dlg in timed_dialogues:
                    d_txt = str(dlg.get("subtitle_text") or dlg.get("text") or "")
                    if cfg.clean_punctuation:
                        d_txt = clean_subtitle_punctuation(d_txt)
                    d_raw = fix_polish_orphans(d_txt)
                    if cfg.all_caps:
                        d_raw = d_raw.upper()
                    wrapped_cues = wrap_caption_two_lines(d_raw, max_chars=42, line_sep=r"\N")
                    if not wrapped_cues:
                        continue
                    d_start = cursor + max(0.0, float(dlg["start_offset"]))
                    d_end = min(cursor + dur, cursor + max(float(dlg["start_offset"]) + 0.25, float(dlg["end_offset"])))
                    if d_end <= d_start:
                        continue
                    weights = [max(1, len(c.replace(r"\N", " "))) for c in wrapped_cues]
                    tot_w = max(1, sum(weights))
                    c_cur = d_start
                    for c_idx, (cue_txt, cw) in enumerate(zip(wrapped_cues, weights)):
                        c_end = d_end if c_idx == len(wrapped_cues) - 1 else min(d_end, c_cur + (d_end - d_start) * (cw / tot_w))
                        esc_cue = cls._escape_ass_text(cue_txt.replace(r"\N", "\n"))
                        events.append(f"Dialogue: 0,{cls.format_ass_timestamp(c_cur)},{cls.format_ass_timestamp(max(c_cur + 0.15, c_end))},Default,,0,0,0,,{anim_block}{esc_cue}")
                        c_cur = c_end
                cursor += dur
                continue

            sub_txt = visual.get_subtitle_text()
            if cfg.clean_punctuation:
                sub_txt = clean_subtitle_punctuation(sub_txt)
            raw_text = fix_polish_orphans(sub_txt)
            if cfg.all_caps:
                raw_text = raw_text.upper()
            words = [w for w in re.split(r"[ \t\r\n]+", raw_text.strip()) if w]
            if not words:
                cursor += dur
                continue

            slide_timings = word_timings[idx] if (word_timings and idx < len(word_timings)) else None
            usable_start = cursor + 0.06
            usable_end = max(usable_start + 0.3, cursor + dur - 0.06)
            word_windows = cls._build_word_windows(words, usable_start, usable_end, provided_timings=slide_timings)

            # Dzielimy słowa na paczki po max_words
            for g_start_idx in range(0, len(word_windows), max_words):
                group = word_windows[g_start_idx : g_start_idx + max_words]
                grp_start, grp_end = group[0][1], group[-1][2]
                plain_words = [cls._escape_ass_text(w[0]) for w in group]

                if not cfg.karaoke_enabled:
                    toks = [_format_inactive_word(pw) for pw in plain_words] if cfg.smart_highlight_numbers else plain_words
                    line_txt = (" ".join(toks[: (len(toks) + 1) // 2]) + r"\N" + " ".join(toks[(len(toks) + 1) // 2 :])) if len(toks) > 4 else " ".join(toks)
                    events.append(f"Dialogue: 0,{cls.format_ass_timestamp(grp_start)},{cls.format_ass_timestamp(grp_end)},Default,,0,0,0,,{anim_block}{line_txt}")
                    continue

                # Tryb Karaoke: aktywne słowo ma priorytet, niewypowiedziane mogą być przygaszone (Dim Upcoming),
                # a nieaktywne liczby wyróżniane przez Smart Highlight
                for active_i, (_, w_start, w_end) in enumerate(group):
                    if w_end <= w_start:
                        continue
                    rendered_tokens: list[str] = []
                    for tok_i, tok in enumerate(plain_words):
                        if tok_i == active_i:
                            if scale_val > 100:
                                active_tags = rf"\1a&H00&\1c{active_bgr}\fscx100\fscy100\t(0,70,\fscx{scale_val}\fscy{scale_val})"
                            else:
                                active_tags = rf"\1a&H00&\1c{active_bgr}\fscx100\fscy100"
                            rendered_tokens.append(f"{{{active_tags}}}{tok}{{\\1a&H00&\\1c{base_bgr}\\fscx100\\fscy100}}")
                        else:
                            alpha_tag = rf"\1a&H{dim_alpha:02X}&" if (cfg.dim_upcoming_words and tok_i > active_i) else r"\1a&H00&"
                            rendered_tokens.append(_format_inactive_word(tok, extra_alpha=alpha_tag))

                    # Wstaw animację wejścia tylko na starcie grupy słów (pierwsze słowo)
                    lead_anim = f"{{{anim_prefix}}}" if (active_i == 0 and anim_prefix) else ""
                    if len(rendered_tokens) > 4:
                        mid = (len(rendered_tokens) + 1) // 2
                        joined = " ".join(rendered_tokens[:mid]) + r"\N" + " ".join(rendered_tokens[mid:])
                    else:
                        joined = " ".join(rendered_tokens)

                    events.append(
                        f"Dialogue: 0,{cls.format_ass_timestamp(w_start)},{cls.format_ass_timestamp(w_end)},"
                        f"Default,,0,0,0,,{lead_anim}{joined}"
                    )

            cursor += dur

        ass_path.parent.mkdir(parents=True, exist_ok=True)
        ass_path.write_text("\n".join([*header_lines, *events, ""]), encoding="utf-8")
        return ass_path
