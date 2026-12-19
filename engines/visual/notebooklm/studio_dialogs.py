"""Cel pliku:
    Konfiguracja dialogu i zmiana tytulu.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

from typing import Any, Callable
from .studio_automation import close_open_dropdowns


class StudioDialogsMixin:
    async def _fill_customize_slide_deck_dialog(
        self,
        page: Any,
        combined_prompt: str,
        nlm_format: str = "Presenter Slides",
        nlm_length: str = "Default",
        nlm_language: str = "polski",
        log_cb: Callable[[str], None] | None = None,
    ) -> bool:
        """Wypełnia okno Customize Slide Deck (format, długość, język, prompt) i bezpiecznie klika Generate."""
        dialog = page.locator("mat-dialog-container, [role='dialog']").last
        gen_btn = dialog.locator(
            'button:has-text("Generate now"), '
            'button:has-text("Generate"), '
            'button:has-text("Generuj"), '
            'button:has-text("Create")'
        ).last
        desc_box = dialog.locator(
            'textarea[placeholder*="Describe the slide deck" i], '
            'textarea[aria-label*="Describe the slide deck" i], '
            'textarea'
        ).last

        try:
            await gen_btn.wait_for(state="visible", timeout=5000)
        except Exception:
            if await desc_box.count() == 0 or not await desc_box.is_visible():
                return False

        dialog_scope = dialog if await dialog.count() > 0 else page.locator(".cdk-overlay-pane").last
        for option_label in (nlm_format, nlm_length):
            if not option_label:
                continue
            try:
                opt = dialog_scope.get_by_text(option_label, exact=False).first
                if await opt.count() > 0 and await opt.is_visible():
                    await opt.click()
                    await page.wait_for_timeout(200)
            except Exception:
                pass
        await close_open_dropdowns(page, log_cb=log_cb)

        if nlm_language:
            try:
                lang_trigger = dialog_scope.locator('mat-select, select, [role="combobox"]').first
                if await lang_trigger.count() > 0 and await lang_trigger.is_visible():
                    cur_lang = (await lang_trigger.inner_text()).lower()
                    if nlm_language.lower() not in cur_lang:
                        await lang_trigger.click()
                        await page.wait_for_timeout(300)
                        lang_opt = page.locator(
                            f'mat-option:has-text("{nlm_language}"), [role="option"]:has-text("{nlm_language}")'
                        ).first
                        if await lang_opt.count() > 0 and await lang_opt.is_visible():
                            await lang_opt.click()
                            await page.wait_for_timeout(200)
                        else:
                            await page.keyboard.press("Escape")
                            await page.wait_for_timeout(150)
            except Exception:
                pass
            await close_open_dropdowns(page, log_cb=log_cb)

        if combined_prompt:
            try:
                if await desc_box.count() > 0 and await desc_box.is_visible():
                    await desc_box.click()
                    await desc_box.fill(combined_prompt)
                    if log_cb:
                        log_cb(f"[NotebookLM] Wpisano połączony styl + brief ({len(combined_prompt)} znaków) do Customize Slide Deck.")
                    await page.wait_for_timeout(300)
            except Exception:
                pass

        await close_open_dropdowns(page, log_cb=log_cb)

        if await gen_btn.count() == 0 or not await gen_btn.is_visible():
            return False

        for _ in range(15):
            try:
                if await gen_btn.is_enabled():
                    break
            except Exception:
                break
            await page.wait_for_timeout(200)

        try:
            await gen_btn.click(timeout=5000)
            if log_cb:
                log_cb("[NotebookLM] Kliknięto Generate now / Generate w oknie Customize Slide Deck.")
            return True
        except Exception as click_exc:
            if log_cb:
                log_cb(
                    f"[NotebookLM] Pierwsze kliknięcie Generate zablokowane ({click_exc}) — "
                    "wysyłam Escape i ponawiam z force=True..."
                )
            try:
                await page.keyboard.press("Escape")
            except Exception:
                pass
            await page.wait_for_timeout(300)
            try:
                await gen_btn.click(force=True, timeout=5000)
                if log_cb:
                    log_cb("[NotebookLM] Kliknięto Generate (fallback force=True).")
                return True
            except Exception as force_exc:
                if log_cb:
                    log_cb(
                        f"[NotebookLM] Fallback force=True nie powiódł się ({force_exc}) — "
                        "wywołuję kliknięcie bezpośrednio w DOM (el.click())..."
                    )
                await gen_btn.evaluate("el => el.click()")
                if log_cb:
                    log_cb("[NotebookLM] Kliknięto Generate przez DOM evaluate (el.click()).")
                return True

    async def _rename_notebook(
        self,
        page: Any,
        topic: str,
        log_cb: Callable[[str], None] | None = None,
    ) -> None:
        """Zmienia tytuł `Untitled notebook` w lewym górnym rogu na temat filmu."""
        clean_title = (topic or "").strip()
        if not clean_title:
            return

        title_input = page.locator(
            'input[value="Untitled notebook"], '
            'input[value="Notatnik bez tytułu"], '
            'input[aria-label*="title" i], '
            'input[aria-label*="tytuł" i], '
            '[aria-label*="title" i][contenteditable="true"]'
        ).first
        try:
            await title_input.wait_for(state="visible", timeout=8000)
            await title_input.click()
            await title_input.fill(clean_title)
            await title_input.press("Enter")
            if log_cb:
                log_cb(f"[NotebookLM] Ustawiono tytuł notatnika: {clean_title}")
            await page.wait_for_timeout(600)
        except Exception:
            pass
