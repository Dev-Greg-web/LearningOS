"""
Cel pliku:
    Silnik wizualny renderujący slajdy `batch.json` na bazie szablonów HTML +
    Tailwind CSS (`templates_slides/stat.html`, `bullets.html`, `quote.html`)
    do plików PNG w rozdzielczości 1920x1080 (16:9) lub 1080x1920 (9:16) przez Playwright.

Format danych wejściowych:
    - `source` (`dict`): zwalidowana struktura `BatchSpec` (`batch.json`).
    - `output_dir` (`Path`): katalog roboczy do zapisu wygenerowanych plików PNG.
    - `aspect_ratio` (`"16:9" | "9:16"`): docelowe proporcje klatki.

Format danych wyjściowych:
    - `list[VisualAsset]`: ścieżki do kolejnych obrazów `slide_001.png`, ...
      wraz z tekstem narracji i wymiarami w pikselach.

Klucze używane z `config.json`:
    - `visual.tailwind.templates_dir`
    - `visual.tailwind.headless`
    - `visual.tailwind.device_scale_factor`
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from jinja2 import Environment, FileSystemLoader, select_autoescape
from playwright.async_api import async_playwright

from engines.base import BaseVisualEngine, BatchSpec, VisualAsset, resolve_dimensions


class TailwindVisualEngine(BaseVisualEngine):
    """Renderuje slajdy HTML + Tailwind CSS do PNG w przeglądarce Chromium (Playwright)."""

    engine_id = "tailwind"
    display_name = "HTML + Tailwind CSS"
    description = "Renderuje eleganckie slajdy 1920x1080 lub 1080x1920 z szablonów HTML + Tailwind CSS."
    input_type = "batch_json"
    supports_status_check = True
    ui_fields = [
        {"name": "batch_file", "label": "Plik batch.json", "type": "file", "accept": ".json"},
    ]

    async def check_status(self) -> dict[str, Any]:
        """Weryfikuje dostępność katalogu szablonów `templates_slides/`."""
        templates_dir = self._resolve_templates_dir()
        required = ("stat.html", "bullets.html", "quote.html")
        missing = [name for name in required if not (templates_dir / name).exists()]
        if missing:
            return {
                "online": False,
                "label": f"Brak szablonów: {', '.join(missing)}",
                "details": {"templates_dir": str(templates_dir)},
            }
        return {
            "online": True,
            "label": "Szablony Tailwind gotowe (3/3)",
            "details": {"templates_dir": str(templates_dir)},
        }

    def _resolve_templates_dir(self) -> Path:
        raw_dir = self.config.get("visual", {}).get("tailwind", {}).get("templates_dir", "templates_slides")
        path = Path(raw_dir)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[2] / path
        return path

    async def render_slides(
        self,
        source: dict[str, Any] | str,
        output_dir: Path,
        aspect_ratio: str = "16:9",
        log_cb: Callable[[str], None] | None = None,
    ) -> list[VisualAsset]:
        """Renderuje wszystkie slajdy z `batch.json` do PNG przez Playwright."""
        if not isinstance(source, dict):
            raise ValueError("Silnik Tailwind oczekuje słownika danych z pliku batch.json.")

        batch = BatchSpec.model_validate(source)
        width, height = resolve_dimensions(aspect_ratio)
        templates_dir = self._resolve_templates_dir()
        tw_cfg = self.config.get("visual", {}).get("tailwind", {})
        headless = bool(tw_cfg.get("headless", True))
        scale_factor = int(tw_cfg.get("device_scale_factor", 1))

        jinja_env = Environment(
            loader=FileSystemLoader(str(templates_dir)),
            autoescape=select_autoescape(["html", "xml"]),
        )

        output_dir.mkdir(parents=True, exist_ok=True)
        assets: list[VisualAsset] = []
        total = len(batch.slides)

        if log_cb:
            log_cb(f"[Tailwind] Start renderowania {total} slajdów ({width}x{height})...")

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=headless)
            context = await browser.new_context(
                viewport={"width": width, "height": height},
                device_scale_factor=scale_factor,
            )
            page = await context.new_page()

            try:
                for idx, slide in enumerate(batch.slides, start=1):
                    template_name = f"{slide.template}.html"
                    if not (templates_dir / template_name).exists():
                        template_name = "bullets.html"

                    template = jinja_env.get_template(template_name)
                    rendered_html = template.render(
                        project_title=batch.project_title,
                        language=batch.language,
                        slide_number=idx,
                        total_slides=total,
                        progress_pct=round((idx / total) * 100),
                        aspect_ratio=aspect_ratio,
                        width=width,
                        height=height,
                        title=slide.title,
                        stat_value=slide.stat_value,
                        stat_label=slide.stat_label,
                        bullets=slide.bullets[:5],
                        quote=slide.quote,
                        author=slide.author,
                        accent_color=slide.accent_color or "#F59E0B",
                    )

                    html_path = output_dir / f"slide_{idx:03d}.html"
                    png_path = output_dir / f"slide_{idx:03d}.png"
                    html_path.write_text(rendered_html, encoding="utf-8")

                    await page.goto(html_path.resolve().as_uri(), wait_until="load")
                    # Krótka chwila na ewentualne dociągnięcie fontów/Tailwind CDN (bez blokowania offline)
                    try:
                        await page.wait_for_load_state("networkidle", timeout=2500)
                    except Exception:
                        pass

                    await page.screenshot(path=str(png_path), full_page=False)

                    assets.append(
                        VisualAsset(
                            slide_id=slide.id,
                            index=idx,
                            image_path=str(png_path),
                            narration=slide.resolved_subtitle_text,
                            subtitle_text=slide.resolved_subtitle_text,
                            tts_text=slide.resolved_tts_text,
                            title=slide.title or slide.id,
                            width=width,
                            height=height,
                        )
                    )
                    if log_cb:
                        log_cb(f"[Tailwind] Wyrenderowano {png_path.name} ({idx}/{total}).")
            finally:
                await context.close()
                await browser.close()

        return assets
