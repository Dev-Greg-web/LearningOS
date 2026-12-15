"""
Cel pliku:
    Pobieranie PDF slajdów z NotebookLM, konwersja do obrazów PNG przez PyMuPDF oraz ekstrakcja i parsowanie JSON narracji.

Format danych wejściowych:
    Strona Playwright `page`, ścieżka pliku `.pdf` oraz surowa odpowiedź JSON.

Format danych wyjściowych:
    Obrazy PNG slajdów, tytuły/teksty stron oraz lista slajdów z narracją.

Klucze używane z `config.json`:
    `visual.notebooklm.timeout_ms`.
"""

from __future__ import annotations

import time
from engines.base import TTS_POLONIZATION_RULES

import json
import re
from pathlib import Path
from typing import Any, Callable

from engines.base import resolve_dimensions


class NotebookLMExtractorsMixin:
    """Ekstrakcja PDF -> PNG oraz parsowanie narracji JSON z NotebookLM."""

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

    async def _inspect_studio_header_buttons(self, page: Any) -> list[str]:
        """Zwraca etykiety przycisków widocznych w górnym pasku prawej połowy ekranu (Studio)."""
        try:
            return await page.evaluate(
                """() => {
                    const halfW = window.innerWidth * 0.5;
                    return Array.from(document.querySelectorAll('button, [role="button"]'))
                        .filter(el => {
                            const r = el.getBoundingClientRect();
                            return r.width > 0 && r.height > 0 && r.x > halfW && r.y < 240;
                        })
                        .map(el => (el.getAttribute('aria-label') || el.getAttribute('mattooltip') || el.innerText || '').trim())
                        .filter(Boolean)
                        .slice(0, 12);
                }"""
            )
        except Exception:
            return []

    async def _export_slides_to_png(
        self,
        page: Any,
        output_dir: Path,
        width: int,
        height: int,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[list[Path], list[str], list[str]]:
        """Eksportuje slajdy do PNG: Metoda A (Download PDF lub menu ⋮ -> PDF + PyMuPDF) oraz Metoda B (screenshot Studio)."""
        # Metoda A1: przycisk Download / Pobierz bezpośrednio w górnym pasku prawej połowy ekranu (Studio)
        download_btn = await self._find_right_half_download_button(page)
        try:
            if download_btn is not None:
                if log_cb:
                    log_cb("[NotebookLM] Próba eksportu PDF przez przycisk Download/Pobierz w nagłówku Studio...")
                return await self._download_pdf_and_render(page, download_btn, output_dir, log_cb)

            # Metoda A2: menu trzech kropek ⋮ (more_vert) w prawej połowie ekranu -> Download / Pobierz
            half_w = await page.evaluate("() => window.innerWidth * 0.5")
            more_candidates = page.locator(
                'button:has(mat-icon:has-text("more_vert")), '
                'button[aria-label*="More" i], '
                'button[aria-label*="Więcej" i]'
            )
            more_btn = None
            m_count = await more_candidates.count()
            for i in range(m_count - 1, -1, -1):
                cand = more_candidates.nth(i)
                try:
                    if not await cand.is_visible():
                        continue
                    box = await cand.bounding_box()
                    if box and box["x"] > half_w:
                        more_btn = cand
                        break
                except Exception:
                    continue

            if more_btn is not None:
                if log_cb:
                    log_cb("[NotebookLM] Brak bezpośredniego przycisku Download — otwieram menu ⋮ (more_vert) w Studio...")
                await more_btn.click()
                await page.wait_for_timeout(600)
                menu_dl = page.locator(
                    '[role="menuitem"]:has-text("Download"), '
                    '[role="menuitem"]:has-text("Pobierz"), '
                    'button:has-text("Download"), '
                    'button:has-text("Pobierz")'
                ).first
                if await menu_dl.count() > 0 and await menu_dl.is_visible():
                    return await self._download_pdf_and_render(page, menu_dl, output_dir, log_cb)

            header_buttons = await self._inspect_studio_header_buttons(page)
            if log_cb:
                log_cb(
                    f"[NotebookLM] Nie znaleziono opcji Download PDF (przyciski w górnym pasku Studio: {header_buttons}) "
                    "— przechodzę do Metody B (screenshot slajdów Studio)..."
                )
        except Exception as exc:
            header_buttons = await self._inspect_studio_header_buttons(page)
            if log_cb:
                log_cb(
                    f"[NotebookLM] Eksport PDF nie powiódł się ({exc}). "
                    f"Przyciski wykryte w górnym pasku Studio: {header_buttons} — przechodzę do Metody B (screenshot slajdów Studio)..."
                )

        # Metoda B (fallback): oznacz wszystkie widoczne obrazy/canvas slajdów (>=180px) w prawej połowie Studio
        tagged_count: int = await page.evaluate(
            """() => {
                const rightThreshold = window.innerWidth * 0.45;
                document.querySelectorAll('[data-nlm-slide-idx]').forEach(el => el.removeAttribute('data-nlm-slide-idx'));
                const media = Array.from(document.querySelectorAll('img, canvas'));
                let idx = 0;
                for (const el of media) {
                    const rect = el.getBoundingClientRect();
                    if (rect.x < rightThreshold || rect.width < 180 || rect.height < 90) continue;
                    const style = window.getComputedStyle(el);
                    if (style.visibility === 'hidden' || style.display === 'none') continue;
                    idx += 1;
                    el.setAttribute('data-nlm-slide-idx', String(idx));
                }
                return idx;
            }"""
        )

        paths: list[Path] = []
        titles: list[str] = []
        texts: list[str] = []
        if tagged_count > 0:
            for idx in range(1, tagged_count + 1):
                slide_el = page.locator(f'[data-nlm-slide-idx="{idx}"]').first
                png_path = output_dir / f"slide_{idx:02d}.png"
                try:
                    await slide_el.scroll_into_view_if_needed()
                    await page.wait_for_timeout(300)
                    await slide_el.screenshot(path=str(png_path))
                    paths.append(png_path)
                    titles.append(f"Slajd {idx}")
                    texts.append("")
                    if log_cb:
                        log_cb(f"[NotebookLM] Zapisano slajd {png_path.name} (screenshot elementu Studio).")
                except Exception:
                    pass
            if paths:
                return paths, titles, texts

        raise RuntimeError(
            "Nie udało się pobrać pliku PDF ani wyrenderować rzeczywistych slajdów PNG z NotebookLM (brak cichego fallbacku)."
        )

    async def _request_narration_json(
        self,
        page: Any,
        slide_count: int,
        slide_titles: list[str] | None = None,
        log_cb: Callable[[str], None] | None = None,
    ) -> list[dict[str, Any]]:
        """Wysyła prompt o N slajdów, czeka na NOWĄ odpowiedź (3s stabilności) i parsuje JSON bez cytowań."""
        chat_input = page.locator(
            "textarea[placeholder*='Ask a question or create something' i], "
            "textarea[placeholder*='Ask a question' i], "
            "textarea[placeholder*='Ask' i], "
            "textarea[placeholder*='Zapytaj' i], "
            "textarea"
        ).last
        if await chat_input.count() == 0:
            if log_cb:
                log_cb("[NotebookLM] Brak pola czatu w notatniku — używam tekstu wyciągniętego z PDF.")
            return []

        titles_list = slide_titles or [f"Slajd {i}" for i in range(1, slide_count + 1)]
        lista_tytulow = "; ".join(f"{i}. {t}" for i, t in enumerate(titles_list[:slide_count], start=1))
        prompt = (
            f"Na podstawie pobranej prezentacji (dokładnie {slide_count} slajdów: {lista_tytulow}) "
            "wygeneruj czysty JSON bez markdowna i bez przypisów: "
            '{"slides": [{"index": 1, "title": "...", '
            '"subtitle_text": "Oryginalna, poprawna pisownia do napisów na ekranie (2-3 zdania po polsku)", '
            '"tts_text": "Wersja fonetyczna pod polskiego lektora (wszystkie liczby, daty, skróty i obce nazwy zapisane słownie/fonetycznie)"}]}. '
            f"Tablica MUSI mieć dokładnie {slide_count} elementów.\n"
            f"{TTS_POLONIZATION_RULES}"
        )

        msg_locator = page.locator(".message-content, [data-testid*='response'], article")
        prev_count = await msg_locator.count()

        await chat_input.fill(prompt)
        await chat_input.press("Enter")

        # Czekaj do 60s na NOWĄ odpowiedź (count > prev_count) oraz 3s stabilnego tekstu (koniec streamingu)
        deadline = time.monotonic() + 60.0
        raw_reply = ""
        last_text = ""
        stable_sec = 0

        while time.monotonic() < deadline:
            await page.wait_for_timeout(1000)
            cur_count = await msg_locator.count()
            if cur_count <= prev_count:
                continue

            current_text: str = await page.evaluate(
                """() => {
                    const nodes = Array.from(document.querySelectorAll('.message-content, [data-testid*="response"], article'));
                    if (nodes.length === 0) return '';
                    const clone = nodes[nodes.length - 1].cloneNode(true);
                    clone.querySelectorAll('sup, button, [class*="citation"], .citation-marker').forEach(el => el.remove());
                    return (clone.innerText || clone.textContent || '').trim();
                }"""
            )
            if current_text and current_text == last_text:
                stable_sec += 1
            else:
                last_text = current_text
                stable_sec = 0

            raw_reply = current_text
            if current_text and stable_sec >= 3:
                break

        if not raw_reply:
            if log_cb:
                log_cb(
                    f"[NotebookLM] Czat nie wygenerował nowej odpowiedzi w ciągu 60s (prev_count={prev_count}) "
                    "— używam realnego tekstu stron z PDF."
                )
            return []

        start_idx = raw_reply.find("{")
        end_idx = raw_reply.rfind("}")
        candidate = raw_reply[start_idx : end_idx + 1] if (start_idx != -1 and end_idx > start_idx) else raw_reply
        parsed = self.parse_narration_json(candidate, slide_count)

        if log_cb:
            log_cb(f"[NotebookLM] Sparsowano narrację JSON dla {len(parsed)}/{slide_count} slajdów.")
            if len(parsed) != slide_count:
                snippet = re.sub(r"\s+", " ", raw_reply)[:220]
                log_cb(
                    f"[NotebookLM] Niepełny/błędny JSON z czatu ({len(parsed)}/{slide_count}) — "
                    f"fragment odpowiedzi: '{snippet}'. Brakujące slajdy uzupełniam tekstem z PDF."
                )
        return parsed

    @staticmethod
    def parse_narration_json(raw_text: str, expected_count: int) -> list[dict[str, Any]]:
        """Czyści odpowiedź NotebookLM z markdowna i przypisów cytowań, a następnie parsuje JSON narracji."""
        cleaned = re.sub(r"```(?:json)?|```", "", raw_text or "", flags=re.IGNORECASE).strip()
        # Usuń znaczniki cytowań w nawiasach [1], [1, 2] oraz luźne cyfry przypisów przed '"' lub po '"'/'}'
        cleaned = re.sub(r" ?\[\s*\d+(?:\s*,\s*\d+)*\s*\]", "", cleaned)
        cleaned = re.sub(r'(?<=[.!?])\s*\d+(?:\s*,\s*\d+)*(?=\s*")', "", cleaned)
        cleaned = re.sub(r'(?<=["}])\s*\d+(?:\s*,\s*\d+)*(?=\s*[,}\]])', "", cleaned)

        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            return []
        try:
            payload = json.loads(match.group(0))
            slides = payload.get("slides", [])
            if isinstance(slides, list):
                return slides[:expected_count]
        except Exception:
            return []
        return []
