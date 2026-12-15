"""Punkt wejścia ASGI dla runtime Pythona na Vercel (`api/index.py`)."""

import os

os.environ.setdefault("VERCEL", "1")

from main import app

__all__ = ["app"]
