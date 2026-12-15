"""
Cel pliku:
    Wykonywanie w tle zadań wielotematowych (`_run_auto_job`) oraz pojedynczych (`_run_single_job`).

Format danych wejściowych:
    Identyfikator zadania `job_id`, konfiguracja oraz parametry wsadu wideo.

Format danych wyjściowych:
    Zaktualizowany stan `JobState`, wyrenderowane klipy `.mp4` i zdarzenia końcowe SSE.

Klucze używane z `config.json`:
    `gemini_web.*`, `visual.*`, `audio.*`, `composer.*`.
"""

from __future__ import annotations

from engines.visual.notebooklm_engine import NotebookLMVisualEngine

import asyncio
from pathlib import Path
from typing import Any

from engines.gemini_web_bot import GeminiWebBot


class PipelineRunnerMixin:
    """Realizuje wykonanie asynchroniczne zadań automatycznych i pojedynczych."""

    async def _run_auto_job(
        self,
        job_id: str,
        config: dict[str, Any],
        topics: list[str],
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
    ) -> None:
        state = self.jobs[job_id]
        state.status = "running"

        temp_root = self._resolve_dir(config, "temp_dir", "temp")
        output_root = self._resolve_dir(config, "output_dir", "output")
        music_root = self._resolve_dir(config, "music_dir", "music")
        job_dir = temp_root / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        def log_cb(msg: str) -> None:
            self._emit(job_id, log=msg)

        def preview_cb(url: str) -> None:
            self._emit(job_id, preview_image_url=url)

        try:
            bot = GeminiWebBot(config)
            total = len(topics)
            style_instruction = NotebookLMVisualEngine.get_style_prompt(nlm_style)

            if comic_project is not None:
                panels = comic_project.get("panels") or []
                if not panels:
                    raise ValueError("Projekt komiksu nie zawiera wykrytych kadrów.")
                topic = str(comic_project.get("title") or topics[0] or "Komiks edukacyjny")
                comic_source = {
                    "source_kind": "comic",
                    "project_title": topic,
                    "language": "pl",
                    "panels": panels,
                    "voice_cast": comic_voice_cast or comic_project.get("voice_cast") or comic_project.get("default_cast") or {},
                }
                self._emit(
                    job_id,
                    current_topic=topic,
                    stage="Przygotowanie kadrów komiksu",
                    progress=5,
                    log=f"Uruchamiam wielogłosowy pipeline komiksowy ({len(panels)} kadrów) dla: {topic}",
                )
                out_name, _ = await self._render_one_source(
                    job_id=job_id,
                    config=config,
                    source=comic_source,
                    topic_label=topic,
                    topic_idx=1,
                    total_topics=1,
                    job_dir=job_dir,
                    temp_root=temp_root,
                    output_root=output_root,
                    music_root=music_root,
                    user_images=user_images,
                    use_user_images_as_slides=use_user_images_as_slides,
                    subtitle_style=subtitle_style,
                    use_canva_assets=use_canva_assets,
                    spreadsheet_paths=spreadsheet_paths,
                    resume_from_cache=resume_from_cache,
                    slide_transitions=slide_transitions,
                    audio_ducking=audio_ducking,
                    ducking_level_pct=ducking_level_pct,
                    comic_voice_cast=comic_source["voice_cast"],
                )
                state.completed_topics = 1
                state.total_topics = 1
                self._emit(job_id, completed_topics=1, progress=100, log=f"Film komiksowy gotowy: {out_name}")
            elif slide_deck_slides is not None:
                if not slide_deck_slides:
                    raise ValueError("Projekt Slide Deck nie zawiera zaznaczonych slajdów.")
                topic = topics[0]
                source_slides = []
                for idx, raw in enumerate(slide_deck_slides, start=1):
                    notes = str(raw.get("subtitle_text") or raw.get("tts_text") or "").strip()
                    bullets = raw.get("bullets") if isinstance(raw.get("bullets"), list) else [line.strip(" •-\t") for line in notes.splitlines() if line.strip()]
                    source_slides.append({
                        "id": str(raw.get("id") or f"slide_{idx:02d}"), "template": "bullets",
                        "title": str(raw.get("title") or f"Slajd {idx}"), "bullets": bullets[:5],
                        "narration": notes or str(raw.get("title") or f"Slajd {idx}"),
                        "subtitle_text": notes or str(raw.get("title") or f"Slajd {idx}"),
                        "tts_text": str(raw.get("tts_text") or notes or raw.get("title") or f"Slajd {idx}"),
                        "flux_prompt": str(raw.get("flux_prompt") or f"Ilustracja edukacyjna do slajdu: {raw.get('title', '')}. {notes}"),
                    })
                source = {"project_title": topic, "language": "pl", "slides": source_slides}
                self._emit(job_id, current_topic=topic, stage="Renderowanie zaznaczonych slajdów", progress=5,
                           log=f"Renderuję {len(source_slides)} wybranych slajdów z Notebook Managera.")
                out_name, _ = await self._render_one_source(
                    job_id=job_id, config=config, source=source, topic_label=topic, topic_idx=1,
                    total_topics=1, job_dir=job_dir, temp_root=temp_root, output_root=output_root,
                    music_root=music_root, user_images=user_images, use_user_images_as_slides=use_user_images_as_slides,
                    subtitle_style=subtitle_style, use_canva_assets=use_canva_assets,
                    spreadsheet_paths=spreadsheet_paths, resume_from_cache=resume_from_cache,
                    slide_transitions=slide_transitions, audio_ducking=audio_ducking,
                    ducking_level_pct=ducking_level_pct,
                )
                state.completed_topics = 1
                state.total_topics = 1
                self._emit(job_id, completed_topics=1, progress=100, log=f"Slajdy z Notebook Managera wyrenderowano bezpośrednio: {out_name}")
            elif state.visual_engine == "notebooklm":
                for idx, topic in enumerate(topics, start=1):
                    nlm_source: dict[str, Any] = {
                        "topic": topic,
                        "nlm_style": nlm_style,
                        "nlm_brief": (nlm_brief or "").strip(),
                        "nlm_format": nlm_format,
                        "nlm_length": nlm_length,
                        "nlm_language": nlm_language,
                        "source_mode": source_mode,
                        "local_context": local_context,
                    }
                    if notebook_url:
                        nlm_source["notebook_url"] = notebook_url
                    if notebook_title:
                        nlm_source["notebook_title"] = notebook_title

                    if source_mode == "local_sources" and local_context:
                        mode_label = f"Tworzę notatnik wyłącznie z Moich Źródeł ({len(local_context)} zn.) dla: {topic}"
                    elif notebook_url or notebook_title:
                        mode_label = f"Otwieram gotowy notatnik: {notebook_title or notebook_url}"
                    else:
                        mode_label = f"Uruchamiam bezpośrednio NotebookLM Fast Research dla: {topic}"
                    self._emit(
                        job_id,
                        current_topic=topic,
                        stage=f"NotebookLM ({idx}/{total})",
                        progress=max(5, int(((idx - 1) / total) * 100) + 5),
                        log=f"[{idx}/{total}] {mode_label}",
                    )
                    out_name, _ = await self._render_one_source(
                        job_id=job_id,
                        config=config,
                        source=nlm_source,
                        topic_label=topic,
                        topic_idx=idx,
                        total_topics=total,
                        job_dir=job_dir,
                        temp_root=temp_root,
                        output_root=output_root,
                        music_root=music_root,
                        user_images=user_images,
                        use_user_images_as_slides=use_user_images_as_slides,
                        subtitle_style=subtitle_style,
                        use_canva_assets=use_canva_assets,
                        spreadsheet_paths=spreadsheet_paths,
                        resume_from_cache=resume_from_cache,
                        slide_transitions=slide_transitions,
                        audio_ducking=audio_ducking,
                        ducking_level_pct=ducking_level_pct,
                    )
                    self._emit(
                        job_id,
                        completed_topics=idx,
                        progress=int((idx / total) * 100),
                        log=f"[{idx}/{total}] Film gotowy: {out_name}",
                    )
            else:
                self._emit(
                    job_id,
                    stage=f"Otwieranie Gemini Web ({total} tematów)",
                    progress=5,
                    log=(
                        f"Generuję scenariusz wyłącznie z Moich Źródeł ({len(local_context)} zn.)..."
                        if source_mode == "local_sources" and local_context
                        else f"Otwieranie Gemini Web i generowanie scenariuszy dla {total} tematów..."
                    ),
                )
                scenarios = await bot.generate_batch_json(
                    topics,
                    log_cb=log_cb,
                    preview_cb=preview_cb,
                    gemini_model=gemini_model,
                    local_context=local_context if source_mode == "local_sources" else "",
                    style_instruction=style_instruction,
                )
                if not scenarios:
                    raise RuntimeError("Gemini Web nie zwróciło żadnego scenariusza JSON.")

                effective_total = len(scenarios)
                state.total_topics = effective_total
                for idx, scenario in enumerate(scenarios, start=1):
                    topic_label = str(scenario.get("project_title") or (topics[idx - 1] if idx - 1 < len(topics) else f"Temat {idx}"))
                    out_name, _ = await self._render_one_source(
                        job_id=job_id,
                        config=config,
                        source=scenario,
                        topic_label=topic_label,
                        topic_idx=idx,
                        total_topics=effective_total,
                        job_dir=job_dir,
                        temp_root=temp_root,
                        output_root=output_root,
                        music_root=music_root,
                        user_images=user_images,
                        use_user_images_as_slides=use_user_images_as_slides,
                        subtitle_style=subtitle_style,
                        use_canva_assets=use_canva_assets,
                        spreadsheet_paths=spreadsheet_paths,
                        resume_from_cache=resume_from_cache,
                        slide_transitions=slide_transitions,
                        audio_ducking=audio_ducking,
                        ducking_level_pct=ducking_level_pct,
                    )
                    self._emit(
                        job_id,
                        completed_topics=idx,
                        progress=int((idx / effective_total) * 100),
                        log=f"[{idx}/{effective_total}] Film gotowy: {out_name}",
                    )

            state.status = "completed"
            self._emit(
                job_id,
                stage="Ukończono całą kolejkę",
                progress=100,
                log=f"Wszystkie filmy ({state.completed_topics}/{state.total_topics}) zostały wyrenderowane.",
            )
        except Exception as exc:
            state.status = "failed"
            state.error = str(exc)
            self._emit(
                job_id,
                stage="Błąd automatycznego potoku",
                progress=state.progress,
                log=f"BŁĄD: {exc}",
            )

    async def _run_single_job(self, job_id: str, config: dict[str, Any], source: dict[str, Any] | str) -> None:
        state = self.jobs[job_id]
        state.status = "running"

        temp_root = self._resolve_dir(config, "temp_dir", "temp")
        output_root = self._resolve_dir(config, "output_dir", "output")
        music_root = self._resolve_dir(config, "music_dir", "music")
        job_dir = temp_root / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        topic_label = state.current_topic or "Projekt"
        try:
            out_name, _ = await self._render_one_source(
                job_id=job_id,
                config=config,
                source=source,
                topic_label=topic_label,
                topic_idx=1,
                total_topics=1,
                job_dir=job_dir,
                temp_root=temp_root,
                output_root=output_root,
                music_root=music_root,
            )
            state.status = "completed"
            self._emit(
                job_id,
                stage="Gotowe",
                completed_topics=1,
                progress=100,
                log=f"Film gotowy: {out_name}",
            )
        except Exception as exc:
            state.status = "failed"
            state.error = str(exc)
            self._emit(
                job_id,
                stage="Błąd renderowania",
                progress=state.progress,
                log=f"BŁĄD: {exc}",
            )
