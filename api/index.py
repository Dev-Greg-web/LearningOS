import os
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parent.parent)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault("VERCEL", "1")

from fastapi import Request  # noqa: E402
from fastapi.responses import HTMLResponse, RedirectResponse  # noqa: E402
from main import app  # noqa: E402

existing_paths = {getattr(r, "path", None) for r in app.routes}

if "/api/auth/login" not in existing_paths:
    from routers import auth
    app.include_router(auth.router)
    existing_paths = {getattr(r, "path", None) for r in app.routes}

if "/login" not in existing_paths:
    from routers.dependencies import templates

    @app.get("/login", response_class=HTMLResponse)
    async def vercel_login_page(request: Request):
        if getattr(request.state, "user", None):
            return RedirectResponse(url="/", status_code=302)
        return templates.TemplateResponse("login.html", {"request": request, "error": None})

if "/" not in existing_paths:
    from routers.dependencies import templates

    @app.get("/", response_class=HTMLResponse)
    async def vercel_root_page(request: Request):
        user = getattr(request.state, "user", None)
        if not user:
            return RedirectResponse(url="/login", status_code=302)
        return templates.TemplateResponse("index.html", {"request": request, "current_user": user})

__all__ = ["app"]