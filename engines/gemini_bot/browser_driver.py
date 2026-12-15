"""
Cel pliku:
    Zarządzanie przeglądarką Microsoft Edge / Chrome CDP, blokadą profilu `CHROME_PROFILE_LOCK`, logowaniem i podglądem na żywo.

Format danych wejściowych:
    Konfiguracja `gemini_web.*`, ścieżka profilu oraz callback podglądu `preview_cb`.

Format danych wyjściowych:
    Kontekst Playwright, zrzuty podglądu na żywo i reset sesji bota.

Klucze używane z `config.json`:
    `gemini_web.profile_dir`, `gemini_web.app_url`.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Callable

from playwright.async_api import async_playwright

CHROME_PROFILE_LOCK = asyncio.Lock()
MIN_GOOGLE_COOKIES_BYTES = 20 * 1024
ROOT_DIR = Path(__file__).resolve().parents[2]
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
        "--new-window",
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