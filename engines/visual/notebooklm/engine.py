"""
Cel pliku:
    Główna klasa `NotebookLMVisualEngine` łącząca sesję Playwright, obsługę Studio, style wizualne i ekstraktory slajdów.

Format danych wejściowych:
    `source` (URL lub słownik z tematem i briefem), `output_dir`, `aspect_ratio`.

Format danych wyjściowych:
    Lista obiektów `VisualAsset` gotowych dla VoiceStudio i FFmpegComposer.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Callable

from playwright.async_api import async_playwright

from engines.base import BaseVisualEngine, VisualAsset, resolve_dimensions
from engines.gemini_web_bot import CHROME_PROFILE_LOCK, launch_visible_chrome, live_preview_stream
from engines.visual.notebooklm.browser_session import NotebookLMBrowserMixin
from engines.visual.notebooklm.extractors import NotebookLMExtractorsMixin
from engines.visual.notebooklm.notebook_creator import NotebookLMCreatorMixin
from engines.visual.notebooklm.studio_automation import NotebookLMStudioMixin, close_open_dropdowns
from engines.visual.notebooklm.studio_modals import NotebookLMStudioModalsMixin
from engines.visual.notebooklm.styles import NotebookLMStylesMixin


class NotebookLMVisualEngine(
    NotebookLMStylesMixin,
    NotebookLMBrowserMixin,
    NotebookLMStudioMixin,
    NotebookLMStudioModalsMixin,
    NotebookLMCreatorMixin,
    NotebookLMExtractorsMixin,
    BaseVisualEngine,
):
    """Automatyzuje Google NotebookLM (Studio -> Slide Deck -> PNG + narracja JSON)."""

    engine_id = "notebooklm"

    display_name = "NotebookLM (@Gemini Notebook Auto)"

    description = "Otwiera URL notatnika w trwałym profilu Chrome, generuje Slide Deck w Studio i pobiera narrację JSON."

    input_type = "url"

    supports_status_check = True

    ui_fields = [
        {
            "name": "notebook_url",
            "label": "Adres URL notatnika NotebookLM",
            "type": "url",
            "placeholder": "https://notebooklm.google.com/notebook/...",
        }
    ]

    async def render_slides(
        self,
        source: dict[str, Any] | str,
        output_dir: Path,
        aspect_ratio: str = "16:9",
        log_cb: Callable[[str], None] | None = None,
        preview_cb: Callable[[str], None] | None = None,
    ) -> list[VisualAsset]:
        """Automatyzuje NotebookLM (tworzy notatnik lub otwiera gotowy notatnik) i eksportuje slajdy."""
        topic = ""
        notebook_url = ""
        notebook_title = ""
        nlm_style = "casino_emerald_gold"
        nlm_brief = ""
        nlm_format = "Presenter Slides"
        nlm_length = "Default"
        nlm_language = "polski"
        source_mode = "auto_research"
        local_context = ""

        if isinstance(source, dict):
            topic = str(source.get("topic") or source.get("project_title") or "").strip()
            notebook_url = str(source.get("notebook_url") or source.get("url") or "").strip()
            notebook_title = str(source.get("notebook_title") or "").strip()
            nlm_style = str(source.get("nlm_style") or nlm_style).strip()
            nlm_brief = str(source.get("nlm_brief") or "").strip()
            nlm_format = str(source.get("nlm_format") or nlm_format).strip()
            nlm_length = str(source.get("nlm_length") or nlm_length).strip()
            nlm_language = str(source.get("nlm_language") or nlm_language).strip()
            source_mode = str(source.get("source_mode") or source_mode).strip()
            local_context = str(source.get("local_context") or "").strip()
            if not topic and notebook_title:
                topic = notebook_title
        else:
            raw_source = str(source).strip()
            if raw_source.startswith("http"):
                notebook_url = raw_source
            else:
                topic = raw_source

        use_local_sources = source_mode == "local_sources" and bool(local_context)
        use_existing_notebook = bool(notebook_url.startswith("http") or notebook_title) and not use_local_sources
        has_topic_to_research = bool(topic and not use_existing_notebook and not use_local_sources)
        if not has_topic_to_research and not use_existing_notebook and not use_local_sources:
            raise ValueError("Podaj temat do wyszukania w NotebookLM albo wybierz istniejący notatnik.")

        used, limit = self._read_daily_usage()
        if used >= limit:
            raise RuntimeError(
                f"Osiągnięto dzienny limit NotebookLM ({used}/{limit}). "
                "Spróbuj ponownie jutro lub zwiększ `visual.notebooklm.daily_limit` w config.json."
            )

        cfg = self._nlm_cfg()
        profile_dir = self._profile_dir_path()
        output_dir.mkdir(parents=True, exist_ok=True)
        timeout_ms = int(cfg.get("timeout_ms", 180000))
        width, height = resolve_dimensions(aspect_ratio)

        if log_cb:
            log_cb(f"[NotebookLM] Otwieranie Microsoft Edge ({profile_dir})...")

        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir, accept_downloads=True, log_cb=log_cb)
                page = await context.new_page()
                await page.bring_to_front()

                try:
                    async with live_preview_stream(page, preview_cb):
                        target_url = notebook_url if notebook_url.startswith("http") else "https://notebooklm.google.com/"
                        if log_cb:
                            log_cb(f"[NotebookLM] Ładowanie strony {target_url}...")
                        await page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
                        await page.bring_to_front()
                        await page.wait_for_timeout(2000)
                        try:
                            page_title = await page.title()
                        except Exception:
                            page_title = "(brak tytułu)"
                        if log_cb:
                            log_cb(f"[NotebookLM] Widzę stronę: URL={page.url} | Tytuł='{page_title}'")

                        # Jeśli wymagane jest pierwsze logowanie Google, poczekaj aż użytkownik się zaloguje
                        if "accounts.google.com" in page.url.lower():
                            if log_cb:
                                log_cb("[NotebookLM] Zaloguj się na konto Google w otwartym oknie Edge...")
                            for _ in range(90):
                                await page.wait_for_timeout(2000)
                                if "accounts.google.com" not in page.url.lower():
                                    break
                            else:
                                raise RuntimeError("Upłynął czas oczekiwania na logowanie Google w NotebookLM.")

                        # Obsługa strony powitalnej /trynow (Gemini Notebook)
                        await self._ensure_notebook_workspace_ready(page, log_cb=log_cb)

                        # Wykrywanie komunikatu o przekroczeniu limitu po stronie Google NLM
                        body_text = (await page.locator("body").inner_text()).lower()
                        if "daily limit" in body_text or "limit reached" in body_text or "quota exceeded" in body_text:
                            raise RuntimeError("NotebookLM zgłosił przekroczenie dziennego limitu generowania po stronie konta.")

                        if use_existing_notebook:
                            if not notebook_url.startswith("http") and notebook_title:
                                if log_cb:
                                    log_cb(f"[NotebookLM] Otwieranie istniejącego notatnika: {notebook_title}...")
                                card = page.get_by_text(notebook_title, exact=True).first
                                if await card.count() == 0:
                                    card = page.get_by_text(notebook_title, exact=False).first
                                await card.wait_for(state="visible", timeout=20000)
                                await card.scroll_into_view_if_needed()
                                await card.click()
                                await page.wait_for_timeout(2500)
                            if log_cb:
                                log_cb("[NotebookLM] Oczekiwanie na załadowanie paneli Sources i Studio w gotowym notatniku...")
                            await page.wait_for_timeout(3000)
                            try:
                                await page.wait_for_function(
                                    "() => !document.querySelector('[role=\"progressbar\"], mat-spinner, .loading-spinner')",
                                    timeout=25000,
                                )
                            except Exception:
                                pass
                        elif use_local_sources:
                            await self._create_notebook_from_pasted_text(
                                page,
                                title=topic or "Lokalna Baza Wiedzy",
                                context_text=local_context,
                                log_cb=log_cb,
                            )
                            await self._rename_notebook(page, topic or "Lokalna Baza Wiedzy", log_cb)
                        elif has_topic_to_research:
                            await self._create_notebook_and_fast_research(
                                page,
                                topic=topic,
                                log_cb=log_cb,
                            )
                            await self._rename_notebook(page, topic, log_cb)

                        if log_cb:
                            log_cb("[NotebookLM] Sprawdzam panel Studio pod kątem gotowego Slide Decku...")

                        studio_btn = page.get_by_role("button", name=re.compile(r"studio", re.I)).first
                        if await studio_btn.count() > 0 and await studio_btn.is_visible():
                            await studio_btn.click()
                            await page.wait_for_timeout(1000)

                        await self._expand_studio_panel_if_collapsed(page, log_cb)

                        studio_state = await self._inspect_studio_slide_state(page)
                        skip_generation = False

                        if not studio_state.get("is_generating") and int(studio_state.get("visible_slide_count", 0)) >= 2:
                            if log_cb:
                                log_cb("[NotebookLM] Podgląd prezentacji otwarty — szukam przycisku Download PDF...")
                            skip_generation = True
                        elif not studio_state.get("is_generating") and studio_state.get("ready_artifact_coords"):
                            coords = studio_state["ready_artifact_coords"]
                            if log_cb:
                                log_cb(
                                    f"[NotebookLM] Wykryto gotowy Slide Deck na liście Studio ({coords.get('label', 'prezentacja')}) — otwieram bez ponownego generowania..."
                                )
                            opened = await self._open_ready_artifact_and_verify(page, coords, log_cb)
                            if opened:
                                skip_generation = True

                        if not skip_generation:
                            if not nlm_brief:
                                nlm_brief = await self._extract_brief_on_page(page, log_cb=log_cb)
                            combined_prompt = self.compose_slide_deck_prompt(nlm_style, nlm_brief)
                            if log_cb:
                                log_cb(
                                    f"[NotebookLM] Otwieranie Customize Slide Deck (styl={nlm_style}, format={nlm_format}, długość={nlm_length})..."
                                )
                            await self._click_slide_deck_and_verify_started(
                                page,
                                log_cb,
                                combined_prompt=combined_prompt,
                                nlm_format=nlm_format,
                                nlm_length=nlm_length,
                                nlm_language=nlm_language,
                            )

                            max_wait_sec = 900
                            if log_cb:
                                log_cb(f"[NotebookLM] Oczekiwanie na wygenerowanie prezentacji w panelu Studio (limit {max_wait_sec}s / 15 min)...")

                            started_wait = time.monotonic()
                            next_log_sec = 20

                            while True:
                                elapsed = int(time.monotonic() - started_wait)
                                studio_state = await self._inspect_studio_slide_state(page)
                                is_generating = bool(studio_state.get("is_generating"))
                                slide_cnt = int(studio_state.get("visible_slide_count", 0))
                                ready_coords = studio_state.get("ready_artifact_coords")

                                if not is_generating:
                                    if slide_cnt >= 2:
                                        if log_cb:
                                            log_cb("[NotebookLM] Slide Deck gotowy — przechodzę do eksportu slajdów PNG...")
                                        break
                                    if elapsed >= 5 and ready_coords:
                                        opened = await self._open_ready_artifact_and_verify(page, ready_coords, log_cb)
                                        if opened:
                                            if log_cb:
                                                log_cb("[NotebookLM] Slide Deck gotowy — przechodzę do eksportu slajdów PNG...")
                                            break

                                if elapsed >= max_wait_sec:
                                    raise TimeoutError(f"Przekroczono limit {max_wait_sec}s oczekiwania na wygenerowanie Slide Decku w NotebookLM.")

                                if elapsed >= next_log_sec:
                                    if log_cb:
                                        log_cb(f"[NotebookLM] Generowanie Slide Decku w toku... ({elapsed}s / 900s)")
                                    next_log_sec += 20

                                await page.wait_for_timeout(5000)

                        png_paths, slide_titles, slide_texts = await self._export_slides_to_png(page, output_dir, width, height, log_cb)
                        if not png_paths:
                            raise RuntimeError("Nie udało się pobrać PDF ani wyrenderować żadnego slajdu PNG z NotebookLM.")

                        if log_cb:
                            log_cb(f"[NotebookLM] Wysyłanie promptu o czysty JSON z narracją dla {len(png_paths)} slajdów...")

                        narrations = await self._request_narration_json(
                            page,
                            len(png_paths),
                            slide_titles=slide_titles,
                            log_cb=log_cb,
                        )
                        self._increment_daily_usage()

                        assets: list[VisualAsset] = []
                        for idx, png_path in enumerate(png_paths, start=1):
                            item = narrations[idx - 1] if idx - 1 < len(narrations) else {}
                            pdf_text_fallback = (slide_texts[idx - 1] if idx - 1 < len(slide_texts) else "").strip()
                            default_title = (slide_titles[idx - 1] if idx - 1 < len(slide_titles) else "").strip()
                            subtitle_text = (
                                (item.get("subtitle_text") or item.get("narration") or "").strip()
                                or pdf_text_fallback
                                or default_title
                            )
                            tts_text = (item.get("tts_text") or "").strip() or subtitle_text
                            title_text = (item.get("title") or "").strip() or default_title or f"Klatka {idx}"
                            assets.append(
                                VisualAsset(
                                    slide_id=f"nlm_{idx:03d}",
                                    index=idx,
                                    image_path=str(png_path),
                                    narration=subtitle_text,
                                    subtitle_text=subtitle_text,
                                    tts_text=tts_text,
                                    title=title_text,
                                    width=width,
                                    height=height,
                                )
                            )
                        return assets
                finally:
                    try:
                        await page.close()
                    except Exception:
                        pass
                    await context.close()