"""
Cel pliku:
    Router FastAPI zarządzający katalogiem lektorów (`/api/voices/*`, `/api/voicestudio/voices`), odsłuchem, eksportem i klonowaniem głosów.

Format danych wejściowych:
    `VoiceExportRequest`, `VoiceDesignRequest` oraz przesyłane pliki audio na `/api/voices/clone`.

Format danych wyjściowych:
    Metadane lektorów w JSON, strumienie `.wav`/`.mp3` oraz wygenerowane pliki podglądu.

Klucze używane z `config.json`:
    `audio.voicestudio.*`, `paths.sample_data_dir`.
"""

from __future__ import annotations

import subprocess
import asyncio
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from pydantic import BaseModel, Field, ValidationError
from starlette.background import BackgroundTask

from config_loader import load_config, save_config
from engines.audio.elevenlabs_client import fetch_account_voices, fetch_subscription
from engines.audio.elevenlabs_engine import ElevenLabsAudioEngine
from engines.audio.voices_catalog import EDGE_NEURAL_VOICES, VoiceCatalogService
from engines.audio.voicestudio_engine import DEFAULT_POLISH_VOICE_ID, VoiceStudioAudioEngine
from engines.canva import CanvaApiError, CanvaAutofillService, CanvaClient, format_canva_error_message
from engines.composer import FFmpegComposer
from engines.gemini_web_bot import GeminiWebBot, open_login_browser_process, reset_bot_state
from engines.learning_os import STUDIO_ARTIFACT_TYPES
from engines.sources.source_loader import SourceItem, SourceLoader
from engines.subtitles.ass_generator import SubtitlePresetStore, SubtitleStyleConfig
from engines.subtitles.pro_renderer import ProSubtitleRenderer
from engines.visual.notebooklm_engine import NotebookLMVisualEngine
from routers import dependencies as deps
router = APIRouter()

class VoiceExportRequest(BaseModel):
    text: str = Field(min_length=1, max_length=12000)
    voice: str | None = None
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    format: Literal["wav", "mp3"] = "wav"

class VoiceDesignRequest(BaseModel):
    """Żądanie utworzenia nowego głosu w VoiceStudio na podstawie opisu tekstowego."""

    name: str
    description: str
    language: str = "pl"


class ElevenLabsVoiceRequest(BaseModel):
    """Żądanie dodania własnego głosu ElevenLabs po jego Voice ID."""

    name: str = Field(min_length=1, max_length=80)
    voice_id: str = Field(min_length=4, max_length=80)
    category: str = "Narracja"

@router.get("/api/voices")
async def api_list_voices() -> dict[str, Any]:
    """Zwraca katalog polskich profili głosowych połączony z `voicestudio --json voices list`."""

    cfg = load_config(deps.resolve_dep("BASE_DIR") / "config.json")
    deps.update_runtime_config(cfg)
    cli_cmd = str(cfg.get("audio", {}).get("voicestudio", {}).get("cli_command", "voicestudio"))
    return await VoiceCatalogService.get_merged_voices(
        deps.resolve_dep("VOICE_PREVIEWS_DIR"), cli_cmd=cli_cmd, config=cfg
    )

@router.get("/api/voicestudio/voices")
async def api_list_voicestudio_voices() -> dict[str, Any]:
    """Parsuje `voicestudio voices list` (timeout 5s + fallback + Edge Neural + ElevenLabs) dla selektora."""

    cfg = load_config(deps.resolve_dep("BASE_DIR") / "config.json")
    deps.update_runtime_config(cfg)
    cli_cmd = str(cfg.get("audio", {}).get("voicestudio", {}).get("cli_command", "voicestudio"))
    voices, source, cli_error = await VoiceStudioAudioEngine.fetch_voicestudio_voices(cli_cmd=cli_cmd, timeout_sec=5)
    edge_items = [
        {"id": e["edge_voice_id"], "name": e["name"], "language": "Polish", "kind": "edge-tts", "label": f"{e['name']} — Edge Neural"}
        for e in EDGE_NEURAL_VOICES
    ]
    el_api_key = str(cfg.get("audio", {}).get("elevenlabs", {}).get("api_key") or "").strip()
    acc_el, _ = await fetch_account_voices(el_api_key, timeout_sec=5.0) if el_api_key else ([], 0)
    seen_el: set[str] = set()
    el_items: list[dict[str, Any]] = []
    for v in [*ElevenLabsAudioEngine.custom_voices(cfg), *acc_el]:
        vid = str(v.get("voice_id") or "").strip()
        if not vid or vid.lower() in seen_el:
            continue
        seen_el.add(vid.lower())
        el_items.append({
            "id": f"elevenlabs:{vid}",
            "name": v.get("name") or vid,
            "language": "Multilingual",
            "kind": "elevenlabs",
            "label": f"{v.get('name') or vid} — ElevenLabs Free ({vid})",
        })
    enriched = [{**v, "label": f"{v['name']} — {v['language']} ({v['kind']})"} for v in voices] + edge_items + el_items
    return {
        "voices": enriched,
        "default_voice_id": DEFAULT_POLISH_VOICE_ID,
        "source": source,
        "cli_error": cli_error,
    }

@router.get("/api/voices/preview/{voice_id}")
async def api_voice_preview(voice_id: str) -> FileResponse:
    """Zwraca próbkę audio z trwałego cache `assets/voice_previews/` lub generuje ją przez Edge/ElevenLabs/VoiceStudio."""

    cfg = load_config(deps.resolve_dep("BASE_DIR") / "config.json")
    deps.update_runtime_config(cfg)
    cli_cmd = str(cfg.get("audio", {}).get("voicestudio", {}).get("cli_command", "voicestudio"))
    try:
        audio_path = await VoiceCatalogService.get_or_generate_preview(
            voice_id=voice_id,
            previews_dir=deps.resolve_dep("VOICE_PREVIEWS_DIR"),
            cli_cmd=cli_cmd,
            config=cfg,
        )
        media_type = "audio/mpeg" if audio_path.suffix.lower() == ".mp3" else "audio/wav"
        return FileResponse(str(audio_path), media_type=media_type, filename=audio_path.name)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/voices/export")
async def api_voice_export(payload: VoiceExportRequest) -> FileResponse:
    """Generuje i pobiera czystą ścieżkę VoiceStudio jako WAV PCM lub MP3."""

    deps.update_runtime_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))
    stem = f"voicestudio_export_{uuid.uuid4().hex}"
    source = deps.resolve_dep("TEMP_ASSETS_DIR") / f"{stem}.wav"
    target = deps.resolve_dep("TEMP_ASSETS_DIR") / f"{stem}.{payload.format}"
    generated: Path | None = None
    try:
        engine = VoiceStudioAudioEngine(deps.resolve_dep("CONFIG"))
        asset = await engine.synthesize(payload.text, source, voice=payload.voice, speed=payload.speed)
        generated = Path(asset.audio_path)
        ffmpeg = FFmpegComposer.find_ffmpeg()
        args = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", asset.audio_path,
                "-vn", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "2"]
        if payload.format == "wav":
            args.extend(["-c:a", "pcm_s16le"])
            media_type = "audio/wav"
        else:
            args.extend(["-c:a", "libmp3lame", "-b:a", "192k"])
            media_type = "audio/mpeg"
        args.append(str(target))
        await asyncio.to_thread(subprocess.run, args, check=True, capture_output=True)
        return FileResponse(str(target), media_type=media_type, filename=target.name,
                            background=BackgroundTask(lambda: target.unlink(missing_ok=True)))
    except Exception as exc:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Nie udało się wyeksportować audio: {exc}") from exc
    finally:
        source.unlink(missing_ok=True)
        if generated and generated != source:
            generated.unlink(missing_ok=True)

@router.post("/api/voices/design")
async def api_voice_design(payload: VoiceDesignRequest) -> dict[str, Any]:
    """Tworzy nowy głos w VoiceStudio na podstawie opisu (`voicestudio voices design`)."""

    deps.update_runtime_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))
    cli_cmd = str(deps.resolve_dep("CONFIG").get("audio", {}).get("voicestudio", {}).get("cli_command", "voicestudio"))
    try:
        return await VoiceCatalogService.create_voice_from_description(
            name=payload.name,
            description=payload.description,
            language=payload.language,
            cli_cmd=cli_cmd,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.post("/api/voices/clone")
async def api_voice_clone(
    name: str = Form(...),
    language: str = Form("pl"),
    ref_text: str = Form(""),
    audio_file: UploadFile = File(...),
) -> dict[str, Any]:
    """Tworzy (klonuje) nowy głos w VoiceStudio z wgranego pliku audio (`voicestudio voices clone`)."""

    deps.update_runtime_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))
    cli_cmd = str(deps.resolve_dep("CONFIG").get("audio", {}).get("voicestudio", {}).get("cli_command", "voicestudio"))

    uploads_dir = deps.resolve_dep("TEMP_DIR") / "voice_uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    safe_filename = Path(audio_file.filename or "sample.wav").name
    dest_path = uploads_dir / safe_filename
    dest_path.write_bytes(await audio_file.read())

    try:
        return await VoiceCatalogService.create_voice_from_audio(
            name=name,
            audio_path=dest_path,
            ref_text=ref_text,
            language=language,
            cli_cmd=cli_cmd,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

@router.get("/api/voices/elevenlabs/subscription")
async def api_elevenlabs_subscription() -> dict[str, Any]:
    """Sprawdza pozostałe darmowe kredyty na koncie ElevenLabs (`GET /v1/user/subscription`)."""
    cfg = load_config(deps.resolve_dep("BASE_DIR") / "config.json")
    deps.update_runtime_config(cfg)
    api_key = str(cfg.get("audio", {}).get("elevenlabs", {}).get("api_key") or "").strip()
    if not api_key:
        raise HTTPException(status_code=400, detail="Najpierw wpisz i zapisz ElevenLabs API Key.")
    try:
        return await fetch_subscription(api_key)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/api/voices/elevenlabs")
async def api_add_elevenlabs_voice(payload: ElevenLabsVoiceRequest) -> dict[str, Any]:
    """Dodaje własny głos ElevenLabs (nazwa + Voice ID) do `config.json`."""
    cfg_path = deps.resolve_dep("BASE_DIR") / "config.json"
    cfg = load_config(cfg_path)
    el_cfg = cfg.setdefault("audio", {}).setdefault("elevenlabs", {})
    custom_voices = [v for v in (el_cfg.get("custom_voices") or []) if isinstance(v, dict)]
    clean_vid = payload.voice_id.strip()
    clean_name = payload.name.strip()
    entry = {"name": clean_name, "voice_id": clean_vid, "category": payload.category.strip() or "Narracja"}
    custom_voices = [v for v in custom_voices if str(v.get("voice_id") or "").strip() != clean_vid]
    custom_voices.append(entry)
    el_cfg["custom_voices"] = custom_voices
    saved = save_config(cfg, cfg_path)
    deps.update_runtime_config(saved)
    return {"ok": True, "voice": entry, "custom_voices": custom_voices}


@router.delete("/api/voices/elevenlabs/{voice_id}")
async def api_delete_elevenlabs_voice(voice_id: str) -> dict[str, Any]:
    """Usuwa własny głos ElevenLabs z `config.json` oraz jego cache próbki."""
    clean_vid = voice_id.strip()
    for prefix in ("elevenlabs:", "elevenlabs_", "el_"):
        if clean_vid.lower().startswith(prefix):
            clean_vid = clean_vid[len(prefix):].strip()
            break
    cfg_path = deps.resolve_dep("BASE_DIR") / "config.json"
    cfg = load_config(cfg_path)
    el_cfg = cfg.setdefault("audio", {}).setdefault("elevenlabs", {})
    custom_voices = [v for v in (el_cfg.get("custom_voices") or []) if isinstance(v, dict) and str(v.get("voice_id") or "").strip() != clean_vid]
    el_cfg["custom_voices"] = custom_voices
    deps.update_runtime_config(save_config(cfg, cfg_path))
    previews_dir = deps.resolve_dep("VOICE_PREVIEWS_DIR")
    if previews_dir.exists():
        safe_id = VoiceCatalogService.safe_voice_id(f"el_{clean_vid}")
        for ext in (".wav", ".mp3"):
            (previews_dir / f"{safe_id}{ext}").unlink(missing_ok=True)
    return {"ok": True, "deleted_id": clean_vid}


@router.delete("/api/voices/{voice_id}")
async def api_voice_delete(voice_id: str) -> dict[str, Any]:
    """Usuwa wskazany profil głosu z VoiceStudio (`voicestudio voices delete <id> --yes`) lub ElevenLabs."""

    if voice_id.strip().lower().startswith(("el_", "elevenlabs:", "elevenlabs_")):
        return await api_delete_elevenlabs_voice(voice_id)

    deps.update_runtime_config(load_config(deps.resolve_dep("BASE_DIR") / "config.json"))
    cli_cmd = str(deps.resolve_dep("CONFIG").get("audio", {}).get("voicestudio", {}).get("cli_command", "voicestudio"))
    try:
        return await VoiceCatalogService.delete_voice(
            voice_id=voice_id,
            previews_dir=deps.resolve_dep("VOICE_PREVIEWS_DIR"),
            cli_cmd=cli_cmd,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

