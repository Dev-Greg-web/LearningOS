"""
Cel pliku:
    Router FastAPI dla hybrydowej kolejki zadań `remote_jobs` oraz statusu workera PC
    (`/api/remote-jobs/*`, `/api/worker/status`).

Format danych wejściowych:
    Żądania HTTP z UI mobilnego/chmurowego (typ zadania i payload JSON).

Format danych wyjściowych:
    Odpowiedzi JSON z listą zadań w kolejce, statusem PC oraz statusem sesji Google.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from config_loader import IS_VERCEL
from database import CloudRepository
from engines.visual.notebooklm.cloud_client import NotebookLMCloudClient
from routers.auth import get_current_user

router = APIRouter(prefix="/api/remote-jobs", tags=["remote-jobs"])
_REPO = CloudRepository()


class EnqueueJobPayload(BaseModel):
    job_type: str
    payload: dict[str, Any] = {}


@router.get("")
async def list_remote_jobs(status: str | None = None) -> dict:
    return {"jobs": _REPO.list_remote_jobs(status=status, limit=30)}


@router.post("/enqueue")
async def enqueue_remote_job(body: EnqueueJobPayload, request: Request) -> dict:
    user = get_current_user(request)
    user_id = int(user["id"]) if user and "id" in user else 1
    job = _REPO.enqueue_remote_job(body.job_type, body.payload, user_id=user_id)
    return {
        "job": job,
        "message": "Zapisano w kolejce dla laptopa — wykona się automatycznie po uruchomieniu PC",
    }


@router.get("/worker-status")
async def get_worker_status() -> dict:
    worker = _REPO.get_kv("pc_worker_status", {"online": False})
    cloud_client = NotebookLMCloudClient(_REPO)
    return {
        "is_vercel": IS_VERCEL,
        "pc_worker": worker,
        "google_cloud_session": cloud_client.has_session(),
    }


@router.get("/{job_id}")
async def get_remote_job(job_id: int) -> dict:
    for job in _REPO.list_remote_jobs(limit=100):
        if job.get("id") == job_id:
            return {"job": job}
    return {"job": None}
