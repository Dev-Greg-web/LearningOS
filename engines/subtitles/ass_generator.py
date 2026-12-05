"""
Cel pliku:
    Generator stylizowanych napisów `.ass` (Advanced SubStation Alpha) z pełną obsługą
    polskich znaków (UTF-8), przeliczaniem kolorów HEX -> `&HAABBGGRR`, pozycjonowaniem
    względem rozdzielczości (`PlayResX`/`PlayResY`), natywnymi animacjami (`fade`,
    `pop_bounce`, `slide_up`, `slide_down`, `blur_in`), trybem Karaoke (kolor i skala
    aktywnego słowa) oraz trwałym magazynem własnych presetów w `config/subtitle_presets.json`.

Format danych wejściowych:
    - `SubtitleStyleConfig`, `list[VisualAsset]`, `list[AudioAsset]`, opcjonalne
      znaczniki czasowe na poziomie słów (`word_timings`) oraz rozdzielczość wideo.

Format danych wyjściowych:
    - Plik `.ass` pod docelową ścieżką z sekcjami `[Script Info]`, `[V4+ Styles]`
      i `[Events]`.

Klucze używane z `config.json`:
    - Brak (ustawienia przekazywane per zadanie z UI lub presetów `subtitle_presets.json`).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from engines.base import AudioAsset, VisualAsset
from engines.transition_timing import transition_overlap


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


BUILTIN_SUBTITLE_PRESETS: list[dict[str, Any]] = [
    {
        "id": "hormozi_viral",
        "name": "Hormozi Viral",
        "builtin": True,
        "config": SubtitleStyleConfig(
            render_engine="pro_html",
            preset_id="hormozi_viral",
            font_family="Montserrat",
            all_caps=True,
            bold=True,
            font_size=68,
            tracking=0.02,
            max_words_per_caption=3,
            color_mode="solid",
            text_color="#FFFFFF",
            active_word_color="#FFE600",
            active_word_scale=116,
            active_word_pill=False,
            outline_color="#000000",
            outline_width=5.0,
            shadow_color="#000000",
            shadow_depth=2.5,
            shadow_distance=4.0,
            ambient_shadow=True,
            glow_enabled=False,
            box_enabled=False,
            box_glass=False,
            box_color="#000000",
            box_opacity=70,
            vertical_align="bottom",
            horizontal_align="center",
            margin_y_pct=14,
            pos_x_pct=50.0,
            pos_y_pct=80.0,
            animation="pop_bounce",
            exit_animation="fade",
            easing="spring_overshoot",
            karaoke_enabled=True,
            word_stagger=False,
            active_word_tilt=True,
        ).model_dump(),
    },
    {
        "id": "minimal_clean",
        "name": "Minimal Clean",
        "builtin": True,
        "config": SubtitleStyleConfig(
            render_engine="pro_html",
            preset_id="minimal_clean",
            font_family="Inter",
            all_caps=False,
            bold=True,
            font_size=50,
            max_words_per_caption=6,
            text_color="#FFFFFF",
            active_word_color="#38BDF8",
            active_word_scale=106,
            outline_color="#000000",
            outline_width=0.0,
            shadow_color="#000000",
            shadow_depth=2.0,
            shadow_blur=10.0,
            shadow_distance=2.0,
            ambient_shadow=True,
            box_enabled=False,
            box_glass=False,
            box_color="#090B0F",
            box_opacity=55,
            vertical_align="bottom",
            horizontal_align="center",
            margin_y_pct=8,
            pos_x_pct=50.0,
            pos_y_pct=80.0,
            animation="fade",
            exit_animation="fade",
            easing="ease-out",
            karaoke_enabled=False,
            word_stagger=False,
            active_word_tilt=False,
        ).model_dump(),
    },
    {
        "id": "documentary_classic",
        "name": "Documentary Classic",
        "builtin": True,
        "config": SubtitleStyleConfig(
            render_engine="pro_html",
            preset_id="documentary_classic",
            font_family="Poppins",
            all_caps=False,
            bold=True,
            font_size=48,
            max_words_per_caption=7,
            text_color="#F8FAFC",
            active_word_color="#F59E0B",
            active_word_scale=108,
            outline_color="#000000",
            outline_width=1.0,
            shadow_color="#000000",
            shadow_depth=0.0,
            shadow_distance=0.0,
            ambient_shadow=True,
            box_enabled=True,
            box_glass=False,
            box_color="#090B0F",
            box_opacity=72,
            box_border_radius=10,
            box_padding=12,
            vertical_align="bottom",
            horizontal_align="center",
            margin_y_pct=7,
            pos_x_pct=50.0,
            pos_y_pct=80.0,
            animation="fade",
            exit_animation="fade",
            easing="ease-out",
            karaoke_enabled=False,
            word_stagger=False,
            active_word_tilt=False,
        ).model_dump(),
    },
    {
        "id": "neon_glow",
        "name": "Neon Glow",
        "builtin": True,
        "config": SubtitleStyleConfig(
            render_engine="pro_html",
            preset_id="neon_glow",
            font_family="Montserrat",
            all_caps=True,
            bold=True,
            font_size=60,
            tracking=0.04,
            max_words_per_caption=4,
            color_mode="gradient",
            text_color="#E0F2FE",
            gradient_color_1="#FFFFFF",
            gradient_color_2="#22D3EE",
            gradient_angle=180,
            active_word_color="#22D3EE",
            active_word_scale=114,
            outline_color="#A855F7",
            outline_width=2.5,
            shadow_color="#22D3EE",
            shadow_depth=4.0,
            ambient_shadow=True,
            glow_enabled=True,
            glow_color="#22D3EE",
            glow_intensity=1.4,
            glow_radius=20.0,
            box_enabled=False,
            box_glass=False,
            box_color="#0A0E17",
            box_opacity=60,
            vertical_align="bottom",
            horizontal_align="center",
            margin_y_pct=12,
            pos_x_pct=50.0,
            pos_y_pct=80.0,
            animation="slide_up",
            exit_animation="fade",
            easing="spring_overshoot",
            karaoke_enabled=True,
            word_stagger=True,
            active_word_tilt=False,
        ).model_dump(),
    },
    {
        "id": "podcast_box",
        "name": "Podcast Box",
        "builtin": True,
        "config": SubtitleStyleConfig(
            render_engine="pro_html",
            preset_id="podcast_box",
            font_family="Bebas Neue",
            all_caps=True,
            bold=True,
            font_size=62,
            tracking=0.03,
            max_words_per_caption=4,
            text_color="#FFFFFF",
            active_word_color="#FFFFFF",
            active_word_scale=112,
            active_word_pill=True,
            active_word_pill_color="#16A34A",
            active_word_pill_radius=10,
            outline_color="#000000",
            outline_width=1.5,
            shadow_color="#000000",
            shadow_depth=0.0,
            shadow_distance=0.0,
            ambient_shadow=True,
            box_enabled=True,
            box_glass=True,
            box_color="#111827",
            box_opacity=72,
            box_border_radius=14,
            box_padding=14,
            vertical_align="bottom",
            horizontal_align="center",
            margin_y_pct=11,
            pos_x_pct=50.0,
            pos_y_pct=80.0,
            animation="pop_bounce",
            exit_animation="pop_out",
            easing="spring_overshoot",
            karaoke_enabled=True,
            word_stagger=False,
            active_word_tilt=True,
        ).model_dump(),
    },
]


class SubtitlePresetStore:
    """Zarządza wbudowanymi oraz własnymi presetami napisów w `config/subtitle_presets.json`."""

    @staticmethod
    def _read_custom_list(presets_path: Path) -> list[dict[str, Any]]:
        if not presets_path.exists():
            return []
        try:
            payload = json.loads(presets_path.read_text(encoding="utf-8"))
            if isinstance(payload, list):
                return [p for p in payload if isinstance(p, dict) and p.get("id") and p.get("name")]
            if isinstance(payload, dict) and isinstance(payload.get("presets"), list):
                return [p for p in payload["presets"] if isinstance(p, dict) and p.get("id") and p.get("name")]
        except Exception:
            return []
        return []

    @classmethod
    def list_presets(cls, presets_path: Path) -> list[dict[str, Any]]:
        """Zwraca 5 presetów wbudowanych połączonych z własnymi presetami użytkownika."""
        custom = cls._read_custom_list(presets_path)
        return [*BUILTIN_SUBTITLE_PRESETS, *custom]

    @classmethod
    def save_preset(cls, presets_path: Path, name: str, config: SubtitleStyleConfig) -> dict[str, Any]:
        """Zapisuje lub nadpisuje własny preset użytkownika w `config/subtitle_presets.json`."""
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Podaj nazwę presetu.")
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", clean_name.lower()).strip("_") or "custom"
        builtin_ids = {p["id"] for p in BUILTIN_SUBTITLE_PRESETS}
        if slug in builtin_ids:
            slug = f"custom_{slug}"

        cfg_dict = config.model_dump()
        cfg_dict["preset_id"] = slug
        entry = {"id": slug, "name": clean_name, "builtin": False, "config": cfg_dict}

        presets_path.parent.mkdir(parents=True, exist_ok=True)
        existing = [p for p in cls._read_custom_list(presets_path) if p.get("id") != slug]
        existing.append(entry)
        presets_path.write_text(json.dumps({"presets": existing}, ensure_ascii=False, indent=2), encoding="utf-8")
        return entry

    @classmethod
    def delete_preset(cls, presets_path: Path, preset_id: str) -> bool:
        """Usuwa własny preset użytkownika po ID; nie usuwa presetów wbudowanych."""
        clean_id = (preset_id or "").strip()
        if clean_id in {p["id"] for p in BUILTIN_SUBTITLE_PRESETS}:
            raise ValueError("Nie można usunąć wbudowanego presetu.")
        existing = cls._read_custom_list(presets_path)
        filtered = [p for p in existing if p.get("id") != clean_id]
        if len(filtered) == len(existing):
            return False
        presets_path.parent.mkdir(parents=True, exist_ok=True)
        presets_path.write_text(json.dumps({"presets": filtered}, ensure_ascii=False, indent=2), encoding="utf-8")
        return True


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

        # Skala fontu: frontend operuje wartością bazową pod podgląd ~1080p, skalujemy proporcjonalnie
        scaled_font = max(18, int(round(cfg.font_size * (min(width, height) / 1080.0))))
        if cfg.subtitle_layout == "below_slide":
            # Strefa napisów wyłącznie w dolnym pasie (~16% kadru) bez zasłaniania slajdu
            alignment = cls.resolve_alignment("bottom", cfg.horizontal_align)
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

            anim_prefix = cls._animation_tags(cfg, width, height, margin_v)
            anim_block = f"{{{anim_prefix}}}" if anim_prefix else ""

            # Dzielimy słowa na paczki po max_words
            for g_start_idx in range(0, len(word_windows), max_words):
                group = word_windows[g_start_idx : g_start_idx + max_words]
                grp_start = group[0][1]
                grp_end = group[-1][2]
                plain_words = [cls._escape_ass_text(w[0]) for w in group]

                if not cfg.karaoke_enabled:
                    toks = [_format_inactive_word(pw) for pw in plain_words] if cfg.smart_highlight_numbers else plain_words
                    # Złamanie w 2 równe linie przy większej liczbie słów (>4)
                    if len(toks) > 4:
                        mid = (len(toks) + 1) // 2
                        line_txt = " ".join(toks[:mid]) + r"\N" + " ".join(toks[mid:])
                    else:
                        line_txt = " ".join(toks)
                    events.append(
                        f"Dialogue: 0,{cls.format_ass_timestamp(grp_start)},{cls.format_ass_timestamp(grp_end)},"
                        f"Default,,0,0,0,,{anim_block}{line_txt}"
                    )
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
