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
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, Field

from database import UserRepository
from database.audit_log import AuditLogRepository
from routers import dependencies as deps
from routers.auth import get_current_user

router = APIRouter()
_USER_REPO = UserRepository()
_AUDIT_REPO = AuditLogRepository()


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return fwd or (request.client.host if request.client else "unknown")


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


class AdminResetPasswordPayload(BaseModel):
    password: str


def _require_admin(request: Request) -> dict[str, Any]:
    user = get_current_user(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Wymagane logowanie")
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Wymagane uprawnienia administratora")
    return user


@router.get("/admin", include_in_schema=False)
async def serve_admin_console(request: Request) -> Response:
    """Dedykowany Panel Super Administratora (/admin) z twardą ochroną roli."""
    user = get_current_user(request)
    if user is None:
        return RedirectResponse(url="/login", status_code=302)
    if user.get("role") != "admin":
        return RedirectResponse(url="/", status_code=302)
    tpl = deps.resolve_dep("TEMPLATES")
    if tpl is None:
        from fastapi.templating import Jinja2Templates
        tpl = Jinja2Templates(directory=str(deps.resolve_dep("BASE_DIR") / "templates"))
    return tpl.TemplateResponse(request, "admin.html", {"admin_user": user})


@router.get("/api/admin/overview")
async def api_admin_overview(request: Request) -> dict[str, Any]:
    _require_admin(request)
    return {"ok": True, "overview": _USER_REPO.get_overview_stats()}


@router.get("/api/admin/logs")
async def api_admin_logs(request: Request) -> dict[str, Any]:
    _require_admin(request)
    return {"ok": True, "logs": _AUDIT_REPO.list_logs(limit=30)}


@router.get("/api/admin/users")
async def api_admin_list_users(request: Request) -> dict[str, Any]:
    _require_admin(request)
    return {"users": _USER_REPO.list_users_with_stats()}


@router.post("/api/admin/users")
async def api_admin_create_user(payload: AdminCreateUserPayload, request: Request) -> dict[str, Any]:
    admin = _require_admin(request)
    if not payload.username.strip() or not payload.password:
        raise HTTPException(status_code=400, detail="Login i hasło są wymagane")
    try:
        user = _USER_REPO.create_user(
            username=payload.username,
            password=payload.password,
            role=payload.role,
            permissions=payload.permissions,
        )
        _AUDIT_REPO.log_event(
            "user_created",
            actor=admin["username"],
            target=user["username"],
            ip_address=_client_ip(request),
            details=f"Rola: {user['role']}, moduły: {len(user['permissions'])}",
            status="success",
        )
        return {"ok": True, "user": user}
    except Exception as exc:
        if "unique" in str(exc).lower() or isinstance(exc, sqlite3.IntegrityError):
            raise HTTPException(status_code=409, detail="Użytkownik o takim loginie już istnieje")
        raise


@router.patch("/api/admin/users/{user_id}")
async def api_admin_update_user(user_id: int, payload: AdminUpdateUserPayload, request: Request) -> dict[str, Any]:
    admin = _require_admin(request)
    updated = _USER_REPO.update_user(
        user_id=user_id,
        role=payload.role,
        permissions=payload.permissions,
        is_active=payload.is_active,
        password=payload.password,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono użytkownika")
    _AUDIT_REPO.log_event(
        "user_updated",
        actor=admin["username"],
        target=updated["username"],
        ip_address=_client_ip(request),
        details=f"Rola: {updated['role']}, aktywny: {updated['is_active']}",
        status="info",
    )
    return {"ok": True, "user": updated}


@router.post("/api/admin/users/{user_id}/reset-password")
async def api_admin_reset_password(user_id: int, payload: AdminResetPasswordPayload, request: Request) -> dict[str, Any]:
    admin = _require_admin(request)
    if not payload.password or len(payload.password) < 4:
        raise HTTPException(status_code=400, detail="Hasło musi mieć co najmniej 4 znaki")
    updated = _USER_REPO.update_user(user_id=user_id, password=payload.password)
    if updated is None:
        raise HTTPException(status_code=404, detail="Nie znaleziono użytkownika")
    _AUDIT_REPO.log_event(
        "password_reset",
        actor=admin["username"],
        target=updated["username"],
        ip_address=_client_ip(request),
        details="Administrator zresetował hasło",
        status="warning",
    )
    return {"ok": True}


@router.delete("/api/admin/users/{user_id}")
async def api_admin_delete_user(user_id: int, request: Request, cleanup: bool = False) -> dict[str, Any]:
    admin = _require_admin(request)
    if user_id == 1:
        raise HTTPException(status_code=400, detail="Nie można usunąć głównego konta administratora")
    if user_id == admin.get("id"):
        raise HTTPException(status_code=400, detail="Nie można usunąć aktualnie zalogowanego administratora")
    target_user = _USER_REPO.get_by_id(user_id)
    deleted = _USER_REPO.delete_user(user_id, cleanup_data=cleanup)
    if not deleted:
        raise HTTPException(status_code=404, detail="Nie znaleziono użytkownika")
    _AUDIT_REPO.log_event(
        "user_deleted",
        actor=admin["username"],
        target=target_user["username"] if target_user else str(user_id),
        ip_address=_client_ip(request),
        details="Z czyszczeniem danych" if cleanup else "Bez usuwania danych",
        status="danger",
    )
    return {"ok": True}
