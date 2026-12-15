"""
Cel pliku:
    Wbudowane 5 presetów napisów (`BUILTIN_SUBTITLE_PRESETS`) oraz trwały magazyn `SubtitlePresetStore`.

Format danych wejściowych:
    Ścieżka do pliku `config/subtitle_presets.json`, nazwa i konfiguracja `SubtitleStyleConfig`.

Format danych wyjściowych:
    Lista presetów wbudowanych i własnych zapisanych w JSON.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from engines.subtitles.models import SubtitleStyleConfig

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
