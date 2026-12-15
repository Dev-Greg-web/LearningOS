"""
Cel pliku:
    Router FastAPI dla chmurowego logowania Google OAuth 2.0 per użytkownik (`user_id`).

Format danych wejściowych:
    Żądania HTTP: `/api/google/auth-url`, `/api/google/callback`, `/api/google/status`, `/api/google/disconnect`.

Format danych wyjściowych:
    URL autoryzacji Google, przekierowanie po callbacku oraz status połączenia JSON.

Klucze używane z `config.json`:
    Brak (konfiguracja przez zmienne środowiskowe `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `APP_SECRET_KEY`).
"""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request as UrlRequest, urlopen
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from database.users import UserRepository
from routers.auth import get_current_user

router = APIRouter()

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GOOGLE_SCOPES = " ".join([
    "openid",
    "email",
    "profile",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/youtube.upload",
])


def _state_secret() -> bytes:
    secret = os.getenv("APP_SECRET_KEY") or os.getenv("SESSION_SECRET") or "learning-os-google-oauth-dev"
    return secret.encode("utf-8")


def _sign_state(user_id: int) -> str:
    ts = str(int(time.time()))
    payload = f"{user_id}:{ts}"
    sig = hmac.new(_state_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{payload}:{sig}"


def _verify_state(state: str) -> int | None:
    try:
        uid_str, ts_str, sig = state.split(":", 2)
        if abs(time.time() - int(ts_str)) > 900:
            return None
        expected = hmac.new(_state_secret(), f"{uid_str}:{ts_str}".encode("utf-8"), hashlib.sha256).hexdigest()[:24]
        if not hmac.compare_digest(sig, expected):
            return None
        return int(uid_str)
    except Exception:
        return None


def _redirect_uri(request: Request) -> str:
    base = str(request.base_url).rstrip("/")
    return f"{base}/api/google/callback"


@router.get("/api/google/auth-url")
async def api_google_auth_url(request: Request, user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Buduje URL autoryzacji Google OAuth 2.0 z podpisanym `state` zawierającym `user_id`."""
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not client_id:
        raise HTTPException(status_code=503, detail="Brak zmiennej środowiskowej GOOGLE_CLIENT_ID.")
    params = {
        "client_id": client_id,
        "redirect_uri": _redirect_uri(request),
        "response_type": "code",
        "scope": GOOGLE_SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "state": _sign_state(int(user["id"])),
    }
    return {"ok": True, "auth_url": f"{GOOGLE_AUTH_URL}?{urlencode(params)}"}


@router.get("/api/google/callback")
async def api_google_callback(request: Request, code: str = "", state: str = "", error: str = "") -> RedirectResponse:
    """Wymienia `code` na tokeny Google, pobiera e-mail i zapisuje w bazie dla `user_id`."""
    if error or not code:
        return RedirectResponse(url="/?google=error", status_code=302)
    user_id = _verify_state(state)
    if user_id is None:
        return RedirectResponse(url="/?google=invalid_state", status_code=302)

    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        return RedirectResponse(url="/?google=not_configured", status_code=302)

    body = urlencode({
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": _redirect_uri(request),
        "grant_type": "authorization_code",
    }).encode("utf-8")
    try:
        req = UrlRequest(GOOGLE_TOKEN_URL, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urlopen(req, timeout=15) as resp:
            tokens = json.loads(resp.read().decode("utf-8"))
        access_token = tokens.get("access_token", "")
        refresh_token = tokens.get("refresh_token", "")
        expires_in = int(tokens.get("expires_in") or 3600)
        email = ""
        if access_token:
            u_req = UrlRequest(GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"})
            with urlopen(u_req, timeout=10) as u_resp:
                u_info = json.loads(u_resp.read().decode("utf-8"))
                email = str(u_info.get("email") or "")
        UserRepository().save_user_google_oauth(user_id, {
            "google_access_token": access_token,
            "google_refresh_token": refresh_token,
            "google_email": email,
            "google_expires_at": int(time.time()) + expires_in,
        })
        return RedirectResponse(url="/?google=connected", status_code=302)
    except Exception:
        return RedirectResponse(url="/?google=error", status_code=302)


@router.get("/api/google/status")
async def api_google_status(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Zwraca status połączenia Google OAuth 2.0 dla aktualnie zalogowanego użytkownika."""
    data = UserRepository().get_user_google_oauth(int(user["id"]))
    connected = bool(data.get("google_access_token") or data.get("google_refresh_token"))
    return {"connected": connected, "email": data.get("google_email", "") if connected else ""}


@router.post("/api/google/disconnect")
async def api_google_disconnect(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Odłącza konto Google OAuth 2.0 dla aktualnie zalogowanego użytkownika."""
    UserRepository().clear_user_google_oauth(int(user["id"]))
    return {"ok": True, "connected": False, "email": ""}
