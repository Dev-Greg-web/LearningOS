"""Cel pliku:
    Konfiguracja sesji i limity dzienne.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Callable
from config_loader import resolve_project_path


try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None


class BrowserUsageMixin:
    def _nlm_cfg(self) -> dict[str, Any]:
        return self.config.get("visual", {}).get("notebooklm", {})

    def _usage_file_path(self) -> Path:
        raw = self._nlm_cfg().get("usage_file", "temp/nlm_usage.json")
        return resolve_project_path(raw)

    def _profile_dir_path(self) -> Path:
        raw = self._nlm_cfg().get("profile_dir", "./chrome_nlm_profile")
        return resolve_project_path(raw)

    async def _ensure_notebook_workspace_ready(self, page: Any, log_cb: Callable[[str], None] | None = None) -> None:
        """Sprawdza logowanie Google oraz automatycznie klika przycisk wejścia na stronie powitalnej `/trynow`."""
        if "accounts.google.com" in page.url.lower():
            raise RuntimeError(
                "Brak aktywnej sesji Google w NotebookLM. Kliknij 'Otwórz okno bota (Jednorazowe logowanie Google)' i zaloguj się."
            )

        if "/trynow" in page.url.lower():
            if log_cb:
                log_cb("[NotebookLM] Wykryto stronę powitalną /trynow (Gemini Notebook) — klikam wejście...")
            try_btn = page.locator(
                'button:has-text("Wypróbuj"), a:has-text("Wypróbuj"), '
                'button:has-text("Try now"), a:has-text("Try now"), '
                'button:has-text("Try Gemini Notebook"), a:has-text("Try Gemini Notebook"), '
                'button:has-text("Rozpocznij"), a:has-text("Rozpocznij"), '
                'button:has-text("Get started"), a:has-text("Get started"), '
                'button:has-text("Open"), a:has-text("Open")'
            ).first
            try:
                if await try_btn.count() > 0 and await try_btn.is_visible():
                    await try_btn.click()
                    await page.wait_for_timeout(3500)
                else:
                    # Fallback bezpośredniego wejścia do aplikacji
                    await page.goto("https://notebooklm.google.com/?authuser=0", wait_until="domcontentloaded", timeout=30000)
                    await page.wait_for_timeout(3000)
            except Exception:
                pass

            if "accounts.google.com" in page.url.lower():
                raise RuntimeError(
                    "Brak aktywnej sesji Google w NotebookLM. Kliknij 'Otwórz okno bota (Jednorazowe logowanie Google)' i zaloguj się."
                )

    def _read_daily_usage(self) -> tuple[int, int]:
        limit = int(self._nlm_cfg().get("daily_limit", 20))
        usage_path = self._usage_file_path()
        today_str = date.today().isoformat()
        if not usage_path.exists():
            return 0, limit
        try:
            data = json.loads(usage_path.read_text(encoding="utf-8"))
            if data.get("date") != today_str:
                return 0, limit
            return int(data.get("count", 0)), limit
        except Exception:
            return 0, limit

    def _increment_daily_usage(self) -> tuple[int, int]:
        used, limit = self._read_daily_usage()
        new_count = used + 1
        usage_path = self._usage_file_path()
        usage_path.parent.mkdir(parents=True, exist_ok=True)
        usage_path.write_text(
            json.dumps({"date": date.today().isoformat(), "count": new_count}, indent=2),
            encoding="utf-8",
        )
        return new_count, limit

    async def check_status(self) -> dict[str, Any]:
        """Sprawdza dzienny limit zapytań NotebookLM."""
        used, limit = self._read_daily_usage()
        remaining = max(0, limit - used)
        if remaining <= 0:
            return {
                "online": False,
                "label": f"Limit dzienny wyczerpany ({used}/{limit})",
                "details": {"used": used, "limit": limit},
            }
        return {
            "online": True,
            "label": f"Limit dzienny: {used}/{limit}",
            "details": {"used": used, "limit": limit, "remaining": remaining},
        }
