"""Cel pliku:
    Uruchamianie generowania Slide Deck.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

from typing import Any, Callable


class StudioGenerationMixin:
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
