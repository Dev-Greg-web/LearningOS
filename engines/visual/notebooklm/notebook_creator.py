"""
Cel pliku:
    Tworzenie nowych notatników NotebookLM przez Fast Research oraz wklejony tekst źródłowy.

Format danych wejściowych:
    Strona Playwright `page`, temat lub surowy tekst oraz opcjonalne callbacki logowania.

Format danych wyjściowych:
    Utworzony i przemianowany notatnik gotowy do generowania artefaktów Studio.

Klucze używane z `config.json`:
    `visual.notebooklm.timeout_ms`.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable


class NotebookLMCreatorMixin:
    """Automatyzacja tworzenia notatników Fast Research i z wklejonego tekstu."""

    async def _click_create_notebook_button(self, page: Any, log_cb: Callable[[str], None] | None = None) -> None:
        """Obsługuje ewentualny ekran powitalny `/trynow` i klika przycisk tworzenia nowego notatnika."""
        if hasattr(self, "_dismiss_trynow_landing"):
            await self._dismiss_trynow_landing(page, log_cb=log_cb)

        create_btn = page.get_by_role(
            "button",
            name=re.compile(r"utwórz(\s*nowy)?|create(\s*new)?|new\s*notebook|nowy\s*notatnik", re.I),
        ).first
        if await create_btn.count() == 0:
            create_btn = page.locator(
                'button:has-text("Utwórz nowy"), '
                'button:has-text("Utwórz"), '
                'button:has-text("Create new"), '
                'button:has-text("New notebook"), '
                'button:has-text("Create"), '
                '[aria-label*="Utwórz" i], '
                '[aria-label*="Create" i]'
            ).first
        await create_btn.wait_for(state="visible", timeout=30000)
        await create_btn.click()
        await page.wait_for_timeout(2000)

    async def _create_notebook_and_fast_research(
        self,
        page: Any,
        topic: str,
        log_cb: Callable[[str], None] | None = None,
    ) -> None:
        """Tworzy nowy notatnik, uruchamia natywne `Search the web for new sources` (Fast Research) i klika `Import`."""
        if log_cb:
            log_cb(f"[NotebookLM] Tworzenie nowego notatnika dla: {topic}...")

        await self._click_create_notebook_button(page, log_cb=log_cb)

        # Zamknij ewentualny dymek powitalny ("Meet the new notes!") lub automatyczne okno
        await page.keyboard.press("Escape")
        await page.wait_for_timeout(600)

        search_box = page.locator(
            'textarea[placeholder*="Search the web" i], '
            'input[placeholder*="Search the web" i], '
            '[aria-label*="Search the web" i], '
            'textarea[placeholder*="Wyszukaj w internecie" i], '
            'input[placeholder*="Wyszukaj w internecie" i]'
        ).first
        await search_box.wait_for(state="visible", timeout=20000)
        await search_box.click()
        await search_box.fill(topic)
        if log_cb:
            log_cb(f"[NotebookLM] Uruchamiam Fast Research dla: {topic}...")
        await search_box.press("Enter")
        await page.wait_for_timeout(700)
        try:
            arrow_btn = page.locator(
                'button:has(mat-icon:has-text("arrow_forward")), '
                'button[aria-label*="Submit" i], '
                'button[aria-label*="Search" i], '
                'button[aria-label*="Wyślij" i]'
            ).first
            if await arrow_btn.count() > 0 and await arrow_btn.is_visible() and await arrow_btn.is_enabled():
                await arrow_btn.click()
        except Exception:
            pass

        import_btn = page.locator('button:has-text("Import"), button:has-text("Importuj")').first
        await import_btn.wait_for(state="visible", timeout=35000)
        await import_btn.click()
        if log_cb:
            log_cb("[NotebookLM] Kliknięto Import — dodawanie źródeł z Fast Research...")

        await page.wait_for_timeout(9000)
        try:
            await page.wait_for_function(
                "() => !document.querySelector('[role=\"progressbar\"], mat-spinner, .loading-spinner')",
                timeout=25000,
            )
        except Exception:
            pass
        try:
            from engines.learning_os.notebook_manager.workspace_scraper import prepend_notebook_to_list_cache

            cache_path = Path(__file__).resolve().parents[3] / "data" / "notebooks_cache.json"
            prepend_notebook_to_list_cache(cache_path, topic, getattr(page, "url", ""))
        except Exception:
            pass
        if log_cb:
            log_cb("[NotebookLM] Źródła z Fast Research załadowane — przechodzę do zmiany tytułu i Studio.")

    async def _create_notebook_from_pasted_text(
        self,
        page: Any,
        title: str,
        context_text: str,
        log_cb: Callable[[str], None] | None = None,
    ) -> None:
        """Tworzy nowy notatnik w trybie `Moje źródła` i wkleja lokalną treść (bez wyszukiwania w sieci)."""
        if log_cb:
            log_cb(f"[NotebookLM] Tworzenie notatnika z lokalnych źródeł ({len(context_text)} znaków) — pomijam szukanie w sieci...")

        await self._click_create_notebook_button(page, log_cb=log_cb)

        copied_btn = page.locator(
            'button:has-text("Copied text"), '
            'button:has-text("Wklejony tekst"), '
            '[role="button"]:has-text("Copied text"), '
            '[role="button"]:has-text("Wklejony tekst"), '
            'mat-chip:has-text("Copied text"), '
            'mat-chip:has-text("Wklejony tekst")'
        ).first
        if await copied_btn.count() == 0 or not await copied_btn.is_visible():
            add_src_btn = page.locator(
                'button:has-text("Add source"), button:has-text("Dodaj źródło"), button:has-text("Upload sources")'
            ).first
            if await add_src_btn.count() > 0 and await add_src_btn.is_visible():
                await add_src_btn.click()
                await page.wait_for_timeout(1000)

        await copied_btn.wait_for(state="visible", timeout=20000)
        await copied_btn.click()
        await page.wait_for_timeout(600)

        paste_area = page.locator(
            'textarea[placeholder*="Paste text" i], '
            'textarea[placeholder*="Wklej tekst" i], '
            '[role="dialog"] textarea, '
            '.cdk-overlay-pane textarea'
        ).last
        await paste_area.wait_for(state="visible", timeout=15000)
        await paste_area.click()
        await paste_area.fill(context_text[:95000])
        await page.wait_for_timeout(400)

        insert_btn = page.locator(
            'button:has-text("Insert"), button:has-text("Wstaw"), button:has-text("Import"), button:has-text("Dodaj")'
        ).last
        await insert_btn.wait_for(state="visible", timeout=15000)
        await insert_btn.click()
        await page.wait_for_timeout(5000)
        try:
            await page.wait_for_function(
                "() => !document.querySelector('[role=\"progressbar\"], mat-spinner, .loading-spinner')",
                timeout=20000,
            )
        except Exception:
            pass
        try:
            from engines.learning_os.notebook_manager.workspace_scraper import prepend_notebook_to_list_cache

            cache_path = Path(__file__).resolve().parents[3] / "data" / "notebooks_cache.json"
            prepend_notebook_to_list_cache(cache_path, title, getattr(page, "url", ""))
        except Exception:
            pass
        if log_cb:
            log_cb(f"[NotebookLM] Wklejono lokalną bazę wiedzy do notatnika '{title}'.")