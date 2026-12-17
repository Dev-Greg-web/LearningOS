"""
Cel pliku:
    Testy logowania, dostępu do modułów i widoku uwierzytelniania aplikacji.

Format danych wejściowych:
    Żądania HTTP FastAPI oraz stan prób logowania.

Format danych wyjściowych:
    Asercje pytest dla kodów odpowiedzi, przekierowań i bezpiecznego HTML.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import os
from fastapi.testclient import TestClient

from main import app
from routers import auth as auth_router


def test_login_panel_and_auth_flow() -> None:
    auth_router._LOGIN_ATTEMPTS.clear()
    client = TestClient(app)

    # Niezalogowany użytkownik na / jest przekierowywany na /login
    res_root = client.get("/", follow_redirects=False)
    assert res_root.status_code == 302
    assert res_root.headers["location"] == "/login"

    # Strona /login nie może zawierać loginu ani hasła w HTML/placeholderach
    res_login_page = client.get("/login")
    assert res_login_page.status_code == 200
    expected_login = os.getenv("APP_LOGIN", "")
    expected_password = os.getenv("APP_PASSWORD", "")
    assert expected_login and expected_password
    assert expected_login not in res_login_page.text
    assert expected_password not in res_login_page.text
    assert 'id="toggle-password-btn"' in res_login_page.text
    assert res_login_page.headers.get("x-content-type-options") == "nosniff"
    assert res_login_page.headers.get("x-frame-options") == "DENY"

    # Błędne dane -> 401
    bad_res = client.post("/api/auth/login", json={"login": "wrong", "password": "wrong"})
    assert bad_res.status_code == 401

    # Poprawne dane z .env -> 200 + dostęp do /
    ok_res = client.post(
        "/api/auth/login",
        json={"login": expected_login, "password": expected_password},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["ok"] is True

    res_root_auth = client.get("/", follow_redirects=False)
    assert res_root_auth.status_code == 200

    # Wylogowanie -> ponowne przekierowanie na /login
    logout_res = client.post("/api/auth/logout")
    assert logout_res.status_code == 200
    res_root_after = client.get("/", follow_redirects=False)
    assert res_root_after.status_code == 302
    assert res_root_after.headers["location"] == "/login"


def test_login_rate_limiting() -> None:
    auth_router._LOGIN_ATTEMPTS.clear()
    client = TestClient(app)

    for _ in range(auth_router.RATE_LIMIT_MAX_ATTEMPTS):
        res = client.post("/api/auth/login", json={"login": "bad", "password": "bad"})
        assert res.status_code == 401

    blocked = client.post("/api/auth/login", json={"login": "bad", "password": "bad"})
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
