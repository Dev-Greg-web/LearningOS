"""Cel pliku:
    Skladanie wynikowych slajdow.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from engines.base import VisualAsset


def build_slide_assets(
    png_paths: list[Path], narrations: list[dict[str, Any]],
    slide_titles: list[str], slide_texts: list[str], width: int, height: int,
) -> list[VisualAsset]:
    assets: list[VisualAsset] = []
    for idx, png_path in enumerate(png_paths, start=1):
        item = narrations[idx - 1] if idx - 1 < len(narrations) else {}
        pdf_text_fallback = (slide_texts[idx - 1] if idx - 1 < len(slide_texts) else "").strip()
        default_title = (slide_titles[idx - 1] if idx - 1 < len(slide_titles) else "").strip()
        subtitle_text = (
            (item.get("subtitle_text") or item.get("narration") or "").strip()
            or pdf_text_fallback
            or default_title
        )
        tts_text = (item.get("tts_text") or "").strip() or subtitle_text
        title_text = (item.get("title") or "").strip() or default_title or f"Klatka {idx}"
        assets.append(
            VisualAsset(
                slide_id=f"nlm_{idx:03d}",
                index=idx,
                image_path=str(png_path),
                narration=subtitle_text,
                subtitle_text=subtitle_text,
                tts_text=tts_text,
                title=title_text,
                width=width,
                height=height,
            )
        )
    return assets
