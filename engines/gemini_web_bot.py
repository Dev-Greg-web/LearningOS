"""
Cel pliku:
    Moduł automatyzacji `gemini.google.com/app` oparty o Microsoft Edge
    (`channel="msedge"`, `headless=False`, trwały profil `./chrome_nlm_profile`),
    dzięki czemu proces bota nigdy nie koliduje z otwartym Google Chrome użytkownika.
    Zawiera uruchamianie okna logowania przez `subprocess.Popen`, twardy limit 20s
    uruchomienia kontekstu, 3-sekundowy podgląd na żywo (`temp_assets/live_bot.png`)
    oraz funkcję awaryjnego resetu `reset_bot_state()`.

Format danych wejściowych:
    - `topics` (`list[str]`) lub `topic` (`str`): lista tematów filmów od użytkownika.
    - Słownik konfiguracyjny `config.json`.

Format danych wyjściowych:
    - `list[dict[str, Any]]`: lista gotowych scenariuszy zgodnych ze schematem `batch.json`.
    - `str`: adres URL nowo utworzonego notatnika `https://notebooklm.google.com/notebook/...`.
    - Zrzuty ekranu `temp_assets/live_bot.png` przekazywane co 3s przez `preview_cb`.

Klucze używane z `config.json`:
    - `gemini_web.app_url`
    - `gemini_web.profile_dir`
    - `gemini_web.chunk_size`
    - `gemini_web.response_timeout_ms`
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Callable

from playwright.async_api import async_playwright

from engines.base import TTS_POLONIZATION_RULES

CHROME_PROFILE_LOCK = asyncio.Lock()
MIN_GOOGLE_COOKIES_BYTES = 20 * 1024
ROOT_DIR = Path(__file__).resolve().parents[1]
LIVE_BOT_SCREENSHOT = ROOT_DIR / "temp_assets" / "live_bot.png"

_LOGIN_PROC: subprocess.Popen[Any] | None = None
_ACTIVE_CONTEXT: Any = None


def find_browser_exe() -> str:
    """Znajduje plik wykonywalny Microsoft Edge (`msedge.exe`) lub zapasowo `chrome.exe`."""
    candidates = [
        shutil.which("msedge"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%LocalAppData%\Microsoft\Edge\Application\msedge.exe"),
        shutil.which("chrome"),
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
    ]
    for path in candidates:
        if path and Path(path).is_file():
            return str(path)
    raise FileNotFoundError("Nie znaleziono msedge.exe ani chrome.exe w systemie Windows.")


def open_login_browser_process(profile_dir: Path, app_url: str = "https://gemini.google.com/app") -> dict[str, Any]:
    """Otwiera widoczne okno Edge/Chrome przez `subprocess.Popen` śledząc stan procesu."""
    global _LOGIN_PROC
    profile_dir = profile_dir.resolve()
    profile_dir.mkdir(parents=True, exist_ok=True)

    if _LOGIN_PROC is not None and _LOGIN_PROC.poll() is None:
        return {
            "status": "already_open",
            "pid": _LOGIN_PROC.pid,
            "message": f"Okno logowania już działa (PID {_LOGIN_PROC.pid}). Zaloguj się i zamknij je.",
        }

    # Jeśli okno zostało zamknięte, wyzeruj referencję procesu
    _LOGIN_PROC = None
    exe_path = find_browser_exe()
    cmd = [
        exe_path,
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--start-maximized",
        app_url,
    ]
    _LOGIN_PROC = subprocess.Popen(cmd)
    return {
        "status": "opened",
        "pid": _LOGIN_PROC.pid,
        "browser": Path(exe_path).name,
        "message": f"Otwarto {Path(exe_path).name} (PID {_LOGIN_PROC.pid}). Zaloguj się raz do Google i zamknij okno.",
    }


async def reset_bot_state() -> dict[str, Any]:
    """Awaryjnie zamyka wiszące procesy bota i zwalnia blokadę kolejki."""
    global _LOGIN_PROC, _ACTIVE_CONTEXT, CHROME_PROFILE_LOCK
    closed_login = False
    closed_ctx = False

    if _LOGIN_PROC is not None:
        if _LOGIN_PROC.poll() is None:
            try:
                _LOGIN_PROC.terminate()
                closed_login = True
            except Exception:
                pass
        _LOGIN_PROC = None

    if _ACTIVE_CONTEXT is not None:
        try:
            await _ACTIVE_CONTEXT.close()
            closed_ctx = True
        except Exception:
            pass
        _ACTIVE_CONTEXT = None

    if CHROME_PROFILE_LOCK.locked():
        CHROME_PROFILE_LOCK = asyncio.Lock()

    return {
        "reset": True,
        "closed_login_proc": closed_login,
        "closed_playwright_context": closed_ctx,
        "message": "Zresetowano stan bota i zwolniono blokadę kolejki.",
    }


async def launch_visible_chrome(
    playwright: Any,
    profile_dir: Path,
    accept_downloads: bool = False,
    log_cb: Callable[[str], None] | None = None,
) -> Any:
    """Uruchamia Microsoft Edge (`channel='msedge'`) z twardym limitem 20s."""
    global _ACTIVE_CONTEXT
    profile_dir.mkdir(parents=True, exist_ok=True)
    if log_cb:
        log_cb("[Edge] Uruchamianie Microsoft Edge (profil ./chrome_nlm_profile)...")

    try:
        ctx = await asyncio.wait_for(
            playwright.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir.resolve()),
                channel="msedge",
                headless=False,
                no_viewport=True,
                accept_downloads=accept_downloads,
                timeout=20000,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--start-maximized",
                    "--disable-background-timer-throttling",
                    "--disable-backgrounding-occluded-windows",
                    "--disable-renderer-backgrounding",
                ],
                ignore_default_args=["--enable-automation"],
            ),
            timeout=20.0,
        )
    except asyncio.TimeoutError as exc:
        msg = "Przekroczono limit 20s uruchamiania Microsoft Edge. Zamknij stare okna Edge profilu bota lub kliknij 'Resetuj bota'."
        if log_cb:
            log_cb(f"[Edge] BŁĄD: {msg}")
        raise TimeoutError(msg) from exc

    _ACTIVE_CONTEXT = ctx
    if log_cb:
        log_cb("[Edge] Przeglądarka uruchomiona pomyślnie.")
    return ctx


@asynccontextmanager
async def live_preview_stream(
    page: Any,
    preview_cb: Callable[[str], None] | None,
    interval_sec: float = 3.0,
) -> AsyncIterator[None]:
    """Co 3 sekundy zapisuje zrzut okna bota do `temp_assets/live_bot.png` i wysyła go przez SSE."""
    if preview_cb is None:
        yield
        return

    LIVE_BOT_SCREENSHOT.parent.mkdir(parents=True, exist_ok=True)
    stop_event = asyncio.Event()

    async def _loop() -> None:
        while not stop_event.is_set():
            try:
                if not page.is_closed():
                    await page.screenshot(path=str(LIVE_BOT_SCREENSHOT))
                    preview_cb("/temp_assets/live_bot.png")
            except Exception:
                pass
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval_sec)
            except asyncio.TimeoutError:
                continue

    task = asyncio.create_task(_loop())
    try:
        yield
    finally:
        stop_event.set()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


class GeminiWebBot:
    """Automatyzuje stronę gemini.google.com/app w Microsoft Edge jak prawdziwy użytkownik."""

    MASTER_PROMPT_TEMPLATE = (
        "Jesteś reżyserem i scenarzystą wideo. Wygeneruj wyłącznie czysty kod JSON "
        "(bez żadnego tekstu przed ani po) dla poniższej listy tematów.\n"
        "Dla KAŻDEGO tematu zwróć jeden obiekt scenariusza w tablicy `scenarios` o dokładnej strukturze:\n"
        "{\n"
        '  "scenarios": [\n'
        "    {\n"
        '      "project_title": "Tytuł filmu odpowiadający tematowi",\n'
        '      "language": "pl",\n'
        '      "slides": [\n'
        "        {\n"
        '          "id": "slide_01",\n'
        '          "template": "stat | bullets | quote",\n'
        '          "title": "Mocny nagłówek slajdu",\n'
        '          "stat_value": "np. 78%",\n'
        '          "stat_label": "Jedno zdanie wyjaśnienia dla stat",\n'
        '          "bullets": ["Punkt 1", "Punkt 2", "Punkt 3"],\n'
        '          "quote": "Krótki cytat dla template=quote",\n'
        '          "author": "Autor cytatu",\n'
        '          "accent_color": "#F59E0B",\n'
        '          "subtitle_text": "Oryginalna pisownia na ekran, np. W 1902 roku S. W. Erdnase opisał Riffle Shuffle.",\n'
        '          "tts_text": "Wersja fonetyczna pod lektora, np. W tysiąc dziewięćset drugim roku Es Wu Erdnejz opisał rifl szafl.",\n'
        '          "flux_prompt": "Detailed cinematic English image prompt for Flux"\n'
        "        }\n"
        "      ]\n"
        "    }\n"
        "  ]\n"
        "}\n"
        "Każdy scenariusz powinien mieć 3-5 slajdów (mieszaj szablony stat, bullets, quote).\n"
        f"{TTS_POLONIZATION_RULES}\n"
        "Oto lista tematów (1 obiekt na każdy temat):\n"
    )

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

    @staticmethod
    def is_notebook_refusal(raw_text: str) -> bool:
        """Sprawdza cały widoczny tekst odpowiedzi (wraz z myśleniem) pod kątem odmowy wtyczki."""
        lowered = (raw_text or "").lower()
        refusal_phrases = (
            "without external plugins",
            "nie mam bezpośredniego dostępu",
            "nie mam dostępu do wtyczki",
            "nie mam dostępu",
            "nie mogę bezpośrednio utworzyć",
            "nie mogę utworzyć notatnika",
            "nie mam możliwości",
            "cannot directly create",
            "don't have access",
        )
        return any(phrase in lowered for phrase in refusal_phrases)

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

    @staticmethod
    def parse_batch_json_response(raw_text: str) -> list[dict[str, Any]]:
        """Parsuje odpowiedź JSON z Gemini Web (obsługuje format obiektu `scenarios`, `batch.json` lub listy)."""
        cleaned = re.sub(r"```(?:json)?|```", "", raw_text, flags=re.IGNORECASE).strip()
        if not cleaned:
            return []

        candidates: list[str] = [cleaned]
        obj_match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if obj_match:
            candidates.append(obj_match.group(0))
        arr_match = re.search(r"\[.*\]", cleaned, flags=re.DOTALL)
        if arr_match:
            candidates.append(arr_match.group(0))

        for candidate in candidates:
            try:
                parsed = json.loads(candidate)
            except json.JSONDecodeError:
                continue

            if isinstance(parsed, dict):
                if isinstance(parsed.get("scenarios"), list):
                    return [item for item in parsed["scenarios"] if isinstance(item, dict)]
                if isinstance(parsed.get("slides"), list):
                    return [parsed]
            elif isinstance(parsed, list):
                valid = [item for item in parsed if isinstance(item, dict) and "slides" in item]
                if valid:
                    return valid
        return []

    @staticmethod
    def parse_research_json(raw_text: str) -> dict[str, Any]:
        """Parsuje JSON badawczy (`queries` + `article_text`) z odpowiedzi Gemini."""
        cleaned = re.sub(r"```(?:json)?|```", "", raw_text or "", flags=re.IGNORECASE).strip()
        if not cleaned:
            return {"queries": [], "search_queries": [], "article_text": "", "summary_text": ""}

        candidates = [cleaned]
        obj_match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if obj_match:
            candidates.append(obj_match.group(0))

        for candidate in candidates:
            try:
                parsed = json.loads(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                raw_queries = parsed.get("queries") or parsed.get("search_queries") or []
                if not isinstance(raw_queries, list):
                    raw_queries = []
                queries = [str(q).strip() for q in raw_queries if str(q).strip()]
                article_text = str(parsed.get("article_text") or parsed.get("summary_text") or "").strip()
                if queries or article_text:
                    return {
                        "queries": queries,
                        "search_queries": queries,
                        "article_text": article_text,
                        "summary_text": article_text,
                    }
        return {"queries": [], "search_queries": [], "article_text": "", "summary_text": ""}

    @staticmethod
    def extract_source_urls(
        raw_text: str,
        extra_hrefs: list[str] | None = None,
        limit: int = 5,
    ) -> list[str]:
        """Wyciąga unikalne adresy URL `https://...` (max `limit`) z odpowiedzi i atrybutów href."""
        ignored_hosts = (
            "gemini.google.com",
            "accounts.google.com",
            "support.google.com",
            "policies.google.com",
            "myaccount.google.com",
            "www.gstatic.com",
            "ssl.gstatic.com",
        )
        candidates: list[str] = []
        if extra_hrefs:
            candidates.extend(extra_hrefs)
        candidates.extend(re.findall(r"https://[^\s<>\"'\)\]\*]+", raw_text or ""))

        unique_urls: list[str] = []
        seen: set[str] = set()
        for raw_url in candidates:
            cleaned = raw_url.strip().rstrip(".,;:!?)\"'`]")
            if not cleaned.startswith("https://"):
                continue
            host = cleaned.split("/", 3)[2].lower() if len(cleaned.split("/", 3)) >= 3 else ""
            if any(host == ig or host.endswith("." + ig) for ig in ignored_hosts):
                continue
            if cleaned not in seen:
                seen.add(cleaned)
                unique_urls.append(cleaned)
                if len(unique_urls) >= limit:
                    break
        return unique_urls

    @staticmethod
    def extract_notebook_url(raw_text: str) -> str | None:
        """Wyciąga bezpośredni URL notatnika (`notebook.google.com` lub `notebooklm.google.com`)."""
        match = re.search(r"https://(?:notebook|notebooklm)\.google\.com/notebook/[a-zA-Z0-9_-]+", raw_text)
        return match.group(0) if match else None

    @staticmethod
    def _log(log_cb: Callable[[str], None] | None, message: str) -> None:
        if log_cb:
            log_cb(message)
