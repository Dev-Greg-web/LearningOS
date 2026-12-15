"""
Cel pliku:
    Odczyt i oczekiwanie na zakończenie generowania odpowiedzi tekstowych oraz linków NotebookLM w Gemini Web.

Format danych wejściowych:
    Strona Playwright `page`, limit timeoutu i callback logów.

Format danych wyjściowych:
    Wygenerowana odpowiedź tekstowa lub znaleziony link do notatnika.

Klucze używane z `config.json`:
    `gemini_web.response_timeout_ms`.
"""

from __future__ import annotations

import asyncio
from typing import Any, Callable

class GeminiResponseReaderMixin:
    """Helpery odczytu odpowiedzi i linków notatnika w Gemini Web."""

    async def _poll_notebook_link_or_refusal(
        self,
        page: Any,
        before_count: int,
        timeout_ms: int = 90000,
        log_cb: Callable[[str], None] | None = None,
    ) -> str | None:
        """Czeka do pełnego zakończenia odpowiedzi (zniknięcia Stop), a dopiero potem szuka linku."""
        dual_link_selector = (
            'a[href*="notebook.google.com/notebook/"], '
            'a[href*="notebooklm.google.com/notebook/"]'
        )
        stop_selector = "button[aria-label*='Stop' i], button[aria-label*='Zatrzymaj' i]"
        done_icon_selector = (
            'button[aria-label*="Copy" i], '
            'button[aria-label*="Kopiuj" i], '
            'message-actions button'
        )

        try:
            await page.wait_for_function(
                f"() => document.querySelectorAll('model-response, .model-response-text, message-content').length > {before_count}",
                timeout=min(30000, timeout_ms),
            )
        except Exception:
            pass

        loop = asyncio.get_running_loop()
        deadline = loop.time() + (timeout_ms / 1000.0)
        last_len = -1
        stable_ticks = 0

        # Etap oczekiwania: nigdy nie przerywamy myślenia ani działania wtyczki przyciskiem Stop
        while loop.time() < deadline:
            responses = page.locator("model-response")
            if await responses.count() == 0:
                responses = page.locator(".model-response-text, message-content")
            resp_count = await responses.count()
            latest = responses.nth(resp_count - 1) if resp_count > 0 else None

            is_generating = False
            try:
                stop_btn = page.locator(stop_selector).first
                is_generating = await stop_btn.count() > 0 and await stop_btn.is_visible()
            except Exception:
                is_generating = False

            latest_text = ""
            has_done_icon = False
            if latest is not None:
                try:
                    latest_text = await latest.inner_text()
                except Exception:
                    latest_text = ""
                try:
                    done_icon = latest.locator(done_icon_selector).first
                    has_done_icon = await done_icon.count() > 0 and await done_icon.is_visible()
                except Exception:
                    has_done_icon = False

            cur_len = len(latest_text)
            if not is_generating and cur_len > 0:
                if has_done_icon:
                    break
                if cur_len == last_len:
                    stable_ticks += 1
                    if stable_ticks >= 2:
                        break
                else:
                    stable_ticks = 0
            else:
                stable_ticks = 0
            last_len = cur_len

            await page.wait_for_timeout(2000)

        # Dopiero po 100% zakończeniu odpowiedzi sprawdzamy wyłącznie ostatni kontener model-response
        responses = page.locator("model-response")
        if await responses.count() == 0:
            responses = page.locator(".model-response-text, message-content")
        resp_count = await responses.count()
        if resp_count == 0:
            return None

        latest = responses.nth(resp_count - 1)
        try:
            link_in_latest = latest.locator(dual_link_selector).last
            if await link_in_latest.count() > 0:
                href = await link_in_latest.get_attribute("href")
                url = self.extract_notebook_url(href or "")
                if url:
                    return str(url)
        except Exception:
            pass

        try:
            final_text = await latest.inner_text()
        except Exception:
            final_text = ""

        url_in_text = self.extract_notebook_url(final_text)
        if url_in_text:
            return str(url_in_text)

        return None

    async def _count_responses(self, page: Any) -> int:
        return await page.locator("model-response, .model-response-text, message-content").count()

    async def _wait_for_generation_done(self, page: Any, before_count: int, timeout_ms: int) -> None:
        try:
            await page.wait_for_function(
                f"() => document.querySelectorAll('model-response, .model-response-text, message-content').length > {before_count}",
                timeout=min(45000, timeout_ms),
            )
        except Exception:
            pass

        stop_selector = "button[aria-label*='Stop' i], button[aria-label*='Zatrzymaj' i]"
        deadline = asyncio.get_running_loop().time() + (timeout_ms / 1000.0)
        last_len = -1
        stable_ticks = 0

        while asyncio.get_running_loop().time() < deadline:
            stop_btn = page.locator(stop_selector).first
            is_generating = False
            try:
                is_generating = await stop_btn.count() > 0 and await stop_btn.is_visible()
            except Exception:
                is_generating = False

            cur_text = await self._read_latest_response_text(page)
            cur_len = len(cur_text)

            if not is_generating and cur_len > 0 and cur_len == last_len:
                stable_ticks += 1
                if stable_ticks >= 2:
                    return
            else:
                stable_ticks = 0

            last_len = cur_len
            await page.wait_for_timeout(1200)

        raise TimeoutError("Przekroczono limit czasu oczekiwania na odpowiedź z Gemini Web.")

    async def _read_latest_response_text(self, page: Any) -> str:
        responses = page.locator("model-response, .model-response-text, message-content")
        count = await responses.count()
        if count == 0:
            return ""
        latest = responses.nth(count - 1)
        code_blocks = latest.locator("pre code, code-block pre, code")
        if await code_blocks.count() > 0:
            code_text = await code_blocks.last.inner_text()
            if "{" in code_text or "[" in code_text:
                return code_text
        return await latest.inner_text()
