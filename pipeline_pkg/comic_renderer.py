"""
Cel pliku:
    Helpery potoku komiksowego w `pipeline_pkg`: przygotowanie kadrów `VisualAsset`
    oraz wielogłosowa synteza kwestii z łączeniem do WAV i zapisem czasów napisów.

Format danych wejściowych:
    Słownik projektu komiksowego (`source_kind == "comic"`), obiekt `VisualAsset`, silnik audio i obsada ról.

Format danych wyjściowych:
    Lista `VisualAsset` (z `dialogues` i `focus_box`) oraz połączony plik `AudioAsset` kadru.

Klucze używane z `config.json`:
    `audio.voicestudio.*`, `composer.*`.
"""

from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path
from typing import Any, Callable

from engines.audio.voicestudio_engine import VoiceStudioAudioEngine
from engines.base import AudioAsset, VisualAsset, resolve_dimensions
from engines.composer import FFmpegComposer
from engines.learning_os.notebook_manager.comic_processor import (
    DEFAULT_COMIC_CAST,
    normalize_comic_tts_text,
)


def prepare_comic_visuals(
    source: dict[str, Any],
    visuals_dir: Path,
    manifest_path: Path,
    aspect_ratio: str,
) -> list[VisualAsset]:
    """Buduje listę `VisualAsset` bezpośrednio z wyciętych kadrów komiksu i zapisuje manifest."""
    w_dim, h_dim = resolve_dimensions(aspect_ratio)
    visuals: list[VisualAsset] = []
    for p_idx, panel in enumerate(source.get("panels") or [], start=1):
        src_img = Path(str(panel.get("image_path") or ""))
        if not src_img.is_file():
            continue
        slide_id = str(panel.get("panel_id") or f"panel_{p_idx:03d}")
        dst_img = visuals_dir / f"{slide_id}.png"
        if src_img.resolve() != dst_img.resolve():
            shutil.copy2(src_img, dst_img)
        dlgs = [dict(d) for d in (panel.get("dialogues") or []) if isinstance(d, dict)]
        joined_sub = " ".join(str(d.get("subtitle_text") or d.get("text") or "").strip() for d in dlgs).strip()
        joined_tts = " ".join(str(d.get("tts_text") or d.get("text") or "").strip() for d in dlgs).strip()
        visuals.append(
            VisualAsset(
                slide_id=slide_id,
                index=p_idx,
                image_path=str(dst_img),
                narration=joined_sub or f"Kadr {p_idx}",
                subtitle_text=joined_sub or f"Kadr {p_idx}",
                tts_text=joined_tts or joined_sub or f"Kadr {p_idx}",
                title=f"Strona {panel.get('page_number', 1)} · Kadr {panel.get('panel_index', p_idx)}",
                width=int(panel.get("width") or w_dim),
                height=int(panel.get("height") or h_dim),
                dialogues=dlgs,
                focus_box=panel.get("focus_box"),
            )
        )
    if not visuals:
        raise RuntimeError("Projekt komiksu nie zawiera poprawnych plików obrazów kadrów.")
    try:
        manifest_path.write_text(
            json.dumps([v.model_dump() for v in visuals], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass
    return visuals


def load_cached_dialogue_timings(visual: VisualAsset, timings_path: Path) -> None:
    """Wczytuje zapisane czasy `start_offset`/`end_offset` kwestii z pliku checkpointu."""
    if not visual.dialogues or not timings_path.exists():
        return
    try:
        saved_timings = json.loads(timings_path.read_text(encoding="utf-8"))
        if isinstance(saved_timings, list) and len(saved_timings) == len(visual.dialogues):
            for d_item, t_item in zip(visual.dialogues, saved_timings):
                d_item["start_offset"] = t_item.get("start_offset")
                d_item["end_offset"] = t_item.get("end_offset")
    except Exception:
        pass


async def synthesize_comic_panel_audio(
    visual: VisualAsset,
    audio_engine: Any,
    audio_dir: Path,
    wav_path: Path,
    timings_path: Path,
    active_cast: dict[str, str],
    speed: float,
    resume_from_cache: bool,
    log_cb: Callable[[str], None],
) -> AudioAsset:
    """Syntezuje wielogłosowo wszystkie kwestie kadru i scala je w jeden plik WAV z pauzami 0.25s."""
    ffmpeg_bin = FFmpegComposer.find_ffmpeg()
    pause_sec = 0.25
    dlg_paths: list[Path] = []
    timings_meta: list[dict[str, Any]] = []
    cursor_sec = 0.0

    for d_idx, dlg in enumerate(visual.dialogues, start=1):
        role = str(dlg.get("role") or "narrator")
        dlg_voice = str(
            dlg.get("voice_override")
            or active_cast.get(role)
            or DEFAULT_COMIC_CAST.get(role)
            or "pl-PL-MarekNeural"
        ).strip()
        raw_tts = str(dlg.get("tts_text") or dlg.get("subtitle_text") or dlg.get("text") or "").strip()
        dlg_tts = normalize_comic_tts_text(raw_tts)

        pregen_path = Path(str(dlg.get("audio_path") or "")) if dlg.get("audio_path") else None
        dlg_out = audio_dir / f"{visual.slide_id}_dlg_{d_idx:02d}.wav"
        cached_dlg: Path | None = None
        if pregen_path and pregen_path.is_file() and pregen_path.stat().st_size > 2048:
            cached_dlg = pregen_path
        elif resume_from_cache:
            for cand in (dlg_out, dlg_out.with_suffix(".mp3")):
                if cand.is_file() and cand.stat().st_size > 2048:
                    cached_dlg = cand
                    break

        if cached_dlg is not None:
            d_dur = VoiceStudioAudioEngine.measure_audio_duration(cached_dlg, dlg_tts, speed)
            chosen_path = cached_dlg
        else:
            log_cb(f"[{visual.slide_id}] Kwestia {d_idx}/{len(visual.dialogues)} ({role} -> {dlg_voice})")
            d_asset = await audio_engine.synthesize(
                text=dlg_tts,
                output_path=dlg_out,
                voice=dlg_voice,
                speed=speed,
                log_cb=log_cb,
                tts_text=dlg_tts,
            )
            chosen_path = Path(d_asset.audio_path)
            d_dur = max(0.3, float(d_asset.duration_sec))

        start_off = round(cursor_sec, 3)
        end_off = round(cursor_sec + d_dur, 3)
        dlg["start_offset"] = start_off
        dlg["end_offset"] = end_off
        timings_meta.append({"id": dlg.get("id"), "start_offset": start_off, "end_offset": end_off})
        dlg_paths.append(chosen_path)
        cursor_sec += d_dur + pause_sec

    if len(dlg_paths) == 1:
        cmd = [
            ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(dlg_paths[0].resolve()),
            "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
            str(wav_path.resolve()),
        ]
    else:
        cmd = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error"]
        filter_parts: list[str] = []
        concat_inputs: list[str] = []
        for p_i, p_path in enumerate(dlg_paths):
            cmd.extend(["-i", str(p_path.resolve())])
            filter_parts.append(f"[{p_i}:a]aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo[a{p_i}]")
            concat_inputs.append(f"[a{p_i}]")
            if p_i < len(dlg_paths) - 1:
                sil_lbl = f"s{p_i}"
                filter_parts.append(f"anullsrc=r=48000:cl=stereo:d={pause_sec:.2f}[{sil_lbl}]")
                concat_inputs.append(f"[{sil_lbl}]")
        n_items = len(concat_inputs)
        filter_parts.append(f"{''.join(concat_inputs)}concat=n={n_items}:v=0:a=1[aout]")
        cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[aout]", "-c:a", "pcm_s16le", str(wav_path.resolve())])

    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        err_txt = stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Błąd łączenia audio kwestii komiksu ({visual.slide_id}): {err_txt}")

    try:
        timings_path.write_text(json.dumps(timings_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass

    total_dur = VoiceStudioAudioEngine.measure_audio_duration(wav_path, visual.get_tts_text(), speed)
    return AudioAsset(
        slide_id=visual.slide_id,
        audio_path=str(wav_path),
        duration_sec=total_dur,
        provider_mode="comic-multi",
    )


def resolve_comic_subtitle_style(subtitle_style: dict[str, Any] | None) -> dict[str, Any]:
    """Wymusza dla komiksu czytelny układ napisów pod slajdem (`below_slide`), mały font (<=28) i bezpieczny margines."""
    base = dict(subtitle_style or {})
    raw_fs = int(base.get("font_size") or 26)
    base["subtitle_layout"] = "below_slide"
    base["font_size"] = min(raw_fs, 28) if raw_fs > 0 else 26
    base["all_caps"] = False
    base["render_engine"] = "ass"
    base["margin_y_pct"] = max(int(base.get("margin_y_pct") or 8), 6)
    return base
