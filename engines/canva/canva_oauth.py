"""
Cel pliku:
    Obsługa OAuth 2.0 PKCE, poświadczeń `.env`, wymiany i odświeżania tokenów Canva oraz błędów `CanvaApiError`.

Format danych wejściowych:
    Poświadczenia `CANVA_CLIENT_ID` / `CANVA_CLIENT_SECRET`, kody OAuth oraz plik `canva_tokens.json`.

Format danych wyjściowych:
    Adres autoryzacji PKCE, ważny `access_token` oraz czytelne wyjątki `CanvaApiError`.

Klucze używane z `config.json`:
    Brak (konfiguracja w `.env` i `config/canva_tokens.json`).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from dotenv import dotenv_values, set_key

CANVA_AUTH_URL = "https://www.canva.com/api/oauth/authorize"
CANVA_TOKEN_URL = "https://api.canva.com/rest/v1/oauth/token"
CANVA_API_BASE = "https://api.canva.com/rest"
CANVA_SCOPES = (
    "design:content:read design:content:write design:meta:read "
    "brandtemplate:meta:read brandtemplate:content:read "
    "asset:read asset:write profile:read"
)
DEFAULT_REDIRECT_URI = "http://127.0.0.1:8000/api/canva/callback"


class CanvaApiError(RuntimeError):
    """Błąd wywołania Canva Connect API wraz z kodem HTTP i opisem po polsku."""

    def __init__(self, message: str, status_code: int = 400, error_code: str = "") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


def format_canva_error_message(status_code: int, raw_detail: Any) -> str:
    """Zamienia komunikaty błędów OAuth / REST Canvy na zrozumiałe instrukcje po polsku."""
    raw_text = raw_detail if isinstance(raw_detail, str) else json.dumps(raw_detail, ensure_ascii=False)
    lowered = raw_text.lower()

    if "invalid_scope" in lowered or "insufficient_scope" in lowered or "brandtemplate" in lowered and status_code == 403:
        return (
            "Brak uprawnień lub blokada zakresu (scope) w Canvie. "
            "Jeśli używasz konta szkolnego (Canva for Education) lub darmowego bez Canva Teams/Enterprise, "
            "funkcje Brand Templates / Autofill mogą być zablokowane — sprawdź w Canva Developer Portal zaznaczone uprawnienia (Scopes) "
            "lub użyj zwykłego `design_id`."
        )
    if "access_denied" in lowered:
        return (
            "Odmowa dostępu podczas autoryzacji Canva OAuth. Użytkownik anulował zgodę albo administrator konta "
            "(np. szkolnego/firmowego) zablokował integrację."
        )
    if "invalid_client" in lowered or status_code == 401:
        return (
            "Błąd uwierzytelnienia klienta Canva (`invalid_client` / 401). "
            "Sprawdź poprawność `CANVA_CLIENT_ID`, `CANVA_CLIENT_SECRET` oraz dokładną zgodność `Redirect URI` w Canva Developer Portal."
        )
    if "invalid_grant" in lowered:
        return "Kod autoryzacyjny lub `refresh_token` Canvy wygasł. Kliknij „Połącz z Canvą (OAuth)” ponownie."
    if status_code == 403:
        return (
            f"Canva zwróciła 403 Forbidden ({raw_text}). Konto może nie mieć uprawnień do wybranego zasobu, "
            "szablonu Brand Template albo zakresu API."
        )
    if status_code == 429:
        return "Przekroczono limit zapytań Canva API (429 Too Many Requests). Odczekaj chwilę i spróbuj ponownie."
    return f"Błąd Canva API (HTTP {status_code}): {raw_text}"


class CanvaOAuthMixin:
    """Metody OAuth 2.0 PKCE, zarządzania `.env` i tokenami Canva."""

    def _read_env_map(self) -> dict[str, str]:
        data: dict[str, str] = {}
        if self.env_path.exists():
            raw = dotenv_values(str(self.env_path))
            for k, v in raw.items():
                if v is not None:
                    data[str(k)] = str(v)
        for key in ("CANVA_CLIENT_ID", "CANVA_CLIENT_SECRET", "CANVA_REDIRECT_URI"):
            env_val = os.environ.get(key)
            if env_val and not data.get(key):
                data[key] = env_val
        return data

    def get_credentials(self) -> dict[str, str]:
        """Zwraca `client_id`, `client_secret` i `redirect_uri` z `.env`."""
        env_map = self._read_env_map()
        return {
            "client_id": env_map.get("CANVA_CLIENT_ID", "").strip(),
            "client_secret": env_map.get("CANVA_CLIENT_SECRET", "").strip(),
            "redirect_uri": env_map.get("CANVA_REDIRECT_URI", "").strip() or DEFAULT_REDIRECT_URI,
        }

    def get_public_credentials(self) -> dict[str, Any]:
        """Zwraca dane do UI bez ujawniania pełnego `CANVA_CLIENT_SECRET`."""
        creds = self.get_credentials()
        return {
            "client_id": creds["client_id"],
            "has_client_secret": bool(creds["client_secret"]),
            "redirect_uri": creds["redirect_uri"],
            "configured": bool(creds["client_id"] and creds["client_secret"]),
        }

    def save_credentials(
        self,
        client_id: str | None = None,
        client_secret: str | None = None,
        redirect_uri: str | None = None,
    ) -> dict[str, Any]:
        """Zapisuje klucze aplikacji Canva do lokalnego pliku `.env`."""
        self.env_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.env_path.exists():
            self.env_path.write_text("", encoding="utf-8")

        if client_id is not None:
            clean_id = client_id.strip()
            set_key(str(self.env_path), "CANVA_CLIENT_ID", clean_id)
            os.environ["CANVA_CLIENT_ID"] = clean_id
        if client_secret is not None and client_secret.strip():
            clean_secret = client_secret.strip()
            set_key(str(self.env_path), "CANVA_CLIENT_SECRET", clean_secret)
            os.environ["CANVA_CLIENT_SECRET"] = clean_secret
        if redirect_uri is not None:
            clean_uri = redirect_uri.strip() or DEFAULT_REDIRECT_URI
            set_key(str(self.env_path), "CANVA_REDIRECT_URI", clean_uri)
            os.environ["CANVA_REDIRECT_URI"] = clean_uri
        return self.get_public_credentials()

    @staticmethod
    def generate_pkce_pair() -> tuple[str, str]:
        """Generuje kryptograficzną parę `(code_verifier, code_challenge)` dla PKCE S256."""
        verifier = secrets.token_urlsafe(64)[:96]
        digest = hashlib.sha256(verifier.encode("ascii")).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
        return verifier, challenge

    def build_authorization_url(self, scopes: str | None = None) -> tuple[str, str, str]:
        """Buduje URL zgody OAuth 2.0 PKCE i zapamiętuje `code_verifier` pod kluczem `state`."""
        creds = self.get_credentials()
        if not creds["client_id"] or not creds["client_secret"]:
            raise CanvaApiError(
                "Brak `CANVA_CLIENT_ID` lub `CANVA_CLIENT_SECRET`. Uzupełnij je w zakładce Ustawienia -> Canva.",
                status_code=400,
                error_code="missing_credentials",
            )

        now = time.time()
        expired = [k for k, v in self._pending_states.items() if now - v.get("created_at", 0) > 900]
        for k in expired:
            self._pending_states.pop(k, None)

        verifier, challenge = self.generate_pkce_pair()
        state = secrets.token_urlsafe(24)
        self._pending_states[state] = {
            "code_verifier": verifier,
            "redirect_uri": creds["redirect_uri"],
            "created_at": now,
        }

        params = {
            "response_type": "code",
            "client_id": creds["client_id"],
            "redirect_uri": creds["redirect_uri"],
            "scope": (scopes or CANVA_SCOPES).strip(),
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": state,
        }
        return f"{CANVA_AUTH_URL}?{urlencode(params)}", state, verifier

    def _basic_auth_header(self) -> str:
        creds = self.get_credentials()
        if not creds["client_id"] or not creds["client_secret"]:
            raise CanvaApiError(
                "Brak `CANVA_CLIENT_ID` lub `CANVA_CLIENT_SECRET` w pliku `.env`.",
                status_code=400,
                error_code="missing_credentials",
            )
        token = base64.b64encode(f"{creds['client_id']}:{creds['client_secret']}".encode("utf-8")).decode("ascii")
        return f"Basic {token}"

    def read_tokens(self) -> dict[str, Any]:
        """Odczytuje zapisane tokeny OAuth z `config/canva_tokens.json`."""
        if not self.tokens_path.exists():
            return {}
        try:
            data = json.loads(self.tokens_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def save_tokens(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Zapisuje `access_token`, `refresh_token` i czas wygaśnięcia do `config/canva_tokens.json`."""
        self.tokens_path.parent.mkdir(parents=True, exist_ok=True)
        expires_in = float(payload.get("expires_in") or 3600)
        existing = self.read_tokens()
        record = {
            "access_token": str(payload.get("access_token", "")),
            "refresh_token": str(payload.get("refresh_token") or existing.get("refresh_token", "")),
            "token_type": str(payload.get("token_type", "Bearer")),
            "scope": str(payload.get("scope") or existing.get("scope", CANVA_SCOPES)),
            "expires_in": int(expires_in),
            "expires_at": time.time() + max(60.0, expires_in),
            "updated_at": time.time(),
        }
        self.tokens_path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        return record

    def has_tokens(self) -> bool:
        """Zwraca True, jeśli istnieje zapisany `access_token`."""
        return bool(self.read_tokens().get("access_token"))

    def disconnect(self) -> None:
        """Usuwa lokalny plik `config/canva_tokens.json` i odłącza konto."""
        if self.tokens_path.exists():
            self.tokens_path.unlink()

    async def exchange_code(self, code: str, state: str) -> dict[str, Any]:
        """Wymienia kod autoryzacyjny z callbacka OAuth na parę tokenów z użyciem PKCE `code_verifier`."""
        pending = self._pending_states.pop(state, None)
        if not pending:
            raise CanvaApiError(
                "Nieprawidłowy lub wygasły parametr `state` sesji OAuth. Spróbuj połączyć się z Canvą ponownie.",
                status_code=400,
                error_code="invalid_state",
            )

        form_data = {
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": pending["code_verifier"],
            "redirect_uri": pending.get("redirect_uri") or self.get_credentials()["redirect_uri"],
        }
        headers = {
            "Authorization": self._basic_auth_header(),
            "Content-Type": "application/x-www-form-urlencoded",
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(CANVA_TOKEN_URL, data=form_data, headers=headers)

        if resp.status_code >= 400:
            raise CanvaApiError(
                format_canva_error_message(resp.status_code, resp.text),
                status_code=resp.status_code,
            )
        return self.save_tokens(resp.json())

    async def refresh_access_token(self) -> dict[str, Any]:
        """Odświeża wygasły `access_token` przy użyciu `refresh_token`."""
        tokens = self.read_tokens()
        refresh_tok = str(tokens.get("refresh_token") or "").strip()
        if not refresh_tok:
            raise CanvaApiError(
                "Brak `refresh_token` Canvy. Połącz konto ponownie przez przycisk OAuth.",
                status_code=401,
                error_code="missing_refresh_token",
            )

        headers = {
            "Authorization": self._basic_auth_header(),
            "Content-Type": "application/x-www-form-urlencoded",
        }
        form_data = {
            "grant_type": "refresh_token",
            "refresh_token": refresh_tok,
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(CANVA_TOKEN_URL, data=form_data, headers=headers)

        if resp.status_code >= 400:
            raise CanvaApiError(
                format_canva_error_message(resp.status_code, resp.text),
                status_code=resp.status_code,
            )
        return self.save_tokens(resp.json())

    async def get_valid_access_token(self) -> str:
        """Zwraca ważny `access_token`, automatycznie odświeżając go przed wygaśnięciem."""
        tokens = self.read_tokens()
        access_tok = str(tokens.get("access_token") or "").strip()
        if not access_tok:
            raise CanvaApiError(
                "Canva nie jest połączona. Kliknij „Połącz z Canvą (OAuth)” w zakładce Ustawienia.",
                status_code=401,
                error_code="not_connected",
            )
        expires_at = float(tokens.get("expires_at") or 0.0)
        if expires_at - time.time() < 90.0:
            refreshed = await self.refresh_access_token()
            access_tok = str(refreshed.get("access_token") or "")
        return access_tok
