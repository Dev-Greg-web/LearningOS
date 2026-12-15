"""
Cel pliku:
    Modele konfiguracji napisów `SubtitleStyleConfig`, helpery kolorów ASS oraz typografia polska (sierotki).

Format danych wejściowych:
    Parametry stylu napisów przekazane z UI lub presetów `subtitle_presets.json`.

Format danych wyjściowych:
    Zwalidowany obiekt `SubtitleStyleConfig` oraz przekonwertowane kolory `&HAABBGGRR`.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

def _normalize_hex(hex_color: str, fallback: str = "#FFFFFF") -> str:
    cleaned = (hex_color or "").strip().lstrip("#")
    if len(cleaned) == 3 and all(c in "0123456789abcdefABCDEF" for c in cleaned):
        cleaned = "".join(c * 2 for c in cleaned)
    if len(cleaned) != 6 or not all(c in "0123456789abcdefABCDEF" for c in cleaned):
        cleaned = fallback.lstrip("#")
    return f"#{cleaned.upper()}"


def hex_to_ass_color(hex_color: str, opacity_pct: float = 100.0) -> str:
    """Przelicza kolor HEX `#RRGGBB` i krycie (0–100%) na format ASS `&HAABBGGRR`."""
    norm = _normalize_hex(hex_color).lstrip("#")
    rr, gg, bb = norm[0:2], norm[2:4], norm[4:6]
    clamped_op = max(0.0, min(100.0, float(opacity_pct)))
    # W ASS alpha=00 oznacza pełne krycie, alpha=FF pełną przezroczystość
    alpha = int(round((100.0 - clamped_op) * 255.0 / 100.0))
    return f"&H{alpha:02X}{bb}{gg}{rr}"


def hex_to_ass_bgr(hex_color: str) -> str:
    """Przelicza kolor HEX `#RRGGBB` na tagowy format ASS `&HBBGGRR&` (dla `\\1c`)."""
    norm = _normalize_hex(hex_color).lstrip("#")
    rr, gg, bb = norm[0:2], norm[2:4], norm[4:6]
    return f"&H{bb}{gg}{rr}&"


_POLISH_ORPHAN_RE = re.compile(r"(?i)(?<!\w)(w|i|z|a|o|u|ze|na|do)[ \t]+")


def fix_polish_orphans(text: str) -> str:
    """Skleja wiszące polskie spójniki i przyimki (`w`, `i`, `z`, `a`, `o`, `u`, `ze`, `na`, `do`) z kolejnym słowem przez `\\u00A0`."""
    if not text:
        return ""
    return _POLISH_ORPHAN_RE.sub(lambda m: f"{m.group(1)}\u00A0", text)


def wrap_caption_two_lines(text: str, max_chars: int = 42, line_sep: str = "\n") -> list[str]:
    """Dzieli tekst pojedynczej kwestii na krótkie napisy (max 2 linie po ~42 znaki każda)."""
    words = [w for w in re.split(r"[ \t\r\n]+", (text or "").strip()) if w]
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        if len(cur) + 1 + len(w) <= max_chars:
            cur = f"{cur} {w}"
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return [line_sep.join(lines[i : i + 2]) for i in range(0, len(lines), 2)]


_NUMBER_TOKEN_RE = re.compile(r"^\d+([.,]\d+)?(%|zł|€|\$|k|m|gb|mb|px|ms|s|h|r)?$", re.IGNORECASE)


def clean_subtitle_punctuation(text: str) -> str:
    """Usuwa zbędną interpunkcję (`.`, `,`, `;`, `:`, `—`, `…`) zachowując `?`, `!` oraz kropki/przecinki w liczbach."""
    if not text:
        return ""
    cleaned = re.sub(r"[;:—–…]+", "", text)
    cleaned = re.sub(r"(?<!\S)-+(?!\S)", "", cleaned)
    cleaned = re.sub(r"(?<!\d)[.,]+|[.,]+(?!\d)", "", cleaned)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


def is_number_highlight_token(word: str) -> bool:
    """Rozpoznaje liczby, lata, procenty i wartości z jednostkami do Smart Highlight."""
    if not word:
        return False
    stripped = re.sub(r"^[^\w€$]+|[^\w€$%]+$", "", word.strip())
    return bool(stripped and _NUMBER_TOKEN_RE.match(stripped))


class SubtitleStyleConfig(BaseModel):
    """Pełna konfiguracja wyglądu, pozycji, animacji i Karaoke dla napisów wideo."""

    render_engine: Literal["pro_html", "ass"] = "pro_html"
    preset_id: str = "hormozi_viral"
    enabled: bool = True
    font_family: str = "Montserrat"
    all_caps: bool = True
    bold: bool = True
    font_size: int = Field(default=64, ge=18, le=140)
    tracking: float = Field(default=0.0, ge=-0.05, le=0.35)
    line_height: float = Field(default=1.15, ge=0.85, le=2.0)
    max_words_per_caption: int = Field(default=3, ge=1, le=10)

    color_mode: Literal["solid", "gradient"] = "solid"
    text_color: str = "#FFFFFF"
    gradient_color_1: str = "#FFFFFF"
    gradient_color_2: str = "#D1D5DB"
    gradient_angle: int = Field(default=180, ge=0, le=360)

    active_word_color: str = "#FFE600"
    active_word_scale: int = Field(default=112, ge=100, le=140)
    active_word_pill: bool = False
    active_word_pill_color: str = "#7C3AED"
    active_word_pill_radius: int = Field(default=10, ge=0, le=30)

    outline_color: str = "#000000"
    outline_width: float = Field(default=4.5, ge=0.0, le=12.0)
    shadow_color: str = "#000000"
    shadow_depth: float = Field(default=2.0, ge=0.0, le=40.0)
    shadow_blur: float = Field(default=6.0, ge=0.0, le=30.0)
    shadow_angle: int = Field(default=90, ge=0, le=360)
    shadow_distance: float = Field(default=4.0, ge=0.0, le=40.0)
    ambient_shadow: bool = True

    glow_enabled: bool = False
    glow_color: str = "#22D3EE"
    glow_intensity: float = Field(default=1.0, ge=0.1, le=2.5)
    glow_radius: float = Field(default=16.0, ge=2.0, le=48.0)

    box_enabled: bool = False
    box_glass: bool = False
    box_color: str = "#090B0F"
    box_opacity: int = Field(default=70, ge=0, le=100)
    box_border_radius: int = Field(default=12, ge=0, le=36)
    box_padding: int = Field(default=12, ge=2, le=36)

    vertical_align: Literal["top", "middle", "bottom"] = "bottom"
    horizontal_align: Literal["left", "center", "right"] = "center"
    subtitle_layout: Literal["below_slide", "overlay"] = "below_slide"
    margin_y_pct: int = Field(default=10, ge=2, le=45)
    pos_x_pct: float = Field(default=50.0, ge=10.0, le=90.0)
    pos_y_pct: float = Field(default=80.0, ge=10.0, le=90.0)

    animation: Literal[
        "none",
        "fade",
        "pop_bounce",
        "slide_up",
        "slide_down",
        "blur_in",
        "mask_reveal_up",
        "mask_reveal_left",
        "zoom_in_cinema",
        "zoom_out_punch",
        "flip_3d_x",
        "swing_in",
        "tracking_expand",
        "tracking_contract",
        "glitch_snap",
        "elastic_drop",
    ] = "pop_bounce"
    exit_animation: Literal[
        "none",
        "fade",
        "pop_out",
        "slide_up",
        "slide_down",
        "blur_out",
        "mask_hide_down",
        "mask_hide_right",
        "slide_up_out",
        "zoom_in_out",
        "zoom_out_vanish",
        "flip_3d_out",
        "tracking_disperse",
        "glitch_out",
        "drop_gravity",
    ] = "fade"
    easing: Literal[
        "ease-out",
        "spring_overshoot",
        "linear",
        "ease_out_expo",
        "ease_in_out_expo",
        "ease_out_quint",
        "ease_in_out_cubic",
        "snappy_ui",
        "back_out_soft",
        "back_in_out",
        "anticipate_in",
        "whip_pan",
        "steps_retro",
        "custom_spline",
    ] = "spring_overshoot"
    custom_bezier: list[float] = Field(default_factory=lambda: [0.25, 1.0, 0.5, 1.0])
    karaoke_enabled: bool = True
    word_stagger: bool = False
    active_word_tilt: bool = False

    dim_upcoming_words: bool = False
    dim_upcoming_opacity: int = Field(default=35, ge=15, le=80)
    clean_punctuation: bool = False
    smart_highlight_numbers: bool = False
    number_highlight_color: str = "#38BDF8"
    number_highlight_scale: int = Field(default=112, ge=100, le=130)

    @model_validator(mode="before")
    @classmethod
    def _clamp_numeric_fields(cls, data: Any) -> Any:
        """Bezpiecznie przycina pola liczbowe do dozwolonych granic zamiast rzucać wyjątkiem."""
        if not isinstance(data, dict):
            return data
        out = dict(data)
        int_bounds: dict[str, tuple[int, int]] = {
            "font_size": (18, 140),
            "max_words_per_caption": (1, 10),
            "gradient_angle": (0, 360),
            "active_word_scale": (100, 140),
            "active_word_pill_radius": (0, 30),
            "shadow_angle": (0, 360),
            "box_opacity": (0, 100),
            "box_border_radius": (0, 36),
            "box_padding": (2, 36),
            "margin_y_pct": (2, 45),
            "dim_upcoming_opacity": (15, 80),
            "number_highlight_scale": (100, 130),
        }
        float_bounds: dict[str, tuple[float, float]] = {
            "tracking": (-0.05, 0.35),
            "line_height": (0.85, 2.0),
            "outline_width": (0.0, 12.0),
            "shadow_depth": (0.0, 40.0),
            "shadow_blur": (0.0, 30.0),
            "shadow_distance": (0.0, 40.0),
            "glow_intensity": (0.1, 2.5),
            "glow_radius": (2.0, 48.0),
            "pos_x_pct": (10.0, 90.0),
            "pos_y_pct": (10.0, 90.0),
        }
        for key, (lo, hi) in int_bounds.items():
            if key in out and out[key] is not None:
                try:
                    out[key] = max(lo, min(hi, int(round(float(out[key])))))
                except (TypeError, ValueError):
                    pass
        for key, (lo, hi) in float_bounds.items():
            if key in out and out[key] is not None:
                try:
                    out[key] = max(lo, min(hi, float(out[key])))
                except (TypeError, ValueError):
                    pass
        return out

    @field_validator("custom_bezier", mode="before")
    @classmethod
    def _validate_custom_bezier(cls, v: Any) -> list[float]:
        default = [0.25, 1.0, 0.5, 1.0]
        if not isinstance(v, (list, tuple)) or len(v) != 4:
            return default
        try:
            x1 = max(0.0, min(1.0, float(v[0])))
            y1 = max(-0.6, min(1.6, float(v[1])))
            x2 = max(0.0, min(1.0, float(v[2])))
            y2 = max(-0.6, min(1.6, float(v[3])))
            return [round(x1, 4), round(y1, 4), round(x2, 4), round(y2, 4)]
        except (TypeError, ValueError):
            return default

    @field_validator(
        "text_color",
        "gradient_color_1",
        "gradient_color_2",
        "active_word_color",
        "active_word_pill_color",
        "outline_color",
        "shadow_color",
        "glow_color",
        "box_color",
        "number_highlight_color",
        mode="before",
    )
    @classmethod
    def _validate_colors(cls, v: Any) -> str:
        return _normalize_hex(str(v or "#FFFFFF"))
