"""Cel pliku:
    Konwersja i odczyt PDF.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable


class ExtractorsPdfMixin:
    @staticmethod
    def render_pdf_to_pngs(
        pdf_path: Path,
        output_dir: Path,
        width: int = 1920,
        height: int = 1080,
    ) -> list[Path]:
        """Renderuje każdą stronę pobranego pliku PDF do `slide_01.png`, `slide_02.png` itd. w docelowej rozdzielczości."""
        import fitz

        output_dir.mkdir(parents=True, exist_ok=True)
        paths: list[Path] = []
        with fitz.open(str(pdf_path)) as doc:
            for idx, pdf_page in enumerate(doc, start=1):
                rect = pdf_page.rect
                scale_x = width / max(1.0, float(rect.width))
                scale_y = height / max(1.0, float(rect.height))
                scale = min(scale_x, scale_y)
                mat = fitz.Matrix(scale, scale)
                pix = pdf_page.get_pixmap(matrix=mat, alpha=False)
                out_path = output_dir / f"slide_{idx:02d}.png"
                pix.save(str(out_path))
                paths.append(out_path)
        return paths

    @staticmethod
    def extract_pdf_page_titles(pdf_path: Path) -> list[str]:
        """Wyciąga krótki nagłówek/tytuł z każdej strony pobranego PDF (`page.get_text()`)."""
        import fitz

        titles: list[str] = []
        with fitz.open(str(pdf_path)) as doc:
            for idx, pdf_page in enumerate(doc, start=1):
                raw = (pdf_page.get_text("text") or "").strip()
                first_line = next((ln.strip() for ln in raw.splitlines() if ln.strip()), "")
                clean_title = re.sub(r"\s+", " ", first_line)[:80].strip()
                titles.append(clean_title or f"Slajd {idx}")
        return titles

    @staticmethod
    def extract_pdf_page_texts(pdf_path: Path) -> list[str]:
        """Wyciąga pełny oczyszczony tekst z każdej strony PDF (`page.get_text()`) jako realny fallback narracji."""
        import fitz

        texts: list[str] = []
        with fitz.open(str(pdf_path)) as doc:
            for pdf_page in doc:
                raw = (pdf_page.get_text("text") or "").strip()
                cleaned = re.sub(r"\s+", " ", raw).strip()
                texts.append(cleaned)
        return texts

    async def _download_pdf_and_render(
        self,
        page: Any,
        click_target: Any,
        output_dir: Path,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[list[Path], list[str], list[str]]:
        """Klika element pobierania z `expect_download(timeout=30000)` i renderuje strony PDF do PNG 1920x1080."""
        await click_target.scroll_into_view_if_needed()
        async with page.expect_download(timeout=30000) as dl_info:
            await click_target.click()
        download = await dl_info.value
        pdf_path = output_dir / "slide_deck.pdf"
        await download.save_as(str(pdf_path))
        pdf_paths = self.render_pdf_to_pngs(pdf_path, output_dir, width=1920, height=1080)
        if not pdf_paths:
            raise RuntimeError("Pobrany plik PDF nie zawiera żadnych stron.")
        if log_cb:
            log_cb(f"[NotebookLM] Pobrano PDF ({len(pdf_paths)} stron) — renderuję slajdy PNG...")
        page_titles = self.extract_pdf_page_titles(pdf_path)
        page_texts = self.extract_pdf_page_texts(pdf_path)
        return pdf_paths, page_titles, page_texts
