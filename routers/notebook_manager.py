"""Cel pliku:
    Fasada tras Notebook Managera.

Format danych wejściowych:
    Żądania API Notebook Managera.

Format danych wyjściowych:
    Odpowiedzi API.

Klucze używane z `config.json`:
    Brak.
"""

from fastapi import APIRouter
from routers.notebook_manager_base import *
from routers.notebook_manager_base import _nm_user, _enqueue_cloud_job
from routers.notebook_manager_studio import *
from routers.notebook_manager_base import router as base_router
from routers.notebook_manager_studio import router as extra_router

router = APIRouter()
router.include_router(base_router)
router.include_router(extra_router)
