"""
Cel pliku:
    Klasa `VideoPipelineManager` łącząca launchery, wykonanie zadań, render źródeł i broker SSE.

Format danych wejściowych:
    Katalog bazowy projektu `base_dir` oraz rejestr `EngineRegistry`.

Format danych wyjściowych:
    Instancja orkiestratora gotowa do obsługi routerów FastAPI.

Klucze używane z `config.json`:
    `paths.*`, `gemini_web.*`, `audio.voicestudio.*`, `visual.*`, `composer.*`.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from engines.base import JobState
from engines.engine_registry import EngineRegistry
from pipeline_pkg.helpers import PipelineHelpersMixin
from pipeline_pkg.job_launcher import PipelineLauncherMixin
from pipeline_pkg.job_runner import PipelineRunnerMixin
from pipeline_pkg.source_renderer import PipelineSourceRendererMixin
from pipeline_pkg.sse_broker import PipelineSSEMixin


class VideoPipelineManager(
    PipelineLauncherMixin,
    PipelineSSEMixin,
    PipelineHelpersMixin,
    PipelineSourceRendererMixin,
    PipelineRunnerMixin,
):
    """Zarządza zadaniami renderowania i rozgłasza zdarzenia SSE do klientów."""

    def __init__(self, base_dir: Path, registry: EngineRegistry) -> None:
        self.base_dir = base_dir
        self.registry = registry
        self.jobs: dict[str, JobState] = {}
        self._subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}
        self._tasks: dict[str, asyncio.Task[Any]] = {}
        self._job_params: dict[str, dict[str, Any]] = {}
