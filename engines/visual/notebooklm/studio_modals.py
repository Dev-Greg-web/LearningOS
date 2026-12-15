"""
Cel pliku:
    Wypełnianie modala konfiguracji Slide Deck i tworzenie notatników Fast Research / z wklejonych źródeł w NotebookLM.

Format danych wejściowych:
    Strona Playwright `page`, format, długość, język oraz opis stylu/brief.

Format danych wyjściowych:
    Uruchomione generowanie Slide Deck lub utworzony notatnik.

Klucze używane z `config.json`:
    `visual.notebooklm.timeout_ms`.
"""

from __future__ import annotations

from typing import Any, Callable

from engines.visual.notebooklm.studio_automation import close_open_dropdowns


class NotebookLMStudioModalsMixin:
    """Automatyzacja modali konfiguracji i tworzenia notatników w NotebookLM."""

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

    async def _click_slide_deck_and_verify_started(
        self,
        page: Any,
        log_cb: Callable[[str], None] | None = None,
        combined_prompt: str = "",
        nlm_format: str = "Presenter Slides",
        nlm_length: str = "Default",
        nlm_language: str = "polski",
    ) -> None:
        """Rozwija Studio, otwiera Customize Slide Deck (lub klika kafelek) i weryfikuje start (max 3 próby)."""
        await self._expand_studio_panel_if_collapsed(page, log_cb)
        await self._dismiss_studio_promo_banner(page)

        # Upewnij się, że w panelu Sources jest co najmniej 1 aktywne źródło
        try:
            source_count = await page.evaluate(
                """() => {
                    const checkboxes = document.querySelectorAll('input[type="checkbox"]:checked, mat-checkbox.mat-mdc-checkbox-checked');
                    if (checkboxes.length > 0) return checkboxes.length;
                    const items = document.querySelectorAll('[data-testid*="source" i], .source-item, .source-card');
                    return items.length;
                }"""
            )
            if log_cb:
                if source_count and source_count > 0:
                    log_cb(f"[NotebookLM] Wykryto aktywne źródła w panelu Sources ({source_count}).")
                else:
                    log_cb("[NotebookLM] Ostrzeżenie: nie wykryto jawnie zaznaczonych źródeł w Sources — próbuję uruchomić Slide Deck...")
        except Exception:
            pass

        last_dom_info = "(brak danych DOM)"
        for attempt in range(1, 4):
            coords: dict[str, Any] | None = None
            for _ in range(15):
                coords = await self._find_visible_slide_deck_coords(page)
                if coords:
                    break
                await self._expand_studio_panel_if_collapsed(page, log_cb)
                await page.wait_for_timeout(1000)

            used_customize_click = False
            if coords:
                x = int(coords["x"])
                y = int(coords["y"])
                edit_coords = coords.get("editCoords")
                last_dom_info = str(coords.get("outerHTML") or "(brak outerHTML)")

                if attempt == 1 and combined_prompt:
                    await page.mouse.move(x, y)
                    await page.wait_for_timeout(400)
                    if not edit_coords:
                        refreshed = await self._find_visible_slide_deck_coords(page)
                        if refreshed:
                            edit_coords = refreshed.get("editCoords")

                if attempt == 1 and combined_prompt and edit_coords:
                    ex, ey = int(edit_coords["x"]), int(edit_coords["y"])
                    if log_cb:
                        log_cb(f"[NotebookLM] Otwieram Customize Slide Deck ikoną edycji na (x={ex}, y={ey})...")
                    await page.mouse.click(ex, ey)
                    used_customize_click = True
                elif attempt == 1:
                    if log_cb:
                        if combined_prompt:
                            log_cb(
                                "[NotebookLM] Nie znaleziono ikony ołówka Customize na kafelku — "
                                f"klikam kafelek 'Slide Deck' na (x={x}, y={y})..."
                            )
                        else:
                            log_cb(f"[NotebookLM] Znaleziono 'Slide Deck' na (x={x}, y={y}) — klikam myszką...")
                    await page.mouse.click(x, y)
                else:
                    retry_x = max(1, x - 20)
                    if log_cb:
                        log_cb(f"[NotebookLM] Ponowne kliknięcie 'Slide Deck' na (x={retry_x}, y={y}) + JS click rodzica ({attempt}/3)...")
                    await page.mouse.click(retry_x, y)
                    try:
                        await page.evaluate(
                            """([cx, cy]) => {
                                const el = document.elementFromPoint(cx, cy);
                                const parent = el ? (el.parentElement || el) : null;
                                if (parent && typeof parent.click === 'function') parent.click();
                            }""",
                            [x, y],
                        )
                    except Exception:
                        pass
            else:
                # Jeśli panel Studio mimo wszystko pozostał zwinięty, kliknij ikonę prezentacji na prawym pasku bocznym
                sidebar_icon = page.locator(
                    'button[aria-label*="Slide Deck" i], '
                    'button[mattooltip*="Slide Deck" i], '
                    'button[aria-label*="Prezentacj" i], '
                    'button:has(mat-icon:has-text("slideshow")), '
                    'button:has(mat-icon:has-text("present_to_all"))'
                ).first
                if await sidebar_icon.count() > 0 and await sidebar_icon.is_visible():
                    if log_cb:
                        log_cb("[NotebookLM] Panel Studio zwinięty — klikam ikonę prezentacji na prawym pasku bocznym...")
                    await sidebar_icon.click()
                else:
                    raise RuntimeError(
                        "Nie wykryto widocznego kafelka 'Slide Deck' / 'Prezentacja' (ani ikony w zwiniętym pasku Studio)."
                    )

            # Wypełnij okno Customize Slide Deck (format, długość, język, opis stylu + brief) i kliknij Generate now
            dialog_filled = await self._fill_customize_slide_deck_dialog(
                page,
                combined_prompt=combined_prompt,
                nlm_format=nlm_format,
                nlm_length=nlm_length,
                nlm_language=nlm_language,
                log_cb=log_cb,
            )
            if used_customize_click and not dialog_filled and coords:
                if log_cb:
                    log_cb("[NotebookLM] Okno Customize Slide Deck nie otworzyło się po kliknięciu ikony — klikam bezpośrednio kafelek Slide Deck...")
                await page.mouse.click(int(coords["x"]), int(coords["y"]))

            # Odczekaj 5s i zweryfikuj, czy zniknął napis "Studio output will be saved here"
            await page.wait_for_timeout(5000)

            placeholder_visible = False
            try:
                placeholder_loc = page.get_by_text("Studio output will be saved here", exact=False).first
                placeholder_visible = await placeholder_loc.count() > 0 and await placeholder_loc.is_visible()
            except Exception:
                placeholder_visible = False

            loader_visible = False
            try:
                loader_loc = page.locator('[role="progressbar"], mat-spinner, .loading-spinner').first
                loader_visible = await loader_loc.count() > 0 and await loader_loc.is_visible()
            except Exception:
                loader_visible = False

            if not placeholder_visible or loader_visible:
                if log_cb:
                    log_cb(f"[NotebookLM] Uruchomiono generowanie Slide Decku (próba {attempt}/3).")
                return

            if log_cb:
                log_cb(f"[NotebookLM] Kafelek Slide Deck nie uruchomił generowania — ponawiam kliknięcie ({attempt}/3)...")

        if log_cb:
            log_cb(f"[NotebookLM] Diagnostyka DOM Slide Deck: {last_dom_info}")

        raise RuntimeError(
            "Nie udało się uruchomić generowania Slide Deck w panelu Studio po 3 próbach "
            f"(komunikat 'Studio output will be saved here' nadal widoczny). Diagnostyka DOM Slide Deck: {last_dom_info}"
        )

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
