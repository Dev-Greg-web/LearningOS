"""
Cel pliku:
    Tworzenie i wznawianie zadań automatycznych (`create_auto_job`) oraz bezpośrednich (`create_job`).

Format danych wejściowych:
    Lista tematów, dane wejściowe, wybrane silniki oraz parametry napisów/przejść.

Format danych wyjściowych:
    Utworzone i zakolejkowane obiekty `JobState`.

Klucze używane z `config.json`:
    `visual.*`, `audio.*`, `composer.*`.
"""

from __future__ import annotations

import copy
from datetime import datetime

import asyncio
import uuid
from typing import Any

from engines.base import JobState


class PipelineLauncherMixin:
    """Tworzenie i uruchamianie zadań potoku AI Video Factory."""

    def create_auto_job(
        self,
        config: dict[str, Any],
        topics: list[str],
        visual_engine_id: str,
        audio_engine_id: str = "voicestudio",
        aspect_ratio: str = "16:9",
        burn_subtitles: bool = True,
        music_track: str | None = None,
        voicestudio_override: dict[str, Any] | None = None,
        gemini_model: str = "Domyślny",
        notebook_url: str | None = None,
        notebook_title: str | None = None,
        nlm_style: str = "casino_emerald_gold",
        nlm_brief: str | None = None,
        nlm_format: str = "Presenter Slides",
        nlm_length: str = "Default",
        nlm_language: str = "polski",
        source_mode: str = "auto_research",
        local_context: str = "",
        user_images: list[str] | None = None,
        use_user_images_as_slides: bool = False,
        subtitle_style: dict[str, Any] | None = None,
        use_canva_assets: bool = False,
        spreadsheet_paths: list[str] | None = None,
        resume_from_cache: bool = True,
        slide_transitions: dict[str, Any] | None = None,
        slide_deck_slides: list[dict[str, Any]] | None = None,
        audio_ducking: bool = True,
        ducking_level_pct: int = 20,
        comic_project: dict[str, Any] | None = None,
        comic_voice_cast: dict[str, str] | None = None,
    ) -> JobState:
        """Uruchamia w 100% automatyczny potok od listy tematów do gotowych filmów MP4."""
        clean_topics = [t.strip() for t in topics if t and t.strip()]
        if not clean_topics and comic_project:
            clean_topics = [str(comic_project.get("title") or "Komiks edukacyjny")]
        if not clean_topics:
            raise ValueError("Podaj co najmniej jeden temat filmu.")

        job_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
        self._job_params[job_id] = {
            "config": copy.deepcopy(config),
            "topics": list(clean_topics),
            "visual_engine_id": visual_engine_id,
            "audio_engine_id": audio_engine_id,
            "aspect_ratio": aspect_ratio,
            "burn_subtitles": burn_subtitles,
            "music_track": music_track,
            "voicestudio_override": copy.deepcopy(voicestudio_override),
            "gemini_model": gemini_model,
            "notebook_url": notebook_url,
            "notebook_title": notebook_title,
            "nlm_style": nlm_style,
            "nlm_brief": nlm_brief,
            "nlm_format": nlm_format,
            "nlm_length": nlm_length,
            "nlm_language": nlm_language,
            "source_mode": source_mode,
            "local_context": local_context,
            "user_images": list(user_images or []),
            "use_user_images_as_slides": use_user_images_as_slides,
            "subtitle_style": copy.deepcopy(subtitle_style),
            "use_canva_assets": use_canva_assets,
            "spreadsheet_paths": list(spreadsheet_paths or []),
            "resume_from_cache": True,
            "slide_transitions": copy.deepcopy(slide_transitions),
            "slide_deck_slides": copy.deepcopy(slide_deck_slides),
            "audio_ducking": audio_ducking,
            "ducking_level_pct": ducking_level_pct,
            "comic_project": copy.deepcopy(comic_project),
            "comic_voice_cast": copy.deepcopy(comic_voice_cast),
        }
        state = JobState(
            job_id=job_id,
            status="queued",
            stage="W kolejce",
            progress=0,
            visual_engine=visual_engine_id,
            audio_engine=audio_engine_id,
            aspect_ratio="9:16" if aspect_ratio == "9:16" else "16:9",
            burn_subtitles=burn_subtitles,
            music_track=music_track or None,
            topics=clean_topics,
            current_topic=clean_topics[0],
            completed_topics=0,
            total_topics=len(clean_topics),
        )
        self.jobs[job_id] = state
        self._subscribers[job_id] = []

        runtime_cfg = self._apply_voicestudio_override(config, voicestudio_override)
        task = asyncio.create_task(
            self._run_auto_job(
                job_id,
                runtime_cfg,
                clean_topics,
                gemini_model,
                notebook_url=notebook_url,
                notebook_title=notebook_title,
                nlm_style=nlm_style,
                nlm_brief=nlm_brief,
                nlm_format=nlm_format,
                nlm_length=nlm_length,
                nlm_language=nlm_language,
                source_mode=source_mode,
                local_context=local_context,
                user_images=list(user_images or []),
                use_user_images_as_slides=use_user_images_as_slides,
                subtitle_style=subtitle_style,
                use_canva_assets=use_canva_assets,
                spreadsheet_paths=list(spreadsheet_paths or []),
                resume_from_cache=resume_from_cache,
                slide_transitions=slide_transitions,
                slide_deck_slides=slide_deck_slides,
                audio_ducking=audio_ducking,
                ducking_level_pct=ducking_level_pct,
                comic_project=comic_project,
                comic_voice_cast=comic_voice_cast,
            )
        )
        self._tasks[job_id] = task
        return state

    def resume_job(self, job_id: str) -> JobState:
        """Wznawia przerwane zadanie z zachowaniem jego parametrów i aktywnym cache checkpointów."""
        params = self._job_params.get(job_id)
        if not params:
            raise KeyError(f"Nie znaleziono zapisanych parametrów zadania '{job_id}'.")
        resumed_kwargs = copy.deepcopy(params)
        resumed_kwargs["resume_from_cache"] = True
        return self.create_auto_job(**resumed_kwargs)

    def create_job(
        self,
        config: dict[str, Any],
        visual_engine_id: str,
        audio_engine_id: str,
        source: dict[str, Any] | str,
        aspect_ratio: str = "16:9",
        burn_subtitles: bool = True,
        music_track: str | None = None,
        voicestudio_override: dict[str, Any] | None = None,
    ) -> JobState:
        """Tworzy pojedyncze zadanie renderowania z gotowego wsadu JSON lub URL."""
        job_id = datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
        title = source.get("project_title", "Projekt") if isinstance(source, dict) else str(source)
        state = JobState(
            job_id=job_id,
            status="queued",
            stage="W kolejce",
            progress=0,
            visual_engine=visual_engine_id,
            audio_engine=audio_engine_id,
            aspect_ratio="9:16" if aspect_ratio == "9:16" else "16:9",
            burn_subtitles=burn_subtitles,
            music_track=music_track or None,
            topics=[title],
            current_topic=title,
            completed_topics=0,
            total_topics=1,
        )
        self.jobs[job_id] = state
        self._subscribers[job_id] = []

        runtime_cfg = self._apply_voicestudio_override(config, voicestudio_override)
        task = asyncio.create_task(self._run_single_job(job_id, runtime_cfg, source))
        self._tasks[job_id] = task
        return state
