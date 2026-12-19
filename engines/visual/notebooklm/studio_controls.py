"""Cel pliku:
    Obsluga kontrolek i artefaktow Studio.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

import re
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlsplit


async def close_open_dropdowns(page: Any, log_cb: Callable[[str], None] | None = None) -> None:
    """Zamyka otwarte listy Angular CDK (`mat-select` / `.cdk-overlay-transparent-backdrop`), zanim zostaną kliknięte kolejne przyciski."""
    backdrop = page.locator(".cdk-overlay-transparent-backdrop.cdk-overlay-backdrop-showing")
    try:
        if await backdrop.count() == 0 or not await backdrop.first.is_visible():
            return
    except Exception:
        return

    try:
        await page.keyboard.press("Escape")
        await backdrop.first.wait_for(state="hidden", timeout=1500)
        return
    except Exception:
        pass

    try:
        header = page.locator(
            "mat-dialog-container h1, mat-dialog-container h2, [role='dialog'] h1, [role='dialog'] h2"
        ).last
        if await header.count() > 0 and await header.is_visible():
            await header.click(force=True)
        else:
            dialog_box = await page.locator("mat-dialog-container, [role='dialog']").last.bounding_box()
            if dialog_box:
                await page.mouse.click(dialog_box["x"] + 24, dialog_box["y"] + 20)
        await backdrop.first.wait_for(state="hidden", timeout=1500)
    except Exception:
        if log_cb:
            log_cb("[NotebookLM] Ostrzeżenie: nakładka `.cdk-overlay-transparent-backdrop` nadal widoczna po próbie zamknięcia.")


class StudioControlsMixin:
    @staticmethod
    def clean_source_url(raw_url: str) -> str:
        """Odcina prefiksy przekierowań Google (`google.com/search?q=`, `url?q=`) i zwraca czysty URL."""
        url = (raw_url or "").strip()
        if not url:
            return ""

        lower = url.lower()
        if "google.com/search?" in lower or "google.com/url?" in lower:
            parsed = urlsplit(url)
            q_vals = parse_qs(parsed.query).get("q")
            if q_vals and q_vals[0]:
                candidate = unquote(q_vals[0]).strip()
            elif "?q=" in url:
                candidate = unquote(url.split("?q=", 1)[-1]).split("&", 1)[0].strip()
            else:
                candidate = url
            if candidate.startswith("http"):
                return candidate
        return url

    async def _dismiss_studio_promo_banner(self, page: Any) -> None:
        """Zamyka ewentualny baner promocyjny w panelu Studio (przycisk x obok 'Try it')."""
        try:
            promo_btn = page.locator(
                ':has-text("Try it") button[aria-label*="Close" i], '
                ':has-text("Try it") button[aria-label*="Dismiss" i], '
                ':has-text("Try it") button:has(mat-icon:has-text("close")), '
                ':has-text("Try it") button:has-text("×"), '
                'button[aria-label*="Close" i]:near(:text("Try it"))'
            ).first
            if await promo_btn.count() > 0 and await promo_btn.is_visible():
                await promo_btn.click()
                await page.wait_for_timeout(400)
        except Exception:
            pass

    async def _find_right_half_download_button(self, page: Any) -> Any | None:
        """Znajduje widoczny przycisk Download / Pobierz w prawej połowie ekranu (rect.x > window.innerWidth * 0.5)."""
        candidates = page.locator(
            'button[aria-label*="Download" i], '
            'button[aria-label*="Pobierz" i], '
            'button[mattooltip*="Download" i], '
            'button[mattooltip*="Pobierz" i], '
            'button:has(mat-icon:has-text("download")), '
            'button:has(mat-icon:has-text("file_download"))'
        )
        vp = page.viewport_size or {"width": 1440}
        half_w = (await page.evaluate("() => window.innerWidth")) * 0.5 if hasattr(page, "evaluate") else vp["width"] * 0.5
        count = await candidates.count()
        for i in range(count):
            btn = candidates.nth(i)
            try:
                if not await btn.is_visible():
                    continue
                box = await btn.bounding_box()
                if box and box["x"] > half_w:
                    return btn
            except Exception:
                continue
        return None

    async def _open_ready_artifact_and_verify(
        self,
        page: Any,
        ready_coords: dict[str, Any],
        log_cb: Callable[[str], None] | None = None,
    ) -> bool:
        """Klika w tytuł gotowej prezentacji (40% szerokości, omijając ⋮) i weryfikuje otwarcie podglądu do 8s."""
        x = int(ready_coords["x"])
        y = int(ready_coords["y"])
        label = str(ready_coords.get("label") or "").strip()

        await page.mouse.click(x, y)

        for sec in range(1, 9):
            await page.wait_for_timeout(1000)
            state = await self._inspect_studio_slide_state(page)
            dl_btn = await self._find_right_half_download_button(page)
            viewer_open = (
                not state.get("creation_tiles_visible", True)
                or int(state.get("visible_slide_count", 0)) >= 2
                or dl_btn is not None
            )
            if viewer_open:
                if log_cb:
                    log_cb("[NotebookLM] Podgląd prezentacji otwarty — szukam przycisku Download PDF...")
                return True

            if sec == 4 and state.get("creation_tiles_visible", True):
                if log_cb:
                    log_cb(f"[NotebookLM] Kafelki Studio nadal widoczne po 4s — ponawiam kliknięcie tytułu '{label}'...")
                clicked_title = False
                if label:
                    try:
                        title_loc = page.get_by_text(label, exact=False).last
                        if await title_loc.count() > 0 and await title_loc.is_visible():
                            box = await title_loc.bounding_box()
                            if box and box["x"] > 0:
                                await page.mouse.click(box["x"] + box["width"] * 0.40, box["y"] + box["height"] / 2)
                                clicked_title = True
                    except Exception:
                        clicked_title = False
                if not clicked_title:
                    try:
                        await page.evaluate(
                            """([cx, cy]) => {
                                const el = document.elementFromPoint(cx, cy);
                                const row = el ? (el.closest('mat-card, [role="button"], [role="listitem"], div') || el) : null;
                                if (row && typeof row.click === 'function') row.click();
                            }""",
                            [x, y],
                        )
                    except Exception:
                        pass

        return False

    async def _expand_studio_panel_if_collapsed(
        self,
        page: Any,
        log_cb: Callable[[str], None] | None = None,
    ) -> None:
        """Sprawdza, czy panel Studio jest zwinięty, i klika przycisk rozwijania panelu Studio."""
        expand_btn = page.locator(
            'button[aria-label*="Expand studio" i], '
            'button[mattooltip*="Expand studio" i], '
            'button[aria-label*="Rozwiń" i][aria-label*="Studio" i]'
        ).first
        try:
            if await expand_btn.count() > 0 and await expand_btn.is_visible():
                await expand_btn.click()
                if log_cb:
                    log_cb("[NotebookLM] Rozwinięto panel Studio.")
                await page.wait_for_timeout(1500)
        except Exception:
            pass

    @staticmethod
    async def close_open_dropdowns(page: Any, log_cb: Callable[[str], None] | None = None) -> None:
        """Deleguje zamykanie otwartych nakładek CDK do modułowej funkcji pomocniczej."""
        await close_open_dropdowns(page, log_cb=log_cb)
