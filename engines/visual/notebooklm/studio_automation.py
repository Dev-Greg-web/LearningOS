"""
Cel pliku:
    Wykrywanie i obsługa kafelków panelu Studio NotebookLM oraz zamykanie nakładek Angular CDK.

Format danych wejściowych:
    Strona Playwright `page` otwartego notatnika NotebookLM.

Format danych wyjściowych:
    Status gotowych artefaktów i koordynaty przycisku Slide Deck.

Klucze używane z `config.json`:
    Brak.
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


class NotebookLMStudioMixin:
    """Obsługa panelu Studio po prawej stronie w NotebookLM."""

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

    async def _inspect_studio_slide_state(self, page: Any) -> dict[str, Any]:
        """Sprawdza w prawej części ekranu (Studio), czy trwa generowanie, widać kafelki, slajdy lub gotowy wpis."""
        return await page.evaluate(
            """() => {
                const rightThreshold = window.innerWidth * 0.45;
                const genRe = /Generating Slide Deck|Looking through sources|Generowanie/i;
                const tileExact = new Set([
                    'audio overview', 'video overview', 'mind map', 'reports',
                    'flashcards', 'quiz', 'infographic', 'slide deck', 'data table',
                    'prezentacja', 'tabela danych', 'mapa myśli', 'raporty', 'fiszki',
                    'add note', 'dodaj notatkę'
                ]);
                const ignoreLabels = [
                    'studio output will be saved here',
                    'generating', 'looking through sources', 'generowanie',
                    'try it', 'close', 'studio', 'customize'
                ];

                let isGenerating = false;
                let creationTilesVisible = false;
                let gridBottom = 0;

                const allEls = Array.from(document.querySelectorAll('*'));
                for (const el of allEls) {
                    if (el.closest('[role="tooltip"]')) continue;
                    const rect = el.getBoundingClientRect();
                    if (rect.width <= 0 || rect.height <= 0 || rect.x < rightThreshold) continue;
                    const style = window.getComputedStyle(el);
                    if (style.visibility === 'hidden' || style.display === 'none') continue;

                    const txt = (el.innerText || el.textContent || '').trim();
                    const lower = txt.toLowerCase();
                    if (txt && txt.length <= 160 && genRe.test(txt)) {
                        isGenerating = true;
                    }
                    if ((lower === 'audio overview' || lower === 'slide deck' || lower === 'prezentacja') && rect.bottom < window.innerHeight * 0.75) {
                        creationTilesVisible = true;
                    }
                    if (tileExact.has(lower) && rect.bottom > gridBottom && rect.bottom < window.innerHeight * 0.75) {
                        gridBottom = rect.bottom;
                    }
                }

                let slideCount = 0;
                const mediaEls = Array.from(document.querySelectorAll('img, canvas'));
                for (const m of mediaEls) {
                    const rect = m.getBoundingClientRect();
                    if (rect.x < rightThreshold || rect.width < 180 || rect.height < 90) continue;
                    const style = window.getComputedStyle(m);
                    if (style.visibility === 'hidden' || style.display === 'none') continue;
                    slideCount += 1;
                }

                let readyCoords = null;
                if (!isGenerating) {
                    const candidates = Array.from(
                        document.querySelectorAll(
                            '[data-testid*="artifact" i], [class*="artifact" i], [class*="studio-output" i], mat-card, [role="listitem"], [role="button"], div'
                        )
                    );
                    for (const el of candidates) {
                        if (el.closest('[role="tooltip"]')) continue;
                        const rect = el.getBoundingClientRect();
                        if (rect.x < rightThreshold || rect.width < 120 || rect.height < 36 || rect.height > 220) continue;
                        const isExplicitArtifact = el.matches('[data-testid*="artifact" i], [class*="artifact" i]');
                        if (!isExplicitArtifact && gridBottom > 0 && rect.top < gridBottom + 8) continue;

                        const style = window.getComputedStyle(el);
                        if (style.visibility === 'hidden' || style.display === 'none' || style.cursor === 'auto' && !isExplicitArtifact && !el.closest('button, [role="button"]')) {
                            if (!isExplicitArtifact && el.tagName === 'DIV' && !el.querySelector('mat-icon')) continue;
                        }

                        const rawText = (el.innerText || '').trim();
                        if (!rawText || rawText.length < 3 || rawText.length > 260) continue;
                        const lower = rawText.toLowerCase();
                        if (tileExact.has(lower)) continue;
                        if (ignoreLabels.some(ig => lower.includes(ig))) continue;
                        if (genRe.test(rawText)) continue;

                        const hasPresentationCue =
                            lower.includes('sources ·') ||
                            lower.includes('źród') ||
                            lower.includes('slide') ||
                            lower.includes('deck') ||
                            lower.includes('prezentacj') ||
                            Boolean(el.querySelector('mat-icon')) ||
                            isExplicitArtifact;
                        if (!hasPresentationCue) continue;

                        readyCoords = {
                            x: Math.round(rect.left + rect.width * 0.40),
                            y: Math.round(rect.top + rect.height / 2),
                            label: rawText.split('\\n')[0].trim().slice(0, 80)
                        };
                        break;
                    }
                }

                return {
                    is_generating: isGenerating,
                    creation_tiles_visible: creationTilesVisible,
                    visible_slide_count: slideCount,
                    ready_artifact_coords: readyCoords
                };
            }"""
        )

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

    async def _find_visible_slide_deck_coords(self, page: Any) -> dict[str, Any] | None:
        """Znajduje widoczny kafelek Slide Deck/Prezentacja w prawej połowie ekranu, ignorując ukryte tooltipy."""
        return await page.evaluate(
            """() => {
                const targets = ['slide deck', 'prezentacja'];
                const all = Array.from(document.querySelectorAll('*'));
                const matches = [];
                for (const el of all) {
                    if (el.closest('[role="tooltip"]')) continue;
                    const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
                    if (!targets.includes(txt)) continue;
                    const rect = el.getBoundingClientRect();
                    if (!(rect.width > 0 && rect.height > 0 && rect.x > window.innerWidth * 0.5)) continue;
                    const style = window.getComputedStyle(el);
                    if (style.visibility === 'hidden' || style.display === 'none' || style.opacity === '0') continue;
                    const hasSmallerMatch = Array.from(el.querySelectorAll('*')).some(child => {
                        const ct = (child.innerText || child.textContent || '').trim().toLowerCase();
                        return targets.includes(ct);
                    });
                    if (hasSmallerMatch) continue;
                    matches.push({ el, rect });
                }
                const picked = matches[0];
                if (!picked) return null;
                picked.el.scrollIntoView({ block: 'center', inline: 'center' });
                const finalRect = picked.el.getBoundingClientRect();
                const container = picked.el.closest('mat-card, .studio-card, [class*="card"], [class*="tile"], [role="listitem"]') || picked.el.parentElement || picked.el;
                let editCoords = null;
                const explicitBtn = container.querySelector(
                    'button[aria-label*="Customize" i], ' +
                    'button[mattooltip*="Customize" i], ' +
                    'button[aria-label*="Edit" i], ' +
                    'button[mattooltip*="Edit" i], ' +
                    'button[aria-label*="Edytuj" i], ' +
                    'button[aria-label*="Dostosuj" i]'
                );
                let editBtn = explicitBtn;
                if (!editBtn) {
                    const iconButtons = Array.from(container.querySelectorAll('button, [role="button"]'));
                    editBtn = iconButtons.find(btn => {
                        if (btn === picked.el || btn.contains(picked.el)) return false;
                        const br = btn.getBoundingClientRect();
                        if (br.width <= 0 || br.height <= 0 || br.width > 56 || br.height > 56) return false;
                        const iconTxt = (btn.innerText || btn.textContent || '').trim().toLowerCase();
                        return iconTxt === 'edit' || iconTxt === 'tune' || iconTxt === 'create' || !!btn.querySelector('svg, mat-icon');
                    }) || null;
                }
                if (editBtn) {
                    const er = editBtn.getBoundingClientRect();
                    if (er.width > 0 && er.height > 0 && editBtn !== picked.el) {
                        editCoords = { x: Math.round(er.left + er.width / 2), y: Math.round(er.top + er.height / 2) };
                    }
                }
                return {
                    x: Math.round(finalRect.left + finalRect.width / 2),
                    y: Math.round(finalRect.top + finalRect.height / 2),
                    editCoords,
                    outerHTML: (container.outerHTML || '').slice(0, 300)
                };
            }"""
        )

    @staticmethod
    async def close_open_dropdowns(page: Any, log_cb: Callable[[str], None] | None = None) -> None:
        """Deleguje zamykanie otwartych nakładek CDK do modułowej funkcji pomocniczej."""
        await close_open_dropdowns(page, log_cb=log_cb)
