"""Punkt wejścia ASGI dla runtime Pythona na Vercel (`api/index.py`)."""

import os
import sys
from pathlib import Path

ROOT = str(Path(__file__).parent.parent)
if ROOT not in sys.path:
    sys.path.append(ROOT)

os.environ.setdefault("VERCEL", "1")

from main import app

__all__ = ["app"]
