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

from database import UserRepository, init_db
from routers import dependencies as deps

router = APIRouter()
_USER_REPO = UserRepository()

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


def _session_secret() -> bytes:
    _, password = _get_expected_credentials()
    return (os.getenv("APP_SESSION_SECRET") or password or "vf-default-secret").encode("utf-8")


def _build_session_token(user_id: int, username: str) -> str:
    payload = f"{user_id}:{username}"
    sig = hmac.new(_session_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


_ADMIN_SYNCED = False
_ADMIN_SYNC_LOCK = threading.Lock()


def _sync_admin(force: bool = False) -> None:
    global _ADMIN_SYNCED
    if _ADMIN_SYNCED and not force:
        return
    with _ADMIN_SYNC_LOCK:
        if _ADMIN_SYNCED and not force:
            return
        init_db()
        expected_login, expected_password = _get_expected_credentials()
        if expected_login and expected_password:
            _USER_REPO.sync_super_admin(expected_login, expected_password)
        _ADMIN_SYNCED = True


def get_current_user(request: Request) -> dict | None:
    """Zwraca słownik zalogowanego użytkownika z sesji lub None."""
    _sync_admin()
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME, "")
    if not cookie_token:
        return None
    parts = cookie_token.split(":", 2)
    if len(parts) != 3:
        return None
    uid_str, username, sig = parts
    if not uid_str.isdigit():
        return None
    expected_sig = hmac.new(_session_secret(), f"{uid_str}:{username}".encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        return None
    user = _USER_REPO.get_by_id(int(uid_str))
    if not user or not user.get("is_active"):
        return None
    return user


def require_module(request: Request, module_key: str) -> dict:
    """Wymaga zalogowanego użytkownika z uprawnieniem do modułu (401/403)."""
    user = get_current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Wymagane logowanie")
    if user.get("role") != "admin" and module_key not in (user.get("permissions") or []):
        raise HTTPException(status_code=403, detail=f"Brak dostępu do modułu: {module_key}")
    return user


def is_authenticated(request: Request) -> bool:
    """Sprawdza, czy żądanie posiada ważną sesję logowania."""
    expected_login, expected_password = _get_expected_credentials()
    if not expected_login or not expected_password:
        return True
    return get_current_user(request) is not None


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

    _sync_admin()
    user = _USER_REPO.authenticate(payload.login.strip(), payload.password)
    if user is None:
        _record_failed_attempt(ip)
        raise HTTPException(status_code=401, detail="Nieprawidłowy login lub hasło")

    _clear_failed_attempts(ip)
    token = _build_session_token(user["id"], user["username"])
    resp = JSONResponse({"ok": True, "user": user}, headers={"Cache-Control": "no-store"})
    resp.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return resp


@router.get("/api/auth/me")
async def api_me(request: Request) -> JSONResponse:
    """Zwraca profil i uprawnienia aktualnie zalogowanego użytkownika."""
    user = get_current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Brak aktywnej sesji")
    return JSONResponse(user, headers={"Cache-Control": "no-store"})


@router.post("/api/auth/logout")
async def api_logout() -> JSONResponse:
    """Wylogowuje użytkownika i usuwa ciasteczko sesyjne."""
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return resp
