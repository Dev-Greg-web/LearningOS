"""
Cel pliku:
    Router FastAPI Panelu Administratora (`/api/admin/users/*`) do zarządzania kontami i uprawnieniami modułów.

Format danych wejściowych:
    `AdminCreateUserPayload`, `AdminUpdateUserPayload`.

Format danych wyjściowych:
    Listy i obiekty użytkowników (bez `password_hash`) w formacie JSON.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from database import UserRepository
from routers.auth import get_current_user

router = APIRouter()
_USER_REPO = UserRepository()


class AdminCreateUserPayload(BaseModel):
    username: str
    password: str
    role: str = "user"
    permissions: list[str] = Field(default_factory=list)


class AdminUpdateUserPayload(BaseModel):
    role: str | None = None
    permissions: list[str] | None = None
    is_active: bool | None = None
    password: str | None = None


def _require_admin(request: Request) -> dict[str, Any]:
    user = get_current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Wymagane logowanie")
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Wymagane uprawnienia administratora")
    return user


@router.get("/api/admin/users")
async def api_admin_list_users(request: Request) -> dict[str, Any]:
    _require_admin(request)
    return {"users": _USER_REPO.list_users()}


@router.post("/api/admin/users")
async def api_admin_create_user(payload: AdminCreateUserPayload, request: Request) -> dict[str, Any]:
    _require_admin(request)
    if not payload.username.strip() or not payload.password:
        raise HTTPException(status_code=400, detail="Login i hasło są wymagane")
    try:
        user = _USER_REPO.create_user(
            username=payload.username,
            password=payload.password,
            role=payload.role,
            permissions=payload.permissions,
        )
        return {"ok": True, "user": user}
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Użytkownik o takim loginie już istnieje")


@router.patch("/api/admin/users/{user_id}")
async def api_admin_update_user(user_id: int, payload: AdminUpdateUserPayload, request: Request) -> dict[str, Any]:
    _require_admin(request)
    updated = _USER_REPO.update_user(
        user_id=user_id,
        role=payload.role,
        permissions=payload.permissions,
        is_active=payload.is_active,
        password=payload.password,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono użytkownika")
    return {"ok": True, "user": updated}


@router.delete("/api/admin/users/{user_id}")
async def api_admin_delete_user(user_id: int, request: Request) -> dict[str, Any]:
    _require_admin(request)
    if user_id == 1:
        raise HTTPException(status_code=400, detail="Nie można usunąć głównego konta administratora")
    deleted = _USER_REPO.delete_user(user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Nie znaleziono użytkownika")
    return {"ok": True}
