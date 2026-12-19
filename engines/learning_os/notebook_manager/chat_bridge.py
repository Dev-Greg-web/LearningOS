"""
Cel pliku:
    Chat Bridge v4.0: wysyłanie pytań do czatu NotebookLM z trybami odpowiedzi, dodawanie źródeł i przypinanie odpowiedzi.

Format danych wejściowych:
    `notebook_url`, treść promptu, tryb odpowiedzi (`mode_chip`) lub nowe źródło.

Format danych wyjściowych:
    Zaktualizowana historia czatu z cytowaniami oraz stan źródeł.

Klucze używane z `config.json`:
    `visual.notebooklm.profile_dir`, `visual.notebooklm.timeout_ms`.
"""

from __future__ import annotations

from pathlib import Path

import asyncio
import uuid
from datetime import datetime
from typing import Any

try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None

from engines.gemini_web_bot import CHROME_PROFILE_LOCK, launch_visible_chrome
from engines.learning_os.notebook_manager.cache_store import CHAT_MODE_PREFIXES, _summarize_2_3_sentences


class NotebookChatBridgeMixin:
    """Mostek czatu NotebookLM i zarządzanie źródłami na aktywnej stronie."""

    async def _open_add_source_modal(self, page: Any) -> None:
        add_btn = page.locator(
            'button:has-text("Add source"), button:has-text("Dodaj źródło"), '
            'button[aria-label*="Add source" i], button[aria-label*="Dodaj źródło" i]'
        ).first
        if await add_btn.count() > 0 and await add_btn.is_visible():
            await add_btn.click()
            await page.wait_for_timeout(1000)

    async def _add_url_on_page(self, page: Any, url: str) -> None:
        await self._open_add_source_modal(page)
        is_yt = "youtube.com" in url.lower() or "youtu.be" in url.lower()
        chip_sel = (
            'button:has-text("YouTube"), [role="button"]:has-text("YouTube")'
            if is_yt
            else 'button:has-text("Website"), button:has-text("Witryna"), [role="button"]:has-text("Website")'
        )
        chip = page.locator(chip_sel).first
        if await chip.count() > 0 and await chip.is_visible():
            await chip.click()
            await page.wait_for_timeout(600)
        inp = page.locator('mat-dialog-container input, mat-dialog-container textarea, [role="dialog"] input').first
        await inp.wait_for(state="visible", timeout=10000)
        await inp.fill(url)
        insert_btn = page.locator('mat-dialog-container button:has-text("Insert"), mat-dialog-container button:has-text("Wstaw")').last
        await insert_btn.click()
        await page.wait_for_timeout(2500)

    async def _add_file_on_page(self, page: Any, file_path: Path) -> None:
        await self._open_add_source_modal(page)
        file_input = page.locator('input[type="file"]').first
        await file_input.set_input_files(str(file_path))
        await page.wait_for_timeout(3500)

    async def add_source_to_notebook(
        self,
        notebook_url: str,
        source_type: str,
        value: str,
        title: str | None = None,
    ) -> dict[str, Any]:
        """Dodaje nowe źródło do aktywnego notatnika."""
        nb_url = self._normalize_notebook_url(notebook_url)
        engine = self._nlm_engine()
        profile_dir = engine._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    await page.goto(nb_url, wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(2500)
                    if source_type == "file":
                        await self._add_file_on_page(page, Path(value))
                    elif source_type == "url":
                        await self._add_url_on_page(page, value)
                    else:
                        await self._open_add_source_modal(page)
                        copied_chip = page.locator('button:has-text("Copied text"), button:has-text("Skopiowany tekst")').first
                        if await copied_chip.count() > 0:
                            await copied_chip.click()
                            await page.wait_for_timeout(600)
                        area = page.locator('mat-dialog-container textarea, [role="dialog"] textarea').last
                        await area.wait_for(state="visible", timeout=10000)
                        await area.fill(value)
                        ins = page.locator('mat-dialog-container button:has-text("Insert"), mat-dialog-container button:has-text("Wstaw")').last
                        await ins.click()
                        await page.wait_for_timeout(2500)

                    return await self._scrape_notebook_workspace(page, nb_url, fallback_title=title or "")
                finally:
                    await context.close()

    def toggle_source(self, notebook_url: str, source_id: str, selected: bool) -> dict[str, Any]:
        """Przełącza zaznaczenie źródła w cache notatnika."""
        state = self.load_cache(notebook_url)
        for src in state.get("sources", []):
            if src.get("id") == source_id or src.get("title") == source_id:
                src["selected"] = bool(selected)
        return self.save_cache(state)

    def pin_chat_reply_as_source(self, notebook_url: str, reply_text: str, title: str | None = None) -> dict[str, Any]:
        """Przypina odpowiedź asystenta z czatu jako nową notatkę/źródło w aktywnym notatniku."""
        clean_text = str(reply_text or "").strip()
        if not clean_text:
            raise ValueError("Treść odpowiedzi do przypięcia jest pusta.")
        state = self.load_cache(notebook_url)
        src_title = str(title or "").strip() or f"Notatka: {clean_text[:48].rstrip()}..."
        state.setdefault("sources", []).append(
            {
                "id": f"note_{uuid.uuid4().hex[:6]}",
                "title": src_title,
                "selected": True,
                "kind": "Przypięta notatka",
                "snippet": clean_text,
            }
        )
        return self.save_cache(state)

    def add_chat_reply_as_mindmap_node(
        self,
        notebook_url: str,
        reply_text: str,
        label: str | None = None,
        parent_id: str = "root",
    ) -> dict[str, Any]:
        """Tworzy nowy kafelek na mapie myśli TapNote na podstawie odpowiedzi z czatu."""
        clean_text = str(reply_text or "").strip()
        if not clean_text:
            raise ValueError("Brak treści odpowiedzi do dodania na mapę myśli.")
        summary = _summarize_2_3_sentences(clean_text)
        node_label = str(label or "").strip() or clean_text.split("\n")[0][:60].strip(" .:-") or "Nowa notatka"
        return self.add_mind_map_node(
            notebook_url=notebook_url,
            parent_id=parent_id,
            label=node_label,
            icon="📌",
            summary=summary,
            color="cyan",
        )

    async def send_chat_message(
        self,
        notebook_url: str,
        prompt: str,
        mode_chip: str | None = None,
    ) -> dict[str, Any]:
        """Wysyła prompt (z opcjonalną pigułką trybu) przez Playwright do NLM i zwraca odpowiedź z cytowaniami."""
        clean_prompt = str(prompt or "").strip()
        if not clean_prompt:
            raise ValueError("Wpisz pytanie do wysłania w czacie NotebookLM.")
        prefix = CHAT_MODE_PREFIXES.get(str(mode_chip or "").strip(), "")
        full_prompt = f"{prefix}{clean_prompt}" if prefix else clean_prompt
        nb_url = self._normalize_notebook_url(notebook_url)

        engine = self._nlm_engine()
        profile_dir = engine._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    await page.goto(nb_url, wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(2500)
                    reply_text = await engine._send_chat_and_read_clean_reply(page, full_prompt, wait_sec=75.0)
                    citations: list[dict[str, Any]] = await page.evaluate(
                        """() => {
                            const nodes = Array.from(document.querySelectorAll('.message-content, [data-testid*="response"], article'));
                            if (!nodes.length) return [];
                            const last = nodes[nodes.length - 1];
                            return Array.from(last.querySelectorAll('button.citation-marker, [class*="citation"]'))
                                .slice(0, 12)
                                .map((el, idx) => ({
                                    num: idx + 1,
                                    label: (el.getAttribute('aria-label') || el.textContent || `[${idx + 1}]`).trim(),
                                    snippet: (el.getAttribute('title') || el.getAttribute('aria-label') || '').trim(),
                                }));
                        }"""
                    )
                finally:
                    await context.close()

        state = self.load_cache(nb_url)
        sources = state.get("sources", [])
        for idx, cite in enumerate(citations):
            if isinstance(cite, dict) and sources:
                matched = sources[idx % len(sources)]
                cite["source_id"] = matched.get("id", "")
                cite["source_title"] = matched.get("title", "")

        now_ts = datetime.now().strftime("%H:%M")
        state.setdefault("chat_history", []).extend(
            [
                {"role": "user", "text": clean_prompt, "mode_chip": mode_chip or "", "citations": [], "timestamp": now_ts},
                {
                    "role": "assistant",
                    "text": reply_text or "NotebookLM nie zwrócił odpowiedzi tekstowej.",
                    "citations": citations,
                    "timestamp": now_ts,
                },
            ]
        )
        return self.save_cache(state)
