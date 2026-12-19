"""Cel pliku:
    Eksport slajdow ze Studio.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable


class ExtractorsExportMixin:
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
