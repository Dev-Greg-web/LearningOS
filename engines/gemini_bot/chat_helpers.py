"""
Cel pliku:
    Operacje wysyłania promptów i konfiguracji czatu tymczasowego w Gemini Web.

Format danych wejściowych:
    Strona Playwright `page`, nazwa modelu i prompt.

Format danych wyjściowych:
    Gotowe pole wejściowe i wysłana wiadomość.

Klucze używane z `config.json`:
    `gemini_web.response_timeout_ms`.
"""

from __future__ import annotations

import re

import asyncio
from typing import Any, Callable

class GeminiChatDomMixin:
    """Helpery interakcji DOM z oknem czatu Gemini Web."""

    async def _wait_until_chat_ready(
        self,
        page: Any,
        log_cb: Callable[[str], None] | None = None,
        login_wait_sec: int = 180,
    ) -> None:
        """Czeka na pole czatu Gemini; przy braku sesji Google czeka aż użytkownik się zaloguje."""
        await page.wait_for_timeout(1500)
        try:
            title = await page.title()
        except Exception:
            title = ""
        self._log(log_cb, f"[GeminiWeb] Widzę stronę: URL={page.url} | Tytuł='{title}'")

        input_selector = "div[contenteditable='true'], rich-textarea"
        login_notified = False
        deadline = asyncio.get_running_loop().time() + login_wait_sec

        while asyncio.get_running_loop().time() < deadline:
            cur_url = page.url.lower()
            editor = page.locator(input_selector).first
            is_editor_visible = False
            try:
                is_editor_visible = await editor.count() > 0 and await editor.is_visible()
            except Exception:
                is_editor_visible = False

            if is_editor_visible and "accounts.google.com" not in cur_url:
                return

            if not login_notified:
                self._log(
                    log_cb,
                    "[GeminiWeb] Wymagane logowanie Google w oknie Edge (sprawdź podgląd po prawej). "
                    "Zaloguj się w oknie bota, a potok ruszy automatycznie...",
                )
                login_notified = True

            await page.wait_for_timeout(2000)

        raise TimeoutError("Upłynął czas oczekiwania na zalogowanie do Gemini Web.")

    def _temporary_chat_url(self, app_url: str) -> str:
        """Zwraca adres URL Gemini Web z wymuszonym trybem Temporary Chat."""
        base_url = (app_url or "https://gemini.google.com/app").strip()
        if base_url == "https://gemini.google.com/app":
            return "https://gemini.google.com/app?temporary-chat=true"
        if "temporary-chat=true" in base_url:
            return base_url
        sep = "&" if "?" in base_url else "?"
        return f"{base_url}{sep}temporary-chat=true"

    async def _is_temporary_chat_active(self, page: Any) -> bool:
        """Sprawdza, czy aktywny jest tryb Temporary Chat (komunikat lub stan przycisku w prawym górnym rogu)."""
        notice = page.locator(':text-matches("Temporary chat|Czat tymczasowy", "i")').first
        try:
            if await notice.is_visible():
                return True
        except Exception:
            pass
        active_btn = page.locator(
            'button[aria-label*="Temporary" i][aria-pressed="true"], '
            'button[aria-label*="tymczasow" i][aria-pressed="true"]'
        ).first
        try:
            return await active_btn.is_visible()
        except Exception:
            return False

    async def _enable_temporary_chat(
        self,
        page: Any,
        log_cb: Callable[[str], None] | None = None,
    ) -> None:
        """Aktywuje tryb Temporary Chat: bezpośredni URL, przycisk w prawym górnym rogu lub Control+Shift+O."""
        if await self._is_temporary_chat_active(page):
            self._log(log_cb, "[GeminiWeb] Otwarto tryb Temporary Chat")
            return

        temp_btn = page.locator(
            'button[aria-label*="Temporary" i], '
            'button[aria-label*="tymczasow" i], '
            'button[mattooltip*="Temporary" i], '
            'button[mattooltip*="tymczasow" i]'
        ).first
        try:
            await temp_btn.wait_for(state="visible", timeout=3000)
            await temp_btn.click()
            await page.wait_for_timeout(600)
            self._log(log_cb, "[GeminiWeb] Otwarto tryb Temporary Chat")
            return
        except Exception:
            pass

        try:
            await page.keyboard.press("Control+Shift+O")
            await page.wait_for_timeout(800)
            if await self._is_temporary_chat_active(page):
                self._log(log_cb, "[GeminiWeb] Otwarto tryb Temporary Chat")
                return
        except Exception:
            pass

        fallback_btn = page.locator("header button:last-of-type").first
        try:
            await fallback_btn.wait_for(state="visible", timeout=2000)
            await fallback_btn.click()
            await page.wait_for_timeout(600)
            self._log(log_cb, "[GeminiWeb] Otwarto tryb Temporary Chat")
        except Exception:
            self._log(log_cb, "[GeminiWeb] Przycisk Temporary Chat niedostępny — kontynuuję w bieżącym czacie.")

    async def _select_gemini_model(
        self,
        page: Any,
        gemini_model: str,
        log_cb: Callable[[str], None] | None = None,
    ) -> None:
        """Przełącza model w selektorze Gemini Web, jeśli wybrano model inny niż Domyślny."""
        target_model = (gemini_model or "").strip()
        if not target_model or target_model == "Domyślny":
            return

        picker = page.locator(
            'button[data-test-id*="model" i], '
            '[data-test-id*="model-picker" i] button, '
            'bard-mode-switcher button, '
            'button[aria-label*="model" i], '
            'button[aria-label*="tryb" i], '
            'button:has-text("Hydrogen"), '
            'button:has-text("Neon"), '
            'button:has-text("Carbon"), '
            'button:has-text("Flash"), '
            'button:has-text("Pro")'
        ).first

        try:
            await picker.wait_for(state="visible", timeout=5000)
            await picker.click()
            await page.wait_for_timeout(800)

            base_name = target_model.split("(")[0].strip()
            search_terms = [target_model]
            if base_name and base_name != target_model:
                search_terms.append(base_name)

            clicked = False
            for term in search_terms:
                for locator in (
                    page.get_by_role("menuitem", name=re.compile(re.escape(term), re.I)).first,
                    page.get_by_role("option", name=re.compile(re.escape(term), re.I)).first,
                    page.get_by_text(term, exact=False).last,
                ):
                    try:
                        if await locator.count() > 0 and await locator.is_visible():
                            await locator.click()
                            clicked = True
                            break
                    except Exception:
                        continue
                if clicked:
                    break

            if clicked:
                self._log(log_cb, f"[GeminiWeb] Przełączono model na: {target_model}")
            else:
                await page.keyboard.press("Escape")
                self._log(log_cb, f"[GeminiWeb] Nie znaleziono opcji modelu '{target_model}' w menu — używam bieżącego.")
        except Exception as exc:
            self._log(log_cb, f"[GeminiWeb] Pominięto przełączanie modelu ({exc}).")

    async def _get_chat_input(self, page: Any) -> Any:
        await page.bring_to_front()
        editor = page.locator('rich-textarea, div[contenteditable="true"]').first
        await editor.wait_for(state="visible", timeout=25000)
        await editor.click()
        editable = page.locator('div[contenteditable="true"]').first
        if await editable.count() > 0:
            await editable.click()
            return editable
        return editor

    async def _click_send_or_enter(self, page: Any, log_cb: Callable[[str], None] | None = None) -> None:
        await page.wait_for_timeout(400)
        # Nigdy nie klikaj przycisku Stop / Zatrzymaj (w Gemini przycisk .send-button zmienia się w Stop po wysłaniu)
        stop_btn = page.locator("button[aria-label*='Stop' i], button[aria-label*='Zatrzymaj' i]").first
        try:
            if await stop_btn.count() > 0 and await stop_btn.is_visible():
                return
        except Exception:
            pass

        send_btn = page.locator(
            'button[aria-label*="Send" i], '
            'button[aria-label*="Wyślij" i], '
            'button.send-button:not([aria-label*="Stop" i]):not([aria-label*="Zatrzymaj" i])'
        ).first
        if await send_btn.count() > 0 and await send_btn.is_visible():
            aria = (await send_btn.get_attribute("aria-label") or "").lower()
            if "stop" in aria or "zatrzymaj" in aria:
                return
            self._log(log_cb, "[GeminiWeb] Klikam przycisk wysyłania wiadomości...")
            await send_btn.click()
        else:
            self._log(log_cb, "[GeminiWeb] Wysyłam klawiszem Enter...")
            await page.keyboard.press("Enter")

    async def _send_chat_prompt(
        self,
        page: Any,
        prompt: str,
        log_cb: Callable[[str], None] | None = None,
    ) -> None:
        target = await self._get_chat_input(page)
        try:
            await target.fill(prompt)
        except Exception:
            await target.press_sequentially(prompt, delay=8)
        await self._click_send_or_enter(page, log_cb)

    async def _send_gemini_notebook_prompt(
        self,
        page: Any,
        topic: str,
        log_cb: Callable[[str], None] | None = None,
        force_followup: bool = False,
    ) -> None:
        """Wpisuje `@Gemini Notebook`, klika element z menu podpowiedzi rozszerzeń i wysyła prompt."""
        target = await self._get_chat_input(page)
        self._log(log_cb, "[GeminiWeb] Wpisuję '@Gemini Notebook' i wybieram rozszerzenie z menu podpowiedzi...")
        await target.press_sequentially("@Gemini Notebook", delay=50)

        # Wybieramy wyłącznie z nakładki menu rozszerzeń (nigdy z historii czatów po lewej stronie)
        suggestion = page.locator(
            '.cdk-overlay-container mat-option:has-text("Gemini Notebook"), '
            '.cdk-overlay-container [role="option"]:has-text("Gemini Notebook"), '
            '.cdk-overlay-container [role="menuitem"]:has-text("Gemini Notebook"), '
            'mat-option:has-text("Gemini Notebook"), '
            '[role="listbox"] [role="option"]:has-text("Gemini Notebook")'
        ).first
        try:
            await suggestion.wait_for(state="visible", timeout=2500)
            await suggestion.click()
            self._log(log_cb, "[GeminiWeb] Kliknięto podpowiedź wtyczki 'Gemini Notebook'.")
        except Exception:
            await page.wait_for_timeout(1200)
            await page.keyboard.press("Enter")
            self._log(log_cb, "[GeminiWeb] Zatwierdzono rozszerzenie klawiszem Enter.")

        await page.wait_for_timeout(400)
        if force_followup:
            rest_of_prompt = (
                f' Masz aktywną wtyczkę @Gemini Notebook w tym oknie — wywołaj teraz narzędzie tworzenia notatnika dla tematu „{topic}” z 5 źródłami i zwróć link.'
            )
        else:
            rest_of_prompt = (
                f' Użyj tej wtyczki, żeby stworzyć notatnik o tytule „{topic}”, '
                "i dodaj tam pięć jakościowych źródeł, dzięki czemu będę mógł się go nauczyć."
            )
        await target.press_sequentially(rest_of_prompt, delay=15)
        await self._click_send_or_enter(page, log_cb)
