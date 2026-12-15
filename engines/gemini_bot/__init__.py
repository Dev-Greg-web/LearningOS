"""
Cel pliku:
    Pakiet automatyzacji `gemini.google.com` (`GeminiWebBot` + sterownik Chrome CDP).

Format danych wejściowych:
    Konfiguracja `gemini_web.*` z `config.json`.

Format danych wyjściowych:
    Re-eksport `GeminiWebBot`, `CHROME_PROFILE_LOCK`, `launch_visible_chrome`, `open_login_browser_process`, `reset_bot_state`.

Klucze używane z `config.json`:
    `gemini_web.*`.
"""

from __future__ import annotations

from engines.gemini_bot.bot import GeminiWebBot
from engines.gemini_bot.browser_driver import (
    CHROME_PROFILE_LOCK,
    LIVE_BOT_SCREENSHOT,
    MIN_GOOGLE_COOKIES_BYTES,
    ROOT_DIR,
    find_browser_exe,
    launch_visible_chrome,
    live_preview_stream,
    open_login_browser_process,
    reset_bot_state,
)

__all__ = [
    "CHROME_PROFILE_LOCK",
    "LIVE_BOT_SCREENSHOT",
    "MIN_GOOGLE_COOKIES_BYTES",
    "ROOT_DIR",
    "GeminiWebBot",
    "find_browser_exe",
    "launch_visible_chrome",
    "live_preview_stream",
    "open_login_browser_process",
    "reset_bot_state",
]
