"""
Cel pliku:
    Główna klasa `GeminiWebBot` koordynująca tworzenie scenariuszy JSON i tworzenie notatników NotebookLM przez Edge/CDP.

Format danych wejściowych:
    Lista tematów (`topics`) lub pojedynczy temat (`topic`) oraz konfiguracja `config.json`.

Format danych wyjściowych:
    Lista scenariuszy `batch.json`, URL-e źródeł lub URL nowego notatnika NotebookLM.

Klucze używane z `config.json`:
    `gemini_web.app_url`, `gemini_web.profile_dir`, `gemini_web.chunk_size`, `gemini_web.response_timeout_ms`.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, Callable

from playwright.async_api import async_playwright

from engines.gemini_bot.browser_driver import (
    CHROME_PROFILE_LOCK,
    LIVE_BOT_SCREENSHOT,
    MIN_GOOGLE_COOKIES_BYTES,
    ROOT_DIR,
    launch_visible_chrome,
    live_preview_stream,
)
from engines.gemini_bot.chat_helpers import GeminiChatDomMixin
from engines.gemini_bot.response_reader import GeminiResponseReaderMixin
from engines.gemini_bot.json_parser import GeminiParserMixin
from engines.gemini_bot.prompts import GeminiPromptsMixin


class GeminiWebBot(GeminiPromptsMixin, GeminiParserMixin, GeminiChatDomMixin, GeminiResponseReaderMixin):
    """Automatyzuje `gemini.google.com` do generowania scenariuszy JSON oraz notatników NotebookLM."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    def _cfg(self) -> dict[str, Any]:
        return self.config.get("gemini_web", {})

    def _profile_dir(self) -> Path:
        raw = self._cfg().get("profile_dir") or self.config.get("visual", {}).get("notebooklm", {}).get(
            "profile_dir", "./chrome_nlm_profile"
        )
        path = Path(raw)
        if not path.is_absolute():
            path = ROOT_DIR / path
        return path

    def check_session_status(self) -> dict[str, Any]:
        """Sprawdza, czy w trwałym profilu `./chrome_nlm_profile` jest zapisana sesja Google."""
        profile_dir = self._profile_dir()
        cookie_candidates = (
            profile_dir / "Default" / "Network" / "Cookies",
            profile_dir / "Default" / "Cookies",
        )
        for cookie_path in cookie_candidates:
            if cookie_path.is_file() and cookie_path.stat().st_size > MIN_GOOGLE_COOKIES_BYTES:
                return {
                    "online": True,
                    "state": "ready",
                    "label": "Zalogowany",
                    "details": {
                        "profile_dir": str(profile_dir),
                        "cookie_size_kb": round(cookie_path.stat().st_size / 1024, 1),
                    },
                }
        return {
            "online": False,
            "state": "needs_login",
            "label": "Wymaga logowania",
            "details": {"profile_dir": str(profile_dir)},
        }

    async def generate_batch_json(
        self,
        topics: list[str],
        log_cb: Callable[[str], None] | None = None,
        preview_cb: Callable[[str], None] | None = None,
        gemini_model: str = "Domyślny",
        local_context: str = "",
        style_instruction: str = "",
    ) -> list[dict[str, Any]]:
        """Otwiera Gemini Web w Microsoft Edge, przełącza model, wpisuje prompt i zwraca scenariusze JSON."""
        global _ACTIVE_CONTEXT
        clean_topics = [t.strip() for t in topics if t and t.strip()]
        if not clean_topics:
            raise ValueError("Lista tematów jest pusta.")

        cfg = self._cfg()
        app_url = str(cfg.get("app_url", "https://gemini.google.com/app"))
        chunk_size = max(1, min(20, int(cfg.get("chunk_size", 15))))
        timeout_ms = int(cfg.get("response_timeout_ms", 180000))
        profile_dir = self._profile_dir()

        chunks = [clean_topics[i : i + chunk_size] for i in range(0, len(clean_topics), chunk_size)]
        all_scenarios: list[dict[str, Any]] = []

        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir, log_cb=log_cb)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    async with live_preview_stream(page, preview_cb):
                        for chunk_idx, chunk in enumerate(chunks, start=1):
                            temp_url = self._temporary_chat_url(app_url)
                            self._log(log_cb, f"[GeminiWeb] Ładowanie strony {temp_url}...")
                            await page.goto(temp_url, wait_until="domcontentloaded", timeout=60000)
                            await page.bring_to_front()
                            await self._wait_until_chat_ready(page, log_cb)
                            await self._enable_temporary_chat(page, log_cb)
                            await self._select_gemini_model(page, gemini_model, log_cb)

                            numbered_topics = "\n".join(f"{i}. {t}" for i, t in enumerate(chunk, start=1))
                            prompt_parts = [f"{self.MASTER_PROMPT_TEMPLATE}{numbered_topics}"]
                            if (style_instruction or "").strip():
                                prompt_parts.append(
                                    f"WYTYCZNE STYLU WIZUALNEGO (odzwierciedl to w każdym `flux_prompt` i klimacie scen):\n{style_instruction.strip()}"
                                )
                            if (local_context or "").strip():
                                prompt_parts.append(
                                    "TRYB MOJE ŹRÓDŁA (ZAKAZ SZUKANIA W SIECI): "
                                    "Zbuduj scenariusz, fakty, liczby, cytaty i punkty WYŁĄCZNIE na podstawie poniższych materiałów "
                                    "użytkownika (`=== ŹRÓDŁO: ... ===`). NIE wymyślaj informacji ani danych spoza tych źródeł.\n\n"
                                    + local_context.strip()[:45000]
                                )
                            prompt = "\n\n".join(prompt_parts)

                            self._log(
                                log_cb,
                                f"[GeminiWeb] Wpisywanie promptu dla paczki {chunk_idx}/{len(chunks)} ({len(chunk)} tematów)...",
                            )
                            before_count = await self._count_responses(page)
                            await self._send_chat_prompt(page, prompt, log_cb)

                            self._log(log_cb, "[GeminiWeb] Oczekiwanie na zakończenie odpowiedzi modelu...")
                            await self._wait_for_generation_done(page, before_count, timeout_ms)

                            self._log(log_cb, "[GeminiWeb] Odczytywanie bloku JSON z odpowiedzi...")
                            raw_text = await self._read_latest_response_text(page)
                            scenarios = self.parse_batch_json_response(raw_text)
                            if not scenarios:
                                raise RuntimeError(
                                    f"Nie udało się odczytać poprawnego JSON z odpowiedzi Gemini Web (paczka {chunk_idx})."
                                )
                            all_scenarios.extend(scenarios)
                            self._log(
                                log_cb,
                                f"[GeminiWeb] Odebrano {len(scenarios)} scenariuszy (łącznie: {len(all_scenarios)}).",
                            )
                finally:
                    try:
                        await page.close()
                    except Exception:
                        pass
                    try:
                        await context.close()
                    except Exception:
                        pass
                    _ACTIVE_CONTEXT = None

        return all_scenarios

    async def get_source_urls(
        self,
        topic: str,
        log_cb: Callable[[str], None] | None = None,
        preview_cb: Callable[[str], None] | None = None,
        gemini_model: str = "Domyślny",
    ) -> dict[str, Any]:
        """Etap 1: Aktywuje Temporary Chat, pobiera karty wideo YouTube z DOM oraz JSON (search_queries, summary_text)."""
        global _ACTIVE_CONTEXT
        clean_topic = topic.strip()
        if not clean_topic:
            raise ValueError("Temat nie może być pusty.")

        cfg = self._cfg()
        app_url = str(cfg.get("app_url", "https://gemini.google.com/app"))
        timeout_ms = int(cfg.get("response_timeout_ms", 180000))
        profile_dir = self._profile_dir()

        prompt = (
            f'Wyszukaj materiały YouTube na temat: "{clean_topic}" '
            "oraz napisz wyczerpujące opracowanie merytoryczne (minimum 300 słów). "
            "Zwróć odpowiedź WYŁĄCZNIE jako czysty blok JSON: "
            '{"queries": ["zapytanie 1", "zapytanie 2"], "article_text": "pełna treść opracowania"}'
        )

        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir, log_cb=log_cb)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    async with live_preview_stream(page, preview_cb):
                        temp_url = self._temporary_chat_url(app_url)
                        self._log(log_cb, f"[GeminiWeb] Ładowanie {temp_url} (Temporary Chat + YouTube/JSON)...")
                        await page.goto(temp_url, wait_until="domcontentloaded", timeout=60000)
                        await page.bring_to_front()
                        await self._wait_until_chat_ready(page, log_cb)
                        await self._enable_temporary_chat(page, log_cb)
                        await self._select_gemini_model(page, gemini_model, log_cb)

                        before_count = await self._count_responses(page)
                        self._log(log_cb, f"[GeminiWeb] Wysyłam prompt YouTube + JSON dla: {clean_topic}...")
                        await self._send_chat_prompt(page, prompt, log_cb)

                        self._log(log_cb, "[GeminiWeb] Oczekiwanie na zakończenie odpowiedzi Gemini...")
                        await self._wait_for_generation_done(page, before_count, max(timeout_ms, 90000))

                        responses = page.locator("model-response")
                        if await responses.count() == 0:
                            responses = page.locator(".model-response-text, message-content")
                        resp_count = await responses.count()
                        if resp_count == 0:
                            raise RuntimeError("Gemini Web nie zwróciło odpowiedzi.")

                        latest = responses.nth(resp_count - 1)

                        # a) Wyciągnij atrybuty href z osadzonych kart wideo YouTube w DOM model-response
                        found_youtube_urls: list[str] = []
                        seen_yt: set[str] = set()
                        yt_loc = latest.locator('a[href*="youtube.com/watch"], a[href*="youtu.be/"]')
                        yt_count = await yt_loc.count()
                        for i in range(yt_count):
                            try:
                                href = (await yt_loc.nth(i).get_attribute("href") or "").strip()
                                if href.startswith("https://") and href not in seen_yt:
                                    seen_yt.add(href)
                                    found_youtube_urls.append(href)
                                    if len(found_youtube_urls) >= 5:
                                        break
                            except Exception:
                                pass

                        raw_text = await self._read_latest_response_text(page)
                        full_visible_text = await latest.inner_text()

                        # b) Równolegle sparsuj blok JSON (queries + article_text) z odpowiedzi
                        parsed_research = self.parse_research_json(raw_text)
                        if not parsed_research.get("article_text"):
                            parsed_research = self.parse_research_json(full_visible_text)

                        article_text = (parsed_research.get("article_text") or "").strip()
                        if not article_text and full_visible_text.strip():
                            article_text = full_visible_text.strip()

                        queries = parsed_research.get("queries") or []
                        if not found_youtube_urls and not article_text:
                            raise RuntimeError("Gemini Web nie zwróciło ani linków YouTube, ani opracowania article_text.")

                        self._log(
                            log_cb,
                            f"[GeminiWeb] Zebrano {len(found_youtube_urls)} linków z kart YouTube oraz opracowanie article_text ({len(article_text)} znaków).",
                        )
                        for idx, url in enumerate(found_youtube_urls, start=1):
                            self._log(log_cb, f"  [YT {idx}] {url}")

                        return {
                            "topic": clean_topic,
                            "urls": found_youtube_urls,
                            "queries": queries,
                            "search_queries": queries,
                            "article_text": article_text,
                            "summary_text": article_text,
                        }
                finally:
                    try:
                        await page.close()
                    except Exception:
                        pass
                    try:
                        await context.close()
                    except Exception:
                        pass
                    _ACTIVE_CONTEXT = None

    async def create_notebook_with_sources(
        self,
        topic: str,
        log_cb: Callable[[str], None] | None = None,
        preview_cb: Callable[[str], None] | None = None,
        gemini_model: str = "Domyślny",
    ) -> str:
        """Aktywuje `@Gemini Notebook` w Microsoft Edge i zwraca URL notatnika NLM."""
        global _ACTIVE_CONTEXT
        clean_topic = topic.strip()
        if not clean_topic:
            raise ValueError("Temat do utworzenia notatnika nie może być pusty.")

        cfg = self._cfg()
        app_url = str(cfg.get("app_url", "https://gemini.google.com/app"))
        timeout_ms = int(cfg.get("response_timeout_ms", 180000))
        profile_dir = self._profile_dir()

        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir, log_cb=log_cb)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    async with live_preview_stream(page, preview_cb):
                        max_attempts = 3
                        for attempt in range(1, max_attempts + 1):
                            temp_url = self._temporary_chat_url(app_url)
                            self._log(log_cb, f"[GeminiWeb] Ładowanie czystego czatu {temp_url} (próba {attempt}/{max_attempts})...")
                            await page.goto(temp_url, wait_until="domcontentloaded", timeout=60000)
                            await page.bring_to_front()
                            await self._wait_until_chat_ready(page, log_cb)
                            await self._enable_temporary_chat(page, log_cb)
                            await self._select_gemini_model(page, gemini_model, log_cb)

                            self._log(
                                log_cb,
                                f"[GeminiWeb] Aktywowanie wtyczki @Gemini Notebook dla tematu: {clean_topic}...",
                            )
                            before_count = await self._count_responses(page)
                            await self._send_gemini_notebook_prompt(page, clean_topic, log_cb)

                            self._log(
                                log_cb,
                                "[GeminiWeb] Monitorowanie odpowiedzi co 2s (szukam linku / wykrywam odmowę)...",
                            )
                            extracted = await self._poll_notebook_link_or_refusal(
                                page,
                                before_count=before_count,
                                timeout_ms=max(timeout_ms, 90000),
                                log_cb=log_cb,
                            )

                            if extracted:
                                self._log(log_cb, f"[GeminiWeb] Pobrano link notatnika: {extracted}")
                                return extracted

                            # Etap 2: w tej samej rozmowie wymuś użycie podpiętej wtyczki (45s)
                            self._log(
                                log_cb,
                                "[GeminiWeb] Pierwsza odpowiedź bez linku/odmowa — wymuszam użycie wtyczki w tej samej rozmowie (45s)...",
                            )
                            before_followup = await self._count_responses(page)
                            await self._send_gemini_notebook_prompt(
                                page,
                                clean_topic,
                                log_cb,
                                force_followup=True,
                            )
                            extracted = await self._poll_notebook_link_or_refusal(
                                page,
                                before_count=before_followup,
                                timeout_ms=45000,
                                log_cb=log_cb,
                            )

                            if extracted:
                                self._log(log_cb, f"[GeminiWeb] Pobrano link notatnika (etap 2): {extracted}")
                                return extracted

                            if attempt < max_attempts:
                                self._log(
                                    log_cb,
                                    f"[GeminiWeb] Gemini odmówił użycia wtyczki — ponawiam próbę ({attempt}/{max_attempts}) w nowym czacie...",
                                )
                            else:
                                raise RuntimeError(
                                    "Gemini odmówił użycia wtyczki @Gemini Notebook lub nie zwrócił linku po 3 próbach."
                                )
                finally:
                    try:
                        await page.close()
                    except Exception:
                        pass
                    try:
                        await context.close()
                    except Exception:
                        pass
                    _ACTIVE_CONTEXT = None

    @staticmethod
    def _log(log_cb: Callable[[str], None] | None, message: str) -> None:
        if log_cb:
            log_cb(message)
