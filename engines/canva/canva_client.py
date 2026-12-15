"""
Cel pliku:
    Klient `CanvaClient` wykonujący autoryzowane zapytania REST API i sprawdzający status połączenia Canva.

Format danych wejściowych:
    Katalog bazowy projektu, opcjonalne ścieżki do tokenów i `.env` oraz parametry żądań HTTP.

Format danych wyjściowych:
    Zdekodowane odpowiedzi JSON Canva API, pobrane pliki binarne oraz status konta.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx

from engines.canva.canva_oauth import (  # noqa: F401
    CANVA_API_BASE,
    CANVA_AUTH_URL,
    CANVA_SCOPES,
    CANVA_TOKEN_URL,
    DEFAULT_REDIRECT_URI,
    CanvaApiError,
    CanvaOAuthMixin,
    format_canva_error_message,
)


class CanvaClient(CanvaOAuthMixin):
    """Obsługuje OAuth 2.0 PKCE, rotację tokenów oraz autoryzowane zapytania do Canva REST API."""

    _pending_states: dict[str, dict[str, Any]] = {}

    def __init__(self, base_dir: Path, tokens_path: Path | None = None, env_path: Path | None = None) -> None:
        self.base_dir = Path(base_dir)
        self.env_path = env_path or (self.base_dir / ".env")
        self.tokens_path = tokens_path or (self.base_dir / "config" / "canva_tokens.json")

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        content: bytes | None = None,
        extra_headers: dict[str, str] | None = None,
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        """Wykonuje uwierzytelnione zapytanie do Canva Connect REST API z auto-odświeżeniem przy 401."""
        url = path if path.startswith("http") else f"{CANVA_API_BASE}{path}"
        token = await self.get_valid_access_token()

        for attempt in range(2):
            headers = {"Authorization": f"Bearer {token}"}
            if extra_headers:
                headers.update(extra_headers)
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.request(
                    method=method.upper(),
                    url=url,
                    params=params,
                    json=json_body,
                    content=content,
                    headers=headers,
                )
            if resp.status_code == 401 and attempt == 0 and self.read_tokens().get("refresh_token"):
                refreshed = await self.refresh_access_token()
                token = str(refreshed.get("access_token") or "")
                continue
            if resp.status_code >= 400:
                raise CanvaApiError(
                    format_canva_error_message(resp.status_code, resp.text),
                    status_code=resp.status_code,
                )
            if not resp.content:
                return {}
            return resp.json()
        return {}

    async def download_bytes(self, download_url: str, timeout: float = 60.0) -> bytes:
        """Pobiera wyeksportowany zasób binarny (PNG) z tymczasowego adresu Canvy."""
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            resp = await client.get(download_url)
        if resp.status_code >= 400:
            raise CanvaApiError(
                format_canva_error_message(resp.status_code, resp.text),
                status_code=resp.status_code,
            )
        return resp.content

    def get_local_status(self) -> dict[str, Any]:
        """Szybki lokalny odczyt stanu połączenia (bez zapytania HTTP — pod `/api/health`)."""
        tokens = self.read_tokens()
        creds = self.get_public_credentials()
        connected = bool(tokens.get("access_token"))
        return {
            "online": connected,
            "connected": connected,
            "configured": creds["configured"],
            "label": "Połączono" if connected else "Niepołączono",
            "expires_at": tokens.get("expires_at"),
        }

    async def get_status(self, verify_remote: bool = True) -> dict[str, Any]:
        """Sprawdza połączenie z Canvą i pobiera profil konta (`GET /v1/users/me`)."""
        creds = self.get_public_credentials()
        tokens = self.read_tokens()
        if not tokens.get("access_token"):
            return {
                "connected": False,
                "configured": creds["configured"],
                "display_name": None,
                "user_id": None,
                "scope": "",
                "expires_at": None,
                "error": None,
            }

        if not verify_remote:
            return {
                "connected": True,
                "configured": creds["configured"],
                "display_name": None,
                "user_id": None,
                "scope": str(tokens.get("scope", "")),
                "expires_at": tokens.get("expires_at"),
                "error": None,
            }

        try:
            me = await self.request("GET", "/v1/users/me")
            team_user = me.get("team_user") or {}
            profile = me.get("profile") or {}
            display_name = (
                profile.get("display_name")
                or team_user.get("display_name")
                or me.get("display_name")
                or "Konto Canva"
            )
            user_id = team_user.get("user_id") or me.get("user_id")
            return {
                "connected": True,
                "configured": creds["configured"],
                "display_name": str(display_name),
                "user_id": str(user_id) if user_id else None,
                "scope": str(tokens.get("scope", "")),
                "expires_at": tokens.get("expires_at"),
                "error": None,
            }
        except Exception as exc:
            return {
                "connected": False,
                "configured": creds["configured"],
                "display_name": None,
                "user_id": None,
                "scope": str(tokens.get("scope", "")),
                "expires_at": tokens.get("expires_at"),
                "error": str(exc),
            }
