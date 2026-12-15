"""
Cel pliku:
    Zarządzanie kolejką subskrybentów SSE, listowaniem oraz anulowaniem zadań potoku wideo.

Format danych wejściowych:
    Identyfikatory zadań `job_id`, zdarzenia słownikowe i stany `JobState`.

Format danych wyjściowych:
    Strumień `AsyncIterator` zdarzeń SSE oraz operacje zarządzania zadaniami.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from datetime import datetime

import asyncio
from typing import Any, AsyncIterator

from engines.base import JobState


class PipelineSSEMixin:
    """Obsługa listy zadań, anulowania oraz rozgłaszania zdarzeń SSE."""

    def list_jobs(self) -> list[JobState]:
        """Zwraca listę zadań od najnowszych."""
        return list(reversed(list(self.jobs.values())))

    def get_job(self, job_id: str) -> JobState | None:
        return self.jobs.get(job_id)

    def cancel_all_running_jobs(self) -> int:
        """Anuluje wszystkie aktywne zadania w tle (używane przez awaryjny Resetuj bota)."""
        cancelled = 0
        for job_id, task in list(self._tasks.items()):
            if not task.done():
                task.cancel()
                cancelled += 1
            state = self.jobs.get(job_id)
            if state and state.status in ("queued", "running"):
                state.status = "failed"
                state.error = "Zatrzymano przez użytkownika (Resetuj bota)."
                self._emit(
                    job_id,
                    stage="Zatrzymano (Resetuj bota)",
                    log="Zatrzymano zadanie przez przycisk awaryjny Resetuj bota.",
                )
        return cancelled

    async def subscribe(self, job_id: str) -> AsyncIterator[dict[str, Any]]:
        """Generator zdarzeń SSE dla danego `job_id`."""
        if job_id not in self.jobs:
            return

        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribers.setdefault(job_id, []).append(queue)
        yield self.jobs[job_id].model_dump()

        try:
            while True:
                if self.jobs[job_id].status in ("completed", "failed") and queue.empty():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield event
                    if event.get("status") in ("completed", "failed"):
                        break
                except asyncio.TimeoutError:
                    yield {"heartbeat": True, "job_id": job_id}
        finally:
            subs = self._subscribers.get(job_id, [])
            if queue in subs:
                subs.remove(queue)

    def _emit(
        self,
        job_id: str,
        *,
        stage: str | None = None,
        progress: int | None = None,
        log: str | None = None,
        current_topic: str | None = None,
        completed_topics: int | None = None,
        preview_image_url: str | None = None,
    ) -> None:
        state = self.jobs[job_id]
        if stage is not None:
            state.stage = stage
        if progress is not None:
            state.progress = max(0, min(100, progress))
        if current_topic is not None:
            state.current_topic = current_topic
        if completed_topics is not None:
            state.completed_topics = completed_topics
        if preview_image_url is not None:
            state.preview_image_url = preview_image_url
        if log is not None:
            timestamp = datetime.now().strftime("%H:%M:%S")
            state.logs.append(f"[{timestamp}] {log}")

        payload = state.model_dump()
        for queue in list(self._subscribers.get(job_id, [])):
            queue.put_nowait(payload)
