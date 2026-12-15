"""
Cel pliku:
    Punkt wejścia ASGI dla runtime Pythona na Vercel (`api/index.py`),
    re-eksportujący główną aplikację FastAPI `app` z `main.py`.

Format danych wejściowych:
    Żądania HTTP kierowane przez `vercel.json` na `/api/*`, `/admin` i `/desk-dash-app/*`.

Format danych wyjściowych:
    Obiekt `app` (FastAPI).

Klucze używane z `config.json`:
    Przekazywane przez `main.py`.
"""

import os

os.environ.setdefault("VERCEL", "1")

from main import app

__all__ = ["app"]
