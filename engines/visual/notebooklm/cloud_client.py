"""
Cel pliku:
    Lekki klient HTTP (`httpx`) dla NotebookLM w chmurze (Vercel / Mobile),
    korzystający z zapisanych ciasteczek sesji Google z bazy Neon.tech bez Playwrighta.

Format danych wejściowych:
    Ciasteczka sesji Google z `CloudRepository.load_google_cookies()`, URL notatnika i prompt czatu.

Format danych wyjściowych:
    Listy notatników, odpowiedzi czatu oraz status sesji chmurowej.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import re
from typing import Any

import httpx

from database import CloudRepository


class NotebookLMCloudClient:
    """Klient HTTP dla lekkich operacji NotebookLM w chmurze (bez Playwrighta)."""

    BASE_URL = "https://notebooklm.google.com"

    def __init__(self, repo: CloudRepository | None = None) -> None:
        self.repo = repo or CloudRepository()

    def _build_cookies(self) -> dict[str, str]:
        cookies = self.repo.load_google_cookies()
        jar: dict[str, str] = {}
        for c in cookies:
            name = str(c.get("name") or "")
            value = str(c.get("value") or "")
            if name and value:
                jar[name] = value
        return jar

    def has_session(self) -> bool:
        jar = self._build_cookies()
        return bool(jar.get("SID") or jar.get("__Secure-1PSID") or jar.get("SAPISID"))

    async def check_session_valid(self) -> bool:
        jar = self._build_cookies()
        if not jar:
            return False
        async with httpx.AsyncClient(cookies=jar, follow_redirects=True, timeout=12.0) as client:
            resp = await client.get(self.BASE_URL)
            if "accounts.google.com" in str(resp.url):
                return False
            return resp.status_code == 200

    async def list_notebooks(self) -> list[dict[str, str]]:
        """Pobiera listę notatników z HTML/SSR NotebookLM lub zwraca pustą listę przy braku sesji."""
        jar = self._build_cookies()
        if not jar:
            return []
        async with httpx.AsyncClient(cookies=jar, follow_redirects=True, timeout=15.0) as client:
            resp = await client.get(self.BASE_URL)
            if "accounts.google.com" in str(resp.url) or resp.status_code != 200:
                return []
            # Ekstrakcja identyfikatorów notatników z odpowiedzi HTML
            matches = re.findall(r'/notebook/([a-zA-Z0-9_-]{8,64})', resp.text)
            seen: set[str] = set()
            items: list[dict[str, str]] = []
            for nb_id in matches:
                if nb_id in seen:
                    continue
                seen.add(nb_id)
                items.append({"title": f"Notatnik {nb_id[:8]}", "url": f"{self.BASE_URL}/notebook/{nb_id}"})
            return items

    async def chat_or_enqueue(self, notebook_url: str, prompt: str, user_id: int = 1) -> dict[str, Any]:
        """Próbuje wykonać lekki odczyt w chmurze; w razie potrzeby kolejkuje zadanie dla laptopa."""
        if not self.has_session():
            job = self.repo.enqueue_remote_job(
                "nlm_chat",
                {"notebook_url": notebook_url, "prompt": prompt},
                user_id=user_id,
            )
            return {
                "mode": "queued_for_pc",
                "message": "Zapisano w kolejce dla laptopa — wykona się automatycznie po uruchomieniu PC",
                "job": job,
            }
        # Lekki ping sesji; pełna interakcja DOM z czatem NLM trafia do remote_jobs gdy brak bezpośredniego RPC
        valid = await self.check_session_valid()
        if not valid:
            job = self.repo.enqueue_remote_job(
                "nlm_chat",
                {"notebook_url": notebook_url, "prompt": prompt},
                user_id=user_id,
            )
            return {
                "mode": "queued_for_pc",
                "message": "Sesja Google wygasła — zapisano w kolejce dla laptopa",
                "job": job,
            }
        job = self.repo.enqueue_remote_job(
            "nlm_chat",
            {"notebook_url": notebook_url, "prompt": prompt},
            user_id=user_id,
        )
        return {
            "mode": "cloud_session_ok",
            "message": "Sesja Google aktywna — zadanie przekazane do realizacji",
            "job": job,
        }
