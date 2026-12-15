"""
Cel pliku:
    Funkcje pomocnicze potoku renderowania: ścieżki katalogów, slugi, URL `/temp/` i B-Roll użytkownika.

Format danych wejściowych:
    Konfiguracja `config.json`, ścieżki dyskowe oraz opcjonalne nadpisania VoiceStudio.

Format danych wyjściowych:
    Rozwiązane ścieżki robocze i zaktualizowane obiekty `VisualAsset`.

Klucze używane z `config.json`:
    `audio.voicestudio.*`, `paths.*`.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any, Callable

from engines.base import resolve_dimensions

from engines.base import VisualAsset


class PipelineHelpersMixin:
    """Metody pomocnicze ścieżek, adresów URL i podmiany B-Roll."""

    @staticmethod
    def _apply_voicestudio_override(
        config: dict[str, Any],
        voicestudio_override: dict[str, Any] | None,
    ) -> dict[str, Any]:
        runtime_cfg = copy.deepcopy(config)
        if voicestudio_override:
            vs_cfg = runtime_cfg.setdefault("audio", {}).setdefault("voicestudio", {})
            for key in ("mode", "voice", "speed", "api_url"):
                val = voicestudio_override.get(key)
                if val is not None and val != "":
                    vs_cfg[key] = float(val) if key == "speed" else val
        return runtime_cfg

    def _resolve_dir(self, config: dict[str, Any], key: str, default: str) -> Path:
        raw = config.get("paths", {}).get(key, default)
        path = Path(raw)
        if not path.is_absolute():
            path = self.base_dir / path
        path.mkdir(parents=True, exist_ok=True)
        return path

    @staticmethod
    def _slugify(value: str) -> str:
        clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip()).strip("_")
        return (clean[:40] or "video").lower()

    def _to_temp_url(self, file_path: Path, temp_root: Path) -> str | None:
        try:
            rel = file_path.resolve().relative_to(temp_root.resolve())
            return "/temp/" + rel.as_posix()
        except Exception:
            return None

    @staticmethod
    def _apply_user_broll_images(
        visuals: list[VisualAsset],
        user_images: list[str],
        output_dir: Path,
        aspect_ratio: str,
        log_cb: Callable[[str], None] | None = None,
    ) -> list[VisualAsset]:
        """Podmienia wybrane slajdy na zdjęcia użytkownika (dopasowane do formatu 16:9 / 9:16)."""
        valid_imgs = [Path(p) for p in user_images if p and Path(p).exists()]
        if not valid_imgs or not visuals:
            return visuals
        try:
            from PIL import Image, ImageOps
        except ImportError:
            return visuals

        width, height = resolve_dimensions(aspect_ratio)
        broll_dir = output_dir / "user_broll"
        broll_dir.mkdir(parents=True, exist_ok=True)
        for idx, asset in enumerate(visuals):
            src_img = valid_imgs[idx % len(valid_imgs)]
            out_png = broll_dir / f"broll_{idx + 1:03d}.png"
            try:
                with Image.open(str(src_img)) as im:
                    fitted = ImageOps.fit(im.convert("RGB"), (width, height), method=Image.Resampling.LANCZOS)
                    fitted.save(str(out_png), format="PNG")
                asset.image_path = str(out_png)
                asset.width = width
                asset.height = height
            except Exception:
                pass
        if log_cb:
            log_cb(f"[Moje źródła] Wstawiono zdjęcia użytkownika ({len(valid_imgs)} plików) jako slajdy/B-roll w wideo.")
        return visuals
