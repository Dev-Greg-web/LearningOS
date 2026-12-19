"""Cel pliku:
    Czat i ekstrakcja briefu.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

import re
import time
from typing import Any, Callable

from engines.gemini_web_bot import CHROME_PROFILE_LOCK, launch_visible_chrome
from .browser_usage import async_playwright


class BrowserBriefMixin:
    async def _send_chat_and_read_clean_reply(
        self,
        page: Any,
        prompt_text: str,
        wait_sec: float = 60.0,
        log_cb: Callable[[str], None] | None = None,
    ) -> str:
        """Wysyła prompt do czatu NotebookLM, czeka na NOWĄ stabilną odpowiedź (3s) i usuwa przypisy cytowań."""
        chat_input = page.locator(
            "textarea[placeholder*='Ask a question or create something' i], "
            "textarea[placeholder*='Ask a question' i], "
            "textarea[placeholder*='Ask' i], "
            "textarea[placeholder*='Zapytaj' i], "
            "textarea"
        ).last
        if await chat_input.count() == 0:
            if log_cb:
                log_cb("[NotebookLM] Brak pola czatu w notatniku.")
            return ""

        msg_locator = page.locator(".message-content, [data-testid*='response'], article")
        prev_count = await msg_locator.count()

        await chat_input.fill(prompt_text)
        await chat_input.press("Enter")

        deadline = time.monotonic() + wait_sec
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

        cleaned = re.sub(r" ?\[\s*\d+(?:\s*,\s*\d+)*\s*\]", "", raw_reply).strip()
        cleaned = re.sub(r"(?<=[.!?])\s*\d+(?:\s*,\s*\d+)*(?=\s*(?:\n|$))", "", cleaned).strip()
        return cleaned

    async def _extract_brief_on_page(
        self,
        page: Any,
        log_cb: Callable[[str], None] | None = None,
    ) -> str:
        """Wysyła w czacie otwartego notatnika prompt wyciągający esencję pod prezentację i zwraca czysty brief."""
        if log_cb:
            log_cb("[NotebookLM] Wyciąganie esencji z notatnika pod prezentację (AI Brief)...")
        brief = await self._send_chat_and_read_clean_reply(page, self.BRIEF_EXTRACT_PROMPT, wait_sec=75.0, log_cb=log_cb)
        if log_cb:
            log_cb(f"[NotebookLM] Pobrano esencję pod prezentację ({len(brief)} znaków).")
        return brief

    async def extract_brief(
        self,
        notebook_url: str = "",
        notebook_title: str = "",
        topic: str = "",
        log_cb: Callable[[str], None] | None = None,
    ) -> str:
        """Otwiera wskazany notatnik (lub tworzy nowy przez Fast Research) i wyciąga esencję pod prezentację."""
        clean_url = (notebook_url or "").strip()
        clean_title = (notebook_title or "").strip()
        clean_topic = (topic or "").strip()
        if not clean_url.startswith("http") and not clean_title and not clean_topic:
            raise ValueError("Podaj URL/tytuł gotowego notatnika albo temat do utworzenia nowego.")

        profile_dir = self._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir, log_cb=log_cb)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    target_url = clean_url if clean_url.startswith("http") else "https://notebooklm.google.com/"
                    await page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(2500)
                    await self._ensure_notebook_workspace_ready(page, log_cb=log_cb)

                    if not clean_url.startswith("http") and clean_title:
                        card = page.get_by_text(clean_title, exact=True).first
                        if await card.count() == 0:
                            card = page.get_by_text(clean_title, exact=False).first
                        await card.wait_for(state="visible", timeout=20000)
                        await card.scroll_into_view_if_needed()
                        await card.click()
                        await page.wait_for_timeout(3000)
                    elif not clean_url.startswith("http") and clean_topic:
                        await self._create_notebook_and_fast_research(page, topic=clean_topic, log_cb=log_cb)
                        await self._rename_notebook(page, clean_topic, log_cb)

                    return await self._extract_brief_on_page(page, log_cb=log_cb)
                finally:
                    try:
                        await page.close()
                    except Exception:
                        pass
                    await context.close()
