"""
Cel pliku:
    Lekki worker w tle na laptopie (uruchamiany razem z `python main.py`),
    który co 3 sekundy raportuje status usług lokalnych do Neon.tech,
    synchronizuje ciasteczka sesji Google oraz odbiera oczekujące zadania z `remote_jobs`.

Format danych wejściowych:
    Zadania z tabeli `remote_jobs` oraz lokalne usługi (`VoiceStudio`, `GPU NVENC`, `ComfyUI`, `chrome_nlm_profile`).

Format danych wyjściowych:
    Aktualizacje statusów w `cloud_kv` oraz `remote_jobs` w bazie danych.

Klucze używane z `config.json`:
    `visual.notebooklm.profile_dir`.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any

from config_loader import IS_VERCEL, resolve_project_path
from database import CloudRepository

_REPO = CloudRepository()
_WORKER_TASK: asyncio.Task | None = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _sync_google_cookies_if_present() -> int:
    """Eksportuje ciasteczka sesji Google z `chrome_nlm_profile` (jeśli plik Cookies istnieje) do Neon.tech."""
    profile_dir = resolve_project_path("chrome_nlm_profile")
    cookies_export = profile_dir / "nlm_cookies_export.json"
    if cookies_export.is_file():
        try:
            data = json.loads(cookies_export.read_text(encoding="utf-8"))
            if isinstance(data, list) and data:
                _REPO.save_google_cookies(data)
                return len(data)
        except Exception:
            pass
    return 0


async def _dispatch_job(job_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Wykonuje zadanie z kolejki Neon.tech na lokalnych silnikach PC."""
    from routers import dependencies as deps
    from config_loader import load_config

    cfg = load_config(deps.resolve_dep("BASE_DIR") / "config.json")
    nm_service = deps.resolve_dep("NOTEBOOK_MANAGER_SERVICE")

    if job_type == "nlm_list":
        engine = deps.resolve_dep("REGISTRY").get_visual_engine("notebooklm", cfg)
        notebooks = await engine.list_user_notebooks()
        _REPO.set_kv("notebooks_cache", {"notebooks": notebooks, "updated_at": _now_iso()})
        return {"notebooks": notebooks}
    if job_type == "nlm_create_topic":
        res = await nm_service.create_from_topic(str(payload.get("topic") or ""))
        return {"workspace": res}
    if job_type == "nlm_create_sources":
        res = await nm_service.create_from_sources(payload.get("sources") or [], title=payload.get("title"))
        return {"workspace": res}
    if job_type == "nlm_open":
        res = await nm_service.open_notebook(str(payload.get("notebook_url") or ""), title=payload.get("title"))
        return {"workspace": res}
    if job_type == "nlm_chat":
        res = await nm_service.chat(
            str(payload.get("notebook_url") or ""),
            str(payload.get("prompt") or ""),
            mode_chip=payload.get("mode_chip"),
        )
        return {"chat": res}
    if job_type == "nlm_artifact":
        res = await nm_service.generate_studio_artifact(
            str(payload.get("notebook_url") or ""),
            str(payload.get("artifact_type") or ""),
            mode=str(payload.get("mode") or "notebooklm"),
            options=payload.get("options") or {},
        )
        return {"artifact": res}
    if job_type == "video_render":
        pipeline = deps.resolve_dep("PIPELINE")
        job_id = pipeline.create_auto_job(**(payload.get("job_kwargs") or {}))
        return {"local_job_id": job_id, "handled_by": "pc_worker", "finished_at": _now_iso()}

    return {"handled_by": "pc_worker", "job_type": job_type, "finished_at": _now_iso()}


async def _process_pending_jobs() -> None:
    jobs = _REPO.list_remote_jobs(status="queued", limit=5)
    for job in jobs:
        job_id = job["id"]
        _REPO.update_remote_job(job_id, "running")
        try:
            payload = job.get("payload") if isinstance(job.get("payload"), dict) else {}
            result = await _dispatch_job(str(job.get("job_type") or ""), payload)
            _REPO.update_remote_job(job_id, "completed", result=result)
        except Exception as exc:
            _REPO.update_remote_job(job_id, "failed", error_text=str(exc))


async def _worker_loop() -> None:
    while True:
        try:
            await _sync_google_cookies_if_present()
            _REPO.set_kv(
                "pc_worker_status",
                {
                    "online": True,
                    "last_seen": _now_iso(),
                    "services": {
                        "voicestudio": "local",
                        "nvenc": "local",
                        "comfyui": "local",
                        "gemini_web": "local",
                    },
                },
            )
            await _process_pending_jobs()
        except Exception:
            pass
        await asyncio.sleep(3)


def start_pc_worker() -> None:
    """Uruchamia pętlę workera PC wyłącznie lokalnie (nigdy na Vercel) przy włączonym Postgresie."""
    global _WORKER_TASK
    from database.pg_adapter import is_postgres_enabled

    if IS_VERCEL or not is_postgres_enabled():
        return
    if _WORKER_TASK is None or _WORKER_TASK.done():
        _WORKER_TASK = asyncio.create_task(_worker_loop())
