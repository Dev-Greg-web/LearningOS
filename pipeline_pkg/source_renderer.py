"""
Cel pliku:
    Render pojedynczego tematu/źródła przez silnik wizualny, Canva Autofill, VoiceStudio i FFmpeg.

Format danych wejściowych:
    Konfiguracja zadania, dane wejściowe tematu/źródła oraz katalogi robocze.

Format danych wyjściowych:
    Wyrenderowany klip `.mp4` zapisany w katalogu wynikowym wraz z aktualizacją postępu.

Klucze używane z `config.json`:
    `composer.*`, `audio.voicestudio.*`, `visual.*`, `canva.*`.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from engines.audio.voicestudio_engine import VoiceStudioAudioEngine
from engines.base import AudioAsset, VisualAsset, resolve_dimensions
from engines.composer import FFmpegComposer
from engines.learning_os.notebook_manager.comic_processor import DEFAULT_COMIC_CAST
from pipeline_pkg.canva_assets_helper import append_canva_chart_slides, generate_canva_thumbnail
from pipeline_pkg.comic_renderer import (
    load_cached_dialogue_timings,
    prepare_comic_visuals,
    resolve_comic_subtitle_style,
    synthesize_comic_panel_audio,
)


class PipelineSourceRendererMixin:
    """Obsługuje pełny przebieg renderowania jednego klipu wideo."""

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
        comic_voice_cast: dict[str, str] | None = None,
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

        if not visuals and isinstance(source, dict) and source.get("source_kind") == "comic":
            visuals = prepare_comic_visuals(source, visuals_dir, manifest_path, state.aspect_ratio)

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
        canva_service = None
        if use_canva_assets:
            canva_service = await append_canva_chart_slides(
                base_dir=self.base_dir,
                canva_cfg=canva_cfg,
                output_root=output_root,
                visuals_dir=visuals_dir,
                visuals=visuals,
                state=state,
                spreadsheet_paths=spreadsheet_paths,
                topic_label=topic_label,
                topic_idx=topic_idx,
                log_cb=log_cb,
            )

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
        active_cast = {**DEFAULT_COMIC_CAST, **(comic_voice_cast or {})}
        for idx, visual in enumerate(visuals, start=1):
            tts_text = visual.get_tts_text()
            wav_path = audio_dir / f"{visual.slide_id}.wav"
            timings_path = audio_dir / f"{visual.slide_id}_timings.json"
            cached_audio: Path | None = None
            if resume_from_cache:
                for cand in (wav_path, audio_dir / f"{visual.slide_id}.mp3"):
                    if cand.exists() and cand.is_file() and cand.stat().st_size > 10240:
                        cached_audio = cand
                        break
            if cached_audio is not None:
                load_cached_dialogue_timings(visual, timings_path)
                dur_sec = VoiceStudioAudioEngine.measure_audio_duration(cached_audio, tts_text, speed)
                asset = AudioAsset(slide_id=visual.slide_id, audio_path=str(cached_audio), duration_sec=dur_sec, provider_mode="cache")
                log_cb(f"[Resume] Audio już istnieje ({cached_audio.name}) — pomijam ({idx}/{len(visuals)}).")
            elif visual.dialogues:
                asset = await synthesize_comic_panel_audio(
                    visual=visual,
                    audio_engine=audio_engine,
                    audio_dir=audio_dir,
                    wav_path=wav_path,
                    timings_path=timings_path,
                    active_cast=active_cast,
                    speed=speed,
                    resume_from_cache=resume_from_cache,
                    log_cb=log_cb,
                )
            else:
                preview_60 = re.sub(r"\s+", " ", tts_text)[:60]
                log_cb(f'[VoiceStudio {idx}/{len(visuals)}] Generuję: "{preview_60}"')
                asset = await audio_engine.synthesize(text=tts_text, output_path=wav_path, voice=voice, speed=speed, log_cb=log_cb)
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

        project_name = str(source["project_title"]) if (isinstance(source, dict) and source.get("project_title")) else topic_label
        safe_slug = self._slugify(project_name)
        out_filename = f"{safe_slug}_{aspect_tag}_{job_id}_{topic_idx:02d}.mp4"
        out_path = output_root / out_filename

        effective_sub_style = (
            resolve_comic_subtitle_style(subtitle_style)
            if isinstance(source, dict) and source.get("source_kind") == "comic"
            else subtitle_style
        )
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
            subtitle_style=effective_sub_style,
            resume_from_cache=resume_from_cache,
            transitions=slide_transitions,
            audio_ducking=audio_ducking,
            ducking_level_pct=ducking_level_pct,
        )

        out_url = f"/output/{out_filename}"
        thumb_url: str | None = None
        edit_url: str | None = None
        if use_canva_assets and canva_service is not None:
            thumb_url, edit_url = await generate_canva_thumbnail(
                canva_service=canva_service,
                canva_cfg=canva_cfg,
                visuals=visuals,
                project_name=project_name,
                safe_slug=safe_slug,
                output_root=output_root,
                out_path=out_path,
                state=state,
                log_cb=log_cb,
            )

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
