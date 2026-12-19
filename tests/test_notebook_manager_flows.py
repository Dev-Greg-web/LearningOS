"""Cel pliku:
    Regresja przepływów Studio i kontraktów Notebook Managera.

Format danych wejściowych:
    Tymczasowy katalog pytest i przykładowy stan notatnika.

Format danych wyjściowych:
    Wyniki testów pytest.

Klucze używane z `config.json`:
    Brak.
"""

import asyncio

import pytest

from engines.learning_os.notebook_manager.service import NotebookManagerService
from routers.notebook_manager import router as manager_router
from routers.notebook_manager_artifacts import router as artifacts_router


@pytest.mark.parametrize("kind", [
    "audio_overview", "video_overview", "report", "quiz", "slide_deck",
    "mind_map", "flashcards", "infographic", "timeline", "cause_effect",
])
def test_custom_studio_creates_typed_artifact(tmp_path, kind):
    service = NotebookManagerService(tmp_path)
    task = service.start_studio_generation("sample", kind, mode="custom")
    assert task["status"] == "completed"
    artifact = task["state"]["artifacts"][0]
    assert artifact["artifact_type"] == kind
    assert artifact["payload"]
    assert service.load_cache("sample")["artifacts"][0]["id"] == artifact["id"]


def test_missing_generated_media_is_reported(tmp_path, monkeypatch):
    service = NotebookManagerService(tmp_path)
    task = service.start_studio_generation("sample", "video_overview", mode="custom")

    async def missing_media(*args):
        return task["state"]

    monkeypatch.setattr(service, "ensure_custom_media", missing_media)
    with pytest.raises(RuntimeError, match="MP4"):
        asyncio.run(service.ensure_nm_playable_media("sample", task["state"]["artifacts"][0]["id"], "video_overview"))


def test_synthesis_error_is_visible(tmp_path, monkeypatch):
    from engines.learning_os.notebook_manager import custom_media

    class FailedVoice:
        def __init__(self, config):
            pass

        async def synthesize(self, **kwargs):
            raise RuntimeError("Silnik niedostępny")

    monkeypatch.setattr(custom_media, "VoiceStudioAudioEngine", FailedVoice)
    service = NotebookManagerService(tmp_path)
    task = service.start_studio_generation("sample", "audio_overview", mode="custom")
    with pytest.raises(RuntimeError, match="Silnik niedostępny"):
        asyncio.run(service.ensure_nm_playable_media("sample", task["state"]["artifacts"][0]["id"], "audio_overview"))


def test_worker_media_is_not_presented_as_server_file(monkeypatch):
    import json
    from routers import notebook_manager_studio as studio

    class Jobs:
        def list_remote_jobs(self, limit):
            state = {"artifacts": [{"source_origin": "NotebookLM", "media_url": "/api/notebook-manager/media/a.mp4"}]}
            return [{"id": "job", "user_id": 1, "job_type": "nlm_artifact", "status": "completed",
                     "result_json": json.dumps({"artifact": {"state": state}})}]

    monkeypatch.setattr(studio, "_nm_user", lambda request: {"id": 1})
    monkeypatch.setattr(studio, "CloudRepository", Jobs)
    result = asyncio.run(studio.api_notebook_manager_remote_task(None, "job"))
    artifact = result["result"]["artifact"]["state"]["artifacts"][0]
    assert artifact["media_url"] is None
    assert artifact["status"] == "Dostępny w NLM"


def test_notebook_manager_routes_remain_available():
    from fastapi import FastAPI

    app = FastAPI()
    app.include_router(manager_router)
    app.include_router(artifacts_router)
    paths = app.openapi()["paths"]
    for path in (
        "/api/notebook-manager/studio/generate",
        "/api/notebook-manager/studio/tasks/{task_id}",
        "/api/notebook-manager/chat",
        "/api/notebook-manager/media/{filename}",
        "/api/notebook-manager/artifacts/update-slides",
        "/api/notebook-manager/remote-tasks/{job_id}",
    ):
        assert path in paths
