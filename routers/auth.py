"""
Cel pliku:
    Router FastAPI obsługujący logowanie do panelu Learning OS / AI Video Factory.
    Dane uwierzytelnniające (`APP_LOGIN`, `APP_PASSWORD`) są odczytywane wyłącznie z `.env` / zmiennych środowiskowych.

Format danych wejściowych:
    - Żądania JSON (`LoginRequest`: `login`, `password`) na `/api/auth/login`.

Format danych wyjściowych:
    - Strona HTML (`/login`) oraz odpowiedzi JSON (`/api/auth/login`, `/api/auth/logout`) z ciasteczkiem `HttpOnly`.

Klucze używane z `config.json`:
    - Brak (konfiguracja pochodzi wyłącznie ze zmiennych środowiskowych `.env`).
"""

from __future__ import annotations

import hashlib
import hmac
import os
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel

from routers import dependencies as deps

router = APIRouter()

SESSION_COOKIE_NAME = "vf_session"
RATE_LIMIT_MAX_ATTEMPTS = 5
RATE_LIMIT_WINDOW_SECONDS = 60

_LOGIN_ATTEMPTS: dict[str, deque[float]] = defaultdict(deque)
_RATE_LOCK = threading.Lock()


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


def _check_rate_limit(ip: str) -> int:
    """Zwraca liczbę sekund do odblokowania (0 jeśli dozwolone)."""
    now = time.monotonic()
    with _RATE_LOCK:
        attempts = _LOGIN_ATTEMPTS[ip]
        while attempts and now - attempts[0] > RATE_LIMIT_WINDOW_SECONDS:
            attempts.popleft()
        if len(attempts) >= RATE_LIMIT_MAX_ATTEMPTS:
            retry_after = int(RATE_LIMIT_WINDOW_SECONDS - (now - attempts[0])) + 1
            return max(retry_after, 1)
        return 0


def _record_failed_attempt(ip: str) -> None:
    now = time.monotonic()
    with _RATE_LOCK:
        _LOGIN_ATTEMPTS[ip].append(now)


def _clear_failed_attempts(ip: str) -> None:
    with _RATE_LOCK:
        _LOGIN_ATTEMPTS.pop(ip, None)


class LoginRequest(BaseModel):
    login: str
    password: str


def _load_env_file() -> None:
    """Ładuje zmienne z pliku `.env` w katalogu głównym, jeśli jeszcze nie są ustawione."""
    base_dir = Path(deps.resolve_dep("BASE_DIR"))
    env_path = base_dir / ".env"
    if not env_path.is_file():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(env_path, override=False)
        return
    except ImportError:
        pass

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if (value.startswith("'") and value.endswith("'")) or (
            value.startswith('"') and value.endswith('"')
        ):
            value = value[1:-1]
        os.environ.setdefault(key, value)


def _get_expected_credentials() -> tuple[str, str]:
    _load_env_file()
    login = os.getenv("APP_LOGIN", "")
    password = os.getenv("APP_PASSWORD", "")
    return login, password


def _build_session_token(login: str, password: str) -> str:
    secret = (os.getenv("APP_SESSION_SECRET") or password or "vf-default-secret").encode("utf-8")
    return hmac.new(secret, login.encode("utf-8"), hashlib.sha256).hexdigest()


def is_authenticated(request: Request) -> bool:
    """Sprawdza, czy żądanie posiada ważną sesję logowania."""
    expected_login, expected_password = _get_expected_credentials()
    if not expected_login or not expected_password:
        return True
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME, "")
    if not cookie_token:
        return False
    expected_token = _build_session_token(expected_login, expected_password)
    return hmac.compare_digest(cookie_token, expected_token)


@router.get("/login", include_in_schema=False)
async def serve_login(request: Request) -> Response:
    """Serwuje stronę logowania lub przekierowuje na `/` jeśli sesja jest aktywna."""
    if is_authenticated(request):
        return RedirectResponse(url="/", status_code=302)
    templates_dir = Path(deps.resolve_dep("BASE_DIR")) / "templates"
    tpl = deps.resolve_dep("TEMPLATES")
    if tpl is None:
        from fastapi.templating import Jinja2Templates

        tpl = Jinja2Templates(directory=str(templates_dir))
    return tpl.TemplateResponse(request, "login.html")


@router.post("/api/auth/login")
async def api_login(payload: LoginRequest, request: Request) -> JSONResponse:
    """Weryfikuje login i hasło względem `.env`, egzekwuje rate limiting i ustawia ciasteczko HttpOnly."""
    ip = _client_ip(request)
    retry_after = _check_rate_limit(ip)
    if retry_after > 0:
        return JSONResponse(
            status_code=429,
            content={"detail": f"Zbyt wiele prób logowania. Spróbuj ponownie za {retry_after} s."},
            headers={"Retry-After": str(retry_after), "Cache-Control": "no-store"},
        )

    expected_login, expected_password = _get_expected_credentials()
    if not expected_login or not expected_password:
        raise HTTPException(status_code=500, detail="Brak konfiguracji logowania w pliku .env")

    login_ok = hmac.compare_digest(payload.login.strip(), expected_login)
    password_ok = hmac.compare_digest(payload.password, expected_password)
    if not (login_ok and password_ok):
        _record_failed_attempt(ip)
        raise HTTPException(status_code=401, detail="Nieprawidłowy login lub hasło")

    _clear_failed_attempts(ip)
    token = _build_session_token(expected_login, expected_password)
    resp = JSONResponse({"ok": True}, headers={"Cache-Control": "no-store"})
    resp.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return resp


@router.post("/api/auth/logout")
async def api_logout() -> JSONResponse:
    """Wylogowuje użytkownika i usuwa ciasteczko sesyjne."""
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return resp
