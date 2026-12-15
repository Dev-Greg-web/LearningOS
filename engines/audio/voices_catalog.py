"""
Cel pliku:
    Katalog lektorów oparty na Microsoft Edge Neural TTS, opcjonalnym ElevenLabs API oraz CLI `voicestudio`: scalanie profili, klonowanie i cache próbek.

Format danych wejściowych:
    Konfiguracja CLI (`cli_command`), słownik `config.json`, katalog próbek `assets/voice_previews` i parametry głosu.

Format danych wyjściowych:
    Lista profili głosów (`list[dict]`) oraz wygenerowane pliki `.wav`/`.mp3` w `assets/voice_previews/`.

Klucze używane z `config.json`:
    `audio.voicestudio.cli_command`, `audio.elevenlabs.*`.
"""

from __future__ import annotations

import asyncio
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from engines.audio.elevenlabs_client import build_elevenlabs_catalog_entries, fetch_account_voices
from engines.audio.elevenlabs_engine import ElevenLabsAudioEngine
from engines.audio.voices_defaults import (  # noqa: F401
    EDGE_NEURAL_VOICES,
    VOICE_CATALOG,
    VOICE_CATEGORIES,
    _AVATAR_PALETTE,
)
from engines.audio.voicestudio_engine import VoiceStudioAudioEngine
from engines.audio.voicestudio_parsers import FALLBACK_VOICESTUDIO_VOICES


class VoiceCatalogService:
    """Zarządza biblioteką głosów (Edge Neural, ElevenLabs, VoiceStudio CLI) oraz cache próbek audio."""

    @staticmethod
    def safe_voice_id(voice_id: str) -> str:
        clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", (voice_id or "").strip()).strip("_").lower()
        return clean or "voice"

    @staticmethod
    def _cli_bin(cli_cmd: str = "voicestudio") -> str:
        if not shutil.which(cli_cmd):
            raise RuntimeError(f"Brak polecenia '{cli_cmd}' w zmiennej PATH.")
        return cli_cmd

    @classmethod
    async def list_saved_voices(
        cls,
        cli_cmd: str = "voicestudio",
        timeout_sec: int = 5,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """Pobiera zapisane głosy z `voicestudio --json voices list` (timeout 5s) z bezpiecznym fallbackiem."""
        if not shutil.which(cli_cmd):
            return [dict(v) for v in FALLBACK_VOICESTUDIO_VOICES], f"Brak polecenia '{cli_cmd}' w PATH"

        try:
            res = await asyncio.to_thread(
                subprocess.run,
                [cli_cmd, "--json", "--timeout", str(timeout_sec), "voices", "list"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=max(2, int(timeout_sec)) + 1,
            )
        except Exception as exc:
            return [dict(v) for v in FALLBACK_VOICESTUDIO_VOICES], str(exc)

        if res.returncode != 0:
            err = (res.stderr or res.stdout or "").strip() or f"kod wyjścia {res.returncode}"
            return [dict(v) for v in FALLBACK_VOICESTUDIO_VOICES], err

        parsed = VoiceStudioAudioEngine.parse_voices_json(res.stdout or "")
        if not parsed:
            return [dict(v) for v in FALLBACK_VOICESTUDIO_VOICES], "Pusta odpowiedź CLI — użyto listy fallback"
        return parsed, None

    @classmethod
    async def get_merged_voices(
        cls,
        previews_dir: Path,
        cli_cmd: str = "voicestudio",
        config: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Łączy głosy Edge Neural TTS, własne głosy ElevenLabs oraz głosy `voicestudio`."""
        previews_dir.mkdir(parents=True, exist_ok=True)
        saved_raw, cli_error = await cls.list_saved_voices(cli_cmd=cli_cmd, timeout_sec=5)

        saved_by_key: dict[str, dict[str, Any]] = {}
        for item in saved_raw:
            name = str(item.get("name") or "").strip()
            vid = str(item.get("id") or name).strip()
            if name:
                saved_by_key[name.lower()] = item
            if vid:
                saved_by_key[vid.lower()] = item

        merged: list[dict[str, Any]] = []
        used_keys: set[str] = set()

        # 1. Naturalne, darmowe głosy Microsoft Edge Neural na samej górze
        for edge_entry in EDGE_NEURAL_VOICES:
            eid, edge_vid = edge_entry["id"], edge_entry["edge_voice_id"]
            merged.append({
                **edge_entry,
                "voicestudio_id": edge_vid,
                "voicestudio_voice": edge_vid,
                "saved": True,
                "source": "edge-tts",
                "preview_url": f"/api/voices/preview/{eid}",
                "preview_cached": cls._find_valid_cached_preview(previews_dir, eid) is not None,
            })

        # 2. Darmowe głosy ElevenLabs (z konta Free Tier + własne Voice ID)
        el_api_key = str((config or {}).get("audio", {}).get("elevenlabs", {}).get("api_key") or "").strip()
        account_voices, _ = await fetch_account_voices(el_api_key, timeout_sec=5.0) if el_api_key else ([], 0)
        merged.extend(
            build_elevenlabs_catalog_entries(
                config=config,
                account_voices=account_voices,
                previews_dir=previews_dir,
                safe_id_fn=cls.safe_voice_id,
                find_preview_fn=cls._find_valid_cached_preview,
                avatar_palette=_AVATAR_PALETTE,
            )
        )

        # 3. Katalog profili VoiceStudio
        for entry in VOICE_CATALOG:
            eid, ename = entry["id"], entry["name"]
            matched = saved_by_key.get(ename.lower()) or saved_by_key.get(eid.lower())
            is_saved = matched is not None
            voicestudio_voice = str((matched or {}).get("name") or (matched or {}).get("id") or ename)
            if matched:
                if str(matched.get("name") or "").strip():
                    used_keys.add(str(matched["name"]).strip().lower())
                if str(matched.get("id") or "").strip():
                    used_keys.add(str(matched["id"]).strip().lower())
            merged.append({
                **entry,
                "voicestudio_id": str((matched or {}).get("id") or (matched or {}).get("name") or ""),
                "voicestudio_voice": voicestudio_voice,
                "saved": is_saved,
                "source": "voicestudio" if is_saved else "catalog",
                "preview_url": f"/api/voices/preview/{eid}",
                "preview_cached": cls._find_valid_cached_preview(previews_dir, cls.safe_voice_id(eid)) is not None,
            })

        # 4. Pozostałe własne głosy z VoiceStudio / fallbacku
        for idx, item in enumerate(saved_raw):
            name = str(item.get("name") or item.get("id") or "").strip()
            vid = str(item.get("id") or name).strip()
            if not name or name.lower() in used_keys or vid.lower() in used_keys:
                continue
            safe_id = cls.safe_voice_id(vid)
            merged.append({
                "id": safe_id,
                "name": name,
                "subtitle": str(item.get("description") or "Własny głos VoiceStudio")[:64],
                "category": str(item.get("category") or "Narracja"),
                "language": str(item.get("language") or "pl"),
                "avatar_color": _AVATAR_PALETTE[idx % len(_AVATAR_PALETTE)],
                "description": str(item.get("description") or "Zapisany głos użytkownika w VoiceStudio."),
                "sample_text": f"Cześć, jestem {name}. To jest próbka mojego głosu z lokalnego studia VoiceStudio.",
                "voicestudio_id": vid,
                "voicestudio_voice": name,
                "saved": True,
                "source": "voicestudio",
                "preview_url": f"/api/voices/preview/{safe_id}",
                "preview_cached": cls._find_valid_cached_preview(previews_dir, safe_id) is not None,
            })

        return {"categories": VOICE_CATEGORIES, "voices": merged, "cli_error": cli_error}

    @classmethod
    async def create_voice_from_description(
        cls, name: str, description: str, language: str = "pl", cli_cmd: str = "voicestudio",
    ) -> dict[str, Any]:
        """Tworzy nowy głos w VoiceStudio z opisu tekstowego (`voicestudio voices design`)."""
        cls._cli_bin(cli_cmd)
        clean_name, clean_desc = name.strip(), description.strip()
        if not clean_name or not clean_desc:
            raise ValueError("Podaj nazwę i opis głosu.")
        cmd = [cli_cmd, "--json", "--timeout", "60", "voices", "design", "--name", clean_name, "--language", language, "--description", clean_desc]
        res = await asyncio.to_thread(subprocess.run, cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=70)
        if res.returncode != 0:
            raise RuntimeError(f"voicestudio voices design: {(res.stderr or res.stdout or '').strip() or f'kod wyjścia {res.returncode}'}")
        return {"created": True, "name": clean_name, "raw": (res.stdout or "").strip()}

    @classmethod
    async def create_voice_from_audio(
        cls, name: str, audio_path: Path, ref_text: str = "", language: str = "pl", cli_cmd: str = "voicestudio",
    ) -> dict[str, Any]:
        """Tworzy (klonuje) nowy głos w VoiceStudio z pliku audio (`voicestudio voices clone`)."""
        cls._cli_bin(cli_cmd)
        clean_name = name.strip()
        if not clean_name or not audio_path.exists():
            raise ValueError("Podaj nazwę głosu i poprawny plik audio.")
        cmd = [cli_cmd, "--json", "--timeout", "60", "voices", "clone", "--name", clean_name, "--language", language, "--audio", str(audio_path)]
        if ref_text.strip():
            cmd.extend(["--ref-text", ref_text.strip()])
        res = await asyncio.to_thread(subprocess.run, cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=70)
        if res.returncode != 0:
            raise RuntimeError(f"voicestudio voices clone: {(res.stderr or res.stdout or '').strip() or f'kod wyjścia {res.returncode}'}")
        return {"created": True, "name": clean_name, "raw": (res.stdout or "").strip()}

    @classmethod
    async def delete_voice(cls, voice_id: str, previews_dir: Path, cli_cmd: str = "voicestudio") -> dict[str, Any]:
        """Usuwa zapisany głos w VoiceStudio (`voicestudio voices delete <id> --yes`) i jego cache próbki."""
        clean_id = (voice_id or "").strip()
        if not clean_id:
            raise ValueError("Podaj ID głosu do usunięcia.")
        cls._cli_bin(cli_cmd)
        cmd = [cli_cmd, "voices", "delete", clean_id, "--yes", "--timeout", "60"]
        res = await asyncio.to_thread(subprocess.run, cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=70)
        if res.returncode != 0:
            raise RuntimeError(f"voicestudio voices delete ({clean_id}): {(res.stderr or res.stdout or '').strip() or f'kod wyjścia {res.returncode}'}")
        if previews_dir.exists():
            safe_id = cls.safe_voice_id(clean_id)
            for ext in (".wav", ".mp3"):
                (previews_dir / f"{safe_id}{ext}").unlink(missing_ok=True)
        return {"ok": True, "deleted_id": clean_id}

    @classmethod
    def _find_valid_cached_preview(cls, previews_dir: Path, safe_id: str) -> Path | None:
        """Zwraca plik próbki (.wav / .mp3) jeśli ma > 4096 B; mniejsze pliki usuwa automatycznie."""
        for ext in (".wav", ".mp3"):
            cand = previews_dir / f"{safe_id}{ext}"
            if cand.exists():
                if cand.stat().st_size > 4096:
                    return cand
                cand.unlink(missing_ok=True)
        return None

    @classmethod
    async def get_or_generate_preview(
        cls, voice_id: str, previews_dir: Path, cli_cmd: str = "voicestudio", config: dict[str, Any] | None = None,
    ) -> Path:
        """Zwraca zcache'owany plik .wav/.mp3 (> 4096 B) lub generuje próbkę (Edge-TTS, ElevenLabs lub VoiceStudio CLI)."""
        previews_dir.mkdir(parents=True, exist_ok=True)
        safe_id = cls.safe_voice_id(voice_id)
        existing = cls._find_valid_cached_preview(previews_dir, safe_id)
        if existing is not None:
            return existing

        edge_entry = next((e for e in EDGE_NEURAL_VOICES if e["id"] == safe_id or e["edge_voice_id"].lower() == voice_id.strip().lower()), None)
        if edge_entry is not None:
            import edge_tts

            out_mp3 = previews_dir / f"{safe_id}.mp3"
            await edge_tts.Communicate(text=edge_entry["sample_text"], voice=edge_entry["edge_voice_id"]).save(str(out_mp3))
            valid_edge = cls._find_valid_cached_preview(previews_dir, safe_id)
            if valid_edge is None:
                raise RuntimeError(f"Nie udało się wygenerować próbki Edge-TTS dla {edge_entry['edge_voice_id']}.")
            return valid_edge

        if ElevenLabsAudioEngine.is_elevenlabs_voice(voice_id, config):
            el_vid = ElevenLabsAudioEngine.resolve_voice_id(voice_id, config)
            el_entry = next((v for v in ElevenLabsAudioEngine.custom_voices(config) if str(v.get("voice_id") or "").strip() == el_vid), None)
            if el_entry is None:
                el_api_key = str((config or {}).get("audio", {}).get("elevenlabs", {}).get("api_key") or "").strip()
                acc_voices, _ = await fetch_account_voices(el_api_key, timeout_sec=5.0) if el_api_key else ([], 0)
                el_entry = next((v for v in acc_voices if str(v.get("voice_id") or "").strip() == el_vid), None)
            el_name = str((el_entry or {}).get("name") or el_vid)
            out_wav = previews_dir / f"{safe_id}.wav"
            await ElevenLabsAudioEngine(config or {}).synthesize(
                text=f"Cześć, jestem {el_name}. To jest próbka mojego głosu z ElevenLabs API.",
                output_path=out_wav,
                voice=el_vid,
            )
            valid_el = cls._find_valid_cached_preview(previews_dir, safe_id)
            if valid_el is None:
                raise RuntimeError(f"Nie udało się wygenerować próbki ElevenLabs dla {el_vid}.")
            return valid_el

        cls._cli_bin(cli_cmd)
        catalog_entry = next((v for v in VOICE_CATALOG if v["id"] == safe_id), None)
        saved_raw, _ = await cls.list_saved_voices(cli_cmd=cli_cmd, timeout_sec=5)
        saved_lookup: dict[str, str] = {}
        first_saved_voice: str | None = None
        for v in saved_raw:
            resolved = str(v.get("name") or v.get("id") or "").strip()
            if not resolved:
                continue
            first_saved_voice = first_saved_voice or resolved
            if str(v.get("name") or "").strip():
                saved_lookup[str(v["name"]).strip().lower()] = resolved
            if str(v.get("id") or "").strip():
                saved_lookup[cls.safe_voice_id(str(v["id"]))] = resolved

        target_voice = saved_lookup.get(safe_id) or (saved_lookup.get(catalog_entry["name"].lower()) if catalog_entry else None)
        if not target_voice and catalog_entry:
            try:
                await cls.create_voice_from_description(
                    name=catalog_entry["name"], description=catalog_entry["description"],
                    language=catalog_entry.get("language", "pl"), cli_cmd=cli_cmd,
                )
                target_voice = catalog_entry["name"]
            except Exception as design_err:
                if not first_saved_voice:
                    raise RuntimeError(f"`voicestudio voices design` nie powiodło się ({design_err}), a lista głosów jest pusta.") from design_err
                target_voice = first_saved_voice

        target_voice = target_voice or first_saved_voice or voice_id.strip()
        sample_text = catalog_entry["sample_text"] if catalog_entry else f"Cześć, jestem {target_voice}. Tak brzmi mój głos w studiu VoiceStudio."
        profile_speed = float((catalog_entry or {}).get("speed", 1.0))
        out_wav = previews_dir / f"{safe_id}.wav"
        cmd = [
            cli_cmd, "speak", "--voice", target_voice, "--language", "pl",
            "--speed", f"{max(0.5, min(2.0, profile_speed)):.2f}",
            "--timeout", "120", "--overwrite", "-o", str(out_wav), "--", sample_text,
        ]
        res = await asyncio.to_thread(subprocess.run, cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=130)
        valid_out = cls._find_valid_cached_preview(previews_dir, safe_id)
        if res.returncode != 0 or valid_out is None:
            for ext in (".wav", ".mp3"):
                cand = previews_dir / f"{safe_id}{ext}"
                if cand.exists() and cand.stat().st_size <= 4096:
                    cand.unlink(missing_ok=True)
            raise RuntimeError(f"voicestudio speak ({target_voice}): {(res.stderr or res.stdout or '').strip() or f'kod wyjścia {res.returncode}'}")
        return valid_out
