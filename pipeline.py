"""
Cel pliku:
    Orkiestrator zadań renderowania (`VideoPipelineManager`) zarządzający kolejką
    zadań w tle, transmisją logów i postępu przez SSE oraz dwoma trybami potoku:
    w 100% automatycznym z listy tematów (`create_auto_job` -> `GeminiWebBot` ->
    silnik wizualny -> VoiceStudio -> FFmpeg) oraz bezpośrednim (`create_job`).

Format danych wejściowych:
    - Konfiguracja `config.json`, `EngineRegistry`, lista tematów (`list[str]`) lub
      gotowy wsad `batch.json` / URL, parametry wideo (`aspect_ratio`, napisy SRT,
      muzyka, nadpisania VoiceStudio).

Format danych wyjściowych:
    - Obiekty `JobState` z postępem całości (`completed_topics / total_topics`),
      adresem podglądu na żywo `preview_image_url`, logami oraz plikami `.mp4`.

Klucze używane z `config.json`:
    - `paths.output_dir`, `paths.temp_dir`, `paths.music_dir`
    - `gemini_web.*`, `audio.voicestudio.*`, `visual.*`, `composer.*`
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, AsyncIterator, Callable

from engines.audio.voicestudio_engine import VoiceStudioAudioEngine
from engines.base import AudioAsset, JobState, VisualAsset, resolve_dimensions
from engines.canva import CanvaAutofillService, CanvaClient, extract_chart_data_for_canva
from engines.composer import FFmpegComposer
from engines.engine_registry import EngineRegistry
from engines.gemini_web_bot import GeminiWebBot
from engines.visual.notebooklm_engine import NotebookLMVisualEngine


class VideoPipelineManager:
    """Zarządza zadaniami renderowania i rozgłasza zdarzenia SSE do klientów."""

    def __init__(self, base_dir: Path, registry: EngineRegistry) -> None:
        self.base_dir = base_dir
        self.registry = registry
        self.jobs: dict[str, JobState] = {}
        self._subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}
        self._tasks: dict[str, asyncio.Task[Any]] = {}
        self._job_params: dict[str, dict[str, Any]] = {}

    @staticmethod
    def _apply_voicestudio_override(
        config: dict[str, Any],
        voicestudio_override: dict[str, Any] | None,
    ) -> dict[str, Any]:
        runtime_cfg = copy.deepcopy(config)
        if voicestudio_override:
            vs_cfg = runtime_cfg.setdefault("audio", {}).setdefault("voicestudio", {})
            for key in ("mode", "voice", "speed", "api_url"):
                val = voicestudio_override.get(key)
                if val is not None and val != "":
                    vs_cfg[key] = float(val) if key == "speed" else val
        return runtime_cfg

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
    ) -> JobState:
        """Uruchamia w 100% automatyczny potok od listy tematów do gotowych filmów MP4."""
        clean_topics = [t.strip() for t in topics if t and t.strip()]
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

    def _resolve_dir(self, config: dict[str, Any], key: str, default: str) -> Path:
        raw = config.get("paths", {}).get(key, default)
        path = Path(raw)
        if not path.is_absolute():
            path = self.base_dir / path
        path.mkdir(parents=True, exist_ok=True)
        return path

    @staticmethod
    def _slugify(value: str) -> str:
        clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip()).strip("_")
        return (clean[:40] or "video").lower()

    def _to_temp_url(self, file_path: Path, temp_root: Path) -> str | None:
        try:
            rel = file_path.resolve().relative_to(temp_root.resolve())
            return "/temp/" + rel.as_posix()
        except Exception:
            return None

    @staticmethod
    def _apply_user_broll_images(
        visuals: list[VisualAsset],
        user_images: list[str],
        output_dir: Path,
        aspect_ratio: str,
        log_cb: Callable[[str], None] | None = None,
    ) -> list[VisualAsset]:
        """Podmienia wybrane slajdy na zdjęcia użytkownika (dopasowane do formatu 16:9 / 9:16)."""
        valid_imgs = [Path(p) for p in user_images if p and Path(p).exists()]
        if not valid_imgs or not visuals:
            return visuals
        try:
            from PIL import Image, ImageOps
        except ImportError:
            return visuals

        width, height = resolve_dimensions(aspect_ratio)
        broll_dir = output_dir / "user_broll"
        broll_dir.mkdir(parents=True, exist_ok=True)
        for idx, asset in enumerate(visuals):
            src_img = valid_imgs[idx % len(valid_imgs)]
            out_png = broll_dir / f"broll_{idx + 1:03d}.png"
            try:
                with Image.open(str(src_img)) as im:
                    fitted = ImageOps.fit(im.convert("RGB"), (width, height), method=Image.Resampling.LANCZOS)
                    fitted.save(str(out_png), format="PNG")
                asset.image_path = str(out_png)
                asset.width = width
                asset.height = height
            except Exception:
                pass
        if log_cb:
            log_cb(f"[Moje źródła] Wstawiono zdjęcia użytkownika ({len(valid_imgs)} plików) jako slajdy/B-roll w wideo.")
        return visuals

    async def _render_one_source(
        self,
        job_id: str,
        config: dict[str, Any],
        source: dict[str, Any] | str,
        topic_label: str,
        topic_idx: int,
        total_topics: int,
        job_dir: Path,
        temp_root: Path,
        output_root: Path,
        music_root: Path,
        user_images: list[str] | None = None,
        use_user_images_as_slides: bool = False,
        subtitle_style: dict[str, Any] | None = None,
        use_canva_assets: bool = False,
        spreadsheet_paths: list[str] | None = None,
        resume_from_cache: bool = True,
        slide_transitions: dict[str, Any] | None = None,
        audio_ducking: bool = True,
        ducking_level_pct: int = 20,
    ) -> tuple[str, str]:
        state = self.jobs[job_id]
        aspect_tag = "shorts" if state.aspect_ratio == "9:16" else "16x9"
        safe_slug = self._slugify(topic_label)
        if resume_from_cache:
            cache_digest = hashlib.sha1(
                f"{topic_label}|{state.visual_engine}|{state.aspect_ratio}".encode("utf-8")
            ).hexdigest()[:8]
            sub_dir = temp_root / "resume_cache" / f"{safe_slug}_{aspect_tag}_{cache_digest}"
        else:
            sub_dir = job_dir / f"topic_{topic_idx:03d}"
        visuals_dir = sub_dir / "visuals"
        audio_dir = sub_dir / "audio"
        sub_dir.mkdir(parents=True, exist_ok=True)
        visuals_dir.mkdir(parents=True, exist_ok=True)
        audio_dir.mkdir(parents=True, exist_ok=True)

        base_pct = int(((topic_idx - 1) / total_topics) * 100)
        span_pct = max(1, int(100 / total_topics))

        def log_cb(msg: str) -> None:
            self._emit(job_id, log=msg)

        def preview_cb(url: str) -> None:
            self._emit(job_id, preview_image_url=url)

        self._emit(
            job_id,
            current_topic=topic_label,
            stage=f"Slajdy ({topic_idx}/{total_topics}): {topic_label}",
            progress=min(98, base_pct + int(span_pct * 0.25)),
            log=f"[{topic_idx}/{total_topics}] Generowanie slajdów ({state.visual_engine}) dla: {topic_label}",
        )

        visuals: list[VisualAsset] = []
        manifest_path = visuals_dir / "visuals_manifest.json"
        if resume_from_cache:
            if manifest_path.exists():
                try:
                    raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                    cand_assets = [VisualAsset(**item) for item in raw_manifest if isinstance(item, dict)]
                    if cand_assets and all(Path(a.image_path).exists() and Path(a.image_path).stat().st_size > 2048 for a in cand_assets):
                        visuals = cand_assets
                except Exception:
                    visuals = []
            if not visuals:
                cached_pngs = sorted(
                    [
                        p for p in visuals_dir.glob("*.png")
                        if p.is_file() and p.stat().st_size > 2048 and not p.name.startswith("broll_")
                    ]
                )
                if cached_pngs:
                    w_dim, h_dim = resolve_dimensions(state.aspect_ratio)
                    slides_meta = source.get("slides", []) if isinstance(source, dict) else []
                    for c_idx, png in enumerate(cached_pngs, start=1):
                        slide_dict = slides_meta[c_idx - 1] if c_idx - 1 < len(slides_meta) and isinstance(slides_meta[c_idx - 1], dict) else {}
                        narration = str(slide_dict.get("narration") or slide_dict.get("subtitle_text") or f"Slajd {c_idx}")
                        visuals.append(
                            VisualAsset(
                                slide_id=png.stem,
                                index=c_idx,
                                image_path=str(png),
                                narration=narration,
                                subtitle_text=str(slide_dict.get("subtitle_text") or narration),
                                tts_text=str(slide_dict.get("tts_text") or narration),
                                title=str(slide_dict.get("title") or f"Slajd {c_idx}"),
                                width=w_dim,
                                height=h_dim,
                            )
                        )
            if visuals:
                log_cb(f"[Resume] Używam istniejących slajdów z dysku ({len(visuals)} plików)")

        if not visuals:
            visual_engine = self.registry.get_visual_engine(state.visual_engine, config)
            render_kwargs: dict[str, Any] = {
                "source": source,
                "output_dir": visuals_dir,
                "aspect_ratio": state.aspect_ratio,
                "log_cb": log_cb,
            }
            if state.visual_engine == "notebooklm":
                render_kwargs["preview_cb"] = preview_cb
            visuals = await visual_engine.render_slides(**render_kwargs)
            if not visuals:
                raise RuntimeError(f"Silnik wizualny nie wygenerował slajdów dla tematu: {topic_label}")

            if use_user_images_as_slides and user_images:
                visuals = self._apply_user_broll_images(
                    visuals,
                    user_images=user_images,
                    output_dir=visuals_dir,
                    aspect_ratio=state.aspect_ratio,
                    log_cb=log_cb,
                )
            try:
                manifest_path.write_text(
                    json.dumps([v.model_dump() for v in visuals], ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            except Exception:
                pass

        canva_cfg = config.get("canva", {}) if isinstance(config.get("canva"), dict) else {}
        canva_client: CanvaClient | None = None
        canva_service: CanvaAutofillService | None = None
        if use_canva_assets:
            canva_client = CanvaClient(self.base_dir)
            if not canva_client.has_tokens():
                log_cb("[Canva API] Pominięto generowanie wykresów/miniatur — konto Canva nie jest połączone.")
            else:
                canva_service = CanvaAutofillService(canva_client, output_root / "canva_assets")
                chart_tpl = str(canva_cfg.get("chart_template_id") or "").strip()
                table_tpl = str(canva_cfg.get("table_template_id") or "").strip()
                is_brand = bool(canva_cfg.get("is_brand_template", False))

                sheet_candidates: list[Path] = [
                    Path(p) for p in (spreadsheet_paths or []) if p and Path(p).is_file()
                ]
                brain_dir = self.base_dir / "Brain"
                if not sheet_candidates and brain_dir.is_dir():
                    sheet_candidates = [
                        p for p in sorted(brain_dir.rglob("*"))
                        if p.is_file() and p.suffix.lower() in (".csv", ".xlsx")
                    ][:2]

                if sheet_candidates and (chart_tpl or table_tpl):
                    w_dim, h_dim = resolve_dimensions(state.aspect_ratio)
                    for s_idx, sheet_path in enumerate(sheet_candidates[:2], start=1):
                        tpl_id = chart_tpl if (chart_tpl and s_idx == 1) else (table_tpl or chart_tpl)
                        if not tpl_id:
                            continue
                        try:
                            log_cb(f"[Canva API] Generuję slajd wykresu/tabeli z `{sheet_path.name}`...")
                            parsed = extract_chart_data_for_canva(sheet_path)
                            data_payload = {
                                "title": {"type": "text", "text": parsed["title"]},
                                "chart": parsed["chart"],
                                "table_text": parsed["table_text"],
                            }
                            exported = await canva_service.autofill_and_export(
                                tpl_id,
                                data_payload,
                                is_brand_template=is_brand,
                                filename_prefix=f"chart_{topic_idx}_{s_idx}",
                                title=f"{topic_label} — {parsed['title']}",
                            )
                            slide_png = visuals_dir / f"canva_slide_{len(visuals) + 1:03d}.png"
                            try:
                                from PIL import Image, ImageOps

                                with Image.open(exported["png_path"]) as im:
                                    fitted = ImageOps.fit(im.convert("RGB"), (w_dim, h_dim), method=Image.Resampling.LANCZOS)
                                    fitted.save(str(slide_png), format="PNG")
                            except Exception:
                                slide_png = Path(exported["png_path"])

                            chart_summary = f"Dane i wykres z pliku {parsed['title']}: {', '.join(parsed['headers'][:4])}."
                            visuals.append(
                                VisualAsset(
                                    slide_id=f"canva_{s_idx:02d}",
                                    index=len(visuals) + 1,
                                    image_path=str(slide_png),
                                    narration=chart_summary,
                                    subtitle_text=chart_summary,
                                    tts_text=chart_summary,
                                    title=parsed["title"],
                                    width=w_dim,
                                    height=h_dim,
                                )
                            )
                            state.canva_assets.append(
                                {
                                    "kind": "chart",
                                    "png_url": exported["png_url"],
                                    "edit_url": exported["edit_url"],
                                    "design_id": exported["design_id"],
                                }
                            )
                            log_cb(f"[Canva API] Dodano ostry slajd PNG z Canvy ({exported['png_url']}).")
                        except Exception as canva_exc:
                            log_cb(f"[Canva API] Ostrzeżenie przy wykresie `{sheet_path.name}`: {canva_exc}")

        preview_url = self._to_temp_url(Path(visuals[0].image_path), temp_root)
        self._emit(
            job_id,
            stage=f"Synteza mowy ({topic_idx}/{total_topics})",
            progress=min(98, base_pct + int(span_pct * 0.50)),
            preview_image_url=preview_url,
            log=f"[{topic_idx}/{total_topics}] Wygenerowano {len(visuals)} slajdów. Start syntezy mowy...",
        )

        audio_engine = self.registry.get_audio_engine(state.audio_engine, config)
        vs_cfg = config.get("audio", {}).get("voicestudio", {})
        voice = vs_cfg.get("voice")
        speed = float(vs_cfg.get("speed", 1.0))

        audios: list[AudioAsset] = []
        for idx, visual in enumerate(visuals, start=1):
            tts_text = visual.get_tts_text()
            wav_path = audio_dir / f"{visual.slide_id}.wav"
            cached_audio: Path | None = None
            if resume_from_cache:
                for cand in (wav_path, audio_dir / f"{visual.slide_id}.mp3"):
                    if cand.exists() and cand.is_file() and cand.stat().st_size > 10240:
                        cached_audio = cand
                        break
            if cached_audio is not None:
                dur_sec = VoiceStudioAudioEngine.measure_audio_duration(cached_audio, tts_text, speed)
                asset = AudioAsset(
                    slide_id=visual.slide_id,
                    audio_path=str(cached_audio),
                    duration_sec=dur_sec,
                    provider_mode="cache",
                )
                log_cb(f"[Resume] Audio już istnieje ({cached_audio.name}) — pomijam ({idx}/{len(visuals)}).")
            else:
                preview_60 = re.sub(r"\s+", " ", tts_text)[:60]
                log_cb(f'[VoiceStudio {idx}/{len(visuals)}] Generuję: "{preview_60}"')
                asset = await audio_engine.synthesize(
                    text=tts_text,
                    output_path=wav_path,
                    voice=voice,
                    speed=speed,
                    log_cb=log_cb,
                )
            audios.append(asset)
            slide_preview = self._to_temp_url(Path(visual.image_path), temp_root)
            if slide_preview:
                self._emit(job_id, preview_image_url=slide_preview)

        self._emit(
            job_id,
            stage=f"Montaż FFmpeg ({topic_idx}/{total_topics})",
            progress=min(98, base_pct + int(span_pct * 0.78)),
            log=f"[{topic_idx}/{total_topics}] Montaż wideo MP4 w FFmpeg...",
        )

        music_path: Path | None = None
        if state.music_track:
            candidate = (music_root / Path(state.music_track).name).resolve()
            if candidate.exists() and candidate.parent == music_root.resolve():
                music_path = candidate

        project_name = topic_label
        if isinstance(source, dict) and source.get("project_title"):
            project_name = str(source["project_title"])

        safe_slug = self._slugify(project_name)
        aspect_tag = "shorts" if state.aspect_ratio == "9:16" else "16x9"
        out_filename = f"{safe_slug}_{aspect_tag}_{job_id}_{topic_idx:02d}.mp4"
        out_path = output_root / out_filename

        composer = FFmpegComposer(config)
        await composer.compose(
            visuals=visuals,
            audios=audios,
            output_path=out_path,
            work_dir=sub_dir,
            aspect_ratio=state.aspect_ratio,
            burn_subtitles=state.burn_subtitles,
            music_path=music_path,
            log_cb=log_cb,
            subtitle_style=subtitle_style,
            resume_from_cache=resume_from_cache,
            transitions=slide_transitions,
            audio_ducking=audio_ducking,
            ducking_level_pct=ducking_level_pct,
        )

        out_url = f"/output/{out_filename}"
        thumb_url: str | None = None
        edit_url: str | None = None

        if use_canva_assets and canva_service is not None:
            thumb_tpl = str(canva_cfg.get("thumbnail_template_id") or "").strip()
            if thumb_tpl and visuals:
                try:
                    log_cb("[Canva API] Generuję miniaturę 16:9 przez Autofill API + Export PNG...")
                    exported_thumb = await canva_service.autofill_and_export(
                        thumb_tpl,
                        {
                            "title": {"type": "text", "text": project_name},
                            "image": {"type": "image", "local_path": visuals[0].image_path},
                        },
                        is_brand_template=bool(canva_cfg.get("is_brand_template", False)),
                        filename_prefix=f"thumb_{safe_slug}",
                        title=f"Miniatura: {project_name}",
                    )
                    thumb_url = exported_thumb["png_url"]
                    edit_url = exported_thumb["edit_url"]
                    state.canva_thumbnail_url = thumb_url
                    state.canva_edit_url = edit_url
                    state.canva_assets.append(
                        {
                            "kind": "thumbnail",
                            "png_url": thumb_url,
                            "edit_url": edit_url,
                            "design_id": exported_thumb["design_id"],
                        }
                    )
                    sidecar_path = output_root / f"{out_path.stem}.canva.json"
                    sidecar_path.write_text(
                        json.dumps(
                            {
                                "thumbnail_url": thumb_url,
                                "thumbnail_path": exported_thumb["png_path"],
                                "canva_edit_url": edit_url,
                                "design_id": exported_thumb["design_id"],
                            },
                            ensure_ascii=False,
                            indent=2,
                        ),
                        encoding="utf-8",
                    )
                    log_cb(f"[Canva API] Miniatura gotowa: {thumb_url} (Edycja warstw dostępna w podsumowaniu).")
                except Exception as thumb_exc:
                    log_cb(f"[Canva API] Nie udało się wygenerować miniatury: {thumb_exc}")

        state.output_filename = out_filename
        state.output_url = out_url
        state.output_files.append(
            {
                "topic": topic_label,
                "filename": out_filename,
                "url": out_url,
                "thumbnail_url": thumb_url,
                "canva_edit_url": edit_url,
            }
        )
        return out_filename, out_url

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

            if slide_deck_slides is not None:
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
