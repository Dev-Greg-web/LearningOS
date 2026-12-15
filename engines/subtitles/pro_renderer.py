"""
Cel pliku:
    Silnik renderowania napisów 1:1 (`ProSubtitleRenderer`): bezgłowy Chromium RGBA overlay `.mov`.

Format danych wejściowych:
    `visuals`, `audios`, `SubtitleStyleConfig`, `work_dir`, wymiary wideo i `fps`.

Format danych wyjściowych:
    Przezroczysty plik wideo RGBA `subtitles_overlay.mov` gotowy dla FFmpeg.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import asyncio
import json
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from engines.base import AudioAsset, VisualAsset
from engines.subtitles.ass_generator import SubtitleStyleConfig
from engines.subtitles.pro_html_template import ProHtmlTemplateMixin
from engines.subtitles.pro_timeline import ProTimelineMixin

FONT_EXTS = {".ttf", ".otf", ".woff2"}


class ProSubtitleRenderer(ProTimelineMixin, ProHtmlTemplateMixin):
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
