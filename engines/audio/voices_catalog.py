"""
Cel pliku:
    Katalog lektorów oparty w 100% na lokalnym CLI `voicestudio` (zero `edge-tts`):
    łączy zapisane głosy użytkownika z `voicestudio --json voices list` z polskimi
    profilami `VOICE_CATALOG`, obsługuje generowanie i cache próbek audio w
    `static/voice_previews/{voice_id}.wav` oraz tworzenie nowych głosów z opisu
    (`voices design`) lub pliku audio (`voices clone`).

Format danych wejściowych:
    - Konfiguracja CLI (`cli_command`), katalog próbek `static/voice_previews`,
      parametry głosu (`voice_id`, `name`, `description`, `audio_path`, `ref_text`).

Format danych wyjściowych:
    - Lista ujednoliconych profili głosów (`list[dict[str, Any]]`) dla UI biblioteki
      głosów oraz ścieżki `.wav` w `static/voice_previews/`.

Klucze używane z `config.json`:
    - `audio.voicestudio.cli_command`
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from engines.audio.voicestudio_engine import VoiceStudioAudioEngine

VOICE_CATEGORIES: list[str] = [
    "Wszystkie",
    "Narracja",
    "Konwersacyjny",
    "Social Media",
    "Edukacja",
    "Dokument",
]

VOICE_CATALOG: list[dict[str, Any]] = [
    {
        "id": "jacek",
        "name": "Jacek",
        "subtitle": "Głęboki głos lektorski",
        "category": "Narracja",
        "language": "pl",
        "avatar_color": "#F59E0B",
        "description": "Głęboki, spokojny, niski polski głos męski idealny do narracji i długich materiałów wideo.",
        "sample_text": "Cześć, jestem Jacek. Ten głos świetnie sprawdzi się w profesjonalnych narracjach i reportażach.",
    },
    {
        "id": "emil",
        "name": "Emil",
        "subtitle": "Spokojny narrator",
        "category": "Dokument",
        "language": "pl",
        "avatar_color": "#38BDF8",
        "description": "Wyważony, dokumentalny polski głos męski o wyraźnej dykcji i spokojnym tempie.",
        "sample_text": "Nazywam się Emil. Przygotuję dla Ciebie klarowną, spokojną narrację do filmów dokumentalnych.",
    },
    {
        "id": "daria",
        "name": "Daria",
        "subtitle": "Ciepły, zapraszający głos",
        "category": "Konwersacyjny",
        "language": "pl",
        "avatar_color": "#FB7185",
        "description": "Ciepły, naturalny polski głos żeński o przyjaznym i rozmownym brzmieniu.",
        "sample_text": "Cześć, tu Daria! Opowiem Twoją historię ciepłym i naturalnym głosem prosto do mikrofonu.",
    },
    {
        "id": "maja",
        "name": "Maja",
        "subtitle": "Dynamiczny styl Shorts",
        "category": "Social Media",
        "language": "pl",
        "avatar_color": "#A855F7",
        "description": "Energiczny, nowoczesny polski głos żeński stworzony pod Shorts, Reels i TikToka.",
        "sample_text": "Hej! Jestem Maja i nadam Twoim krótkim filmom tempo oraz energię, która przyciąga uwagę.",
    },
    {
        "id": "tomasz",
        "name": "Tomasz",
        "subtitle": "Klarowny lektor",
        "category": "Edukacja",
        "language": "pl",
        "avatar_color": "#10B981",
        "description": "Rzeczowy, bardzo wyraźny polski głos edukacyjny do kursów, prezentacji i poradników.",
        "sample_text": "Cześć, jestem Tomasz. Przeprowadzę Twoich widzów krok po kroku przez każdy slajd prezentacji.",
    },
    {
        "id": "karolina",
        "name": "Karolina",
        "subtitle": "Naturalny dialog",
        "category": "Konwersacyjny",
        "language": "pl",
        "avatar_color": "#F97316",
        "description": "Swobodny, naturalny polski głos konwersacyjny do podcastów, komentarzy i vlogów.",
        "sample_text": "Tu Karolina. Brzmię swobodnie i naturalnie, jakbyśmy rozmawiali przy jednej kawie.",
    },
    {
        "id": "piotr",
        "name": "Piotr",
        "subtitle": "Poważny lektor dokumentalny",
        "category": "Dokument",
        "language": "pl",
        "avatar_color": "#6366F1",
        "description": "Autorytatywny, poważny polski głos męski do analiz, historii i materiałów technicznych.",
        "sample_text": "Jestem Piotr. Mój głos doda Twoim analizom powagi, pewności siebie i studyjnej głębi.",
    },
    {
        "id": "anna",
        "name": "Anna",
        "subtitle": "Wyrazista narratorka",
        "category": "Narracja",
        "language": "pl",
        "avatar_color": "#14B8A6",
        "description": "Wyrazisty, czysty polski głos żeński do prezentacji biznesowych, szkoleń i esejów wideo.",
        "sample_text": "Nazywam się Anna. Zadbam o wyraźną intonację i profesjonalny charakter każdego slajdu.",
    },
]

_AVATAR_PALETTE = ["#F59E0B", "#38BDF8", "#FB7185", "#A855F7", "#10B981", "#F97316", "#6366F1", "#14B8A6"]


class VoiceCatalogService:
    """Zarządza biblioteką głosów opartą w 100% na VoiceStudio CLI oraz cache próbek WAV."""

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
        timeout_sec: int = 60,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """Pobiera zapisane głosy z `voicestudio --json voices list` (timeout 60s)."""
        if not shutil.which(cli_cmd):
            return [], f"Brak polecenia '{cli_cmd}' w PATH"

        try:
            res = await asyncio.to_thread(
                subprocess.run,
                [cli_cmd, "--json", "--timeout", str(timeout_sec), "voices", "list"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec + 5,
            )
        except Exception as exc:
            return [], str(exc)

        if res.returncode != 0:
            err = (res.stderr or res.stdout or "").strip() or f"kod wyjścia {res.returncode}"
            return [], err

        return VoiceStudioAudioEngine.parse_voices_json(res.stdout or ""), None

    @classmethod
    async def get_merged_voices(
        cls,
        previews_dir: Path,
        cli_cmd: str = "voicestudio",
    ) -> dict[str, Any]:
        """Łączy głosy z `voicestudio --json voices list` z polskim katalogiem `VOICE_CATALOG`."""
        previews_dir.mkdir(parents=True, exist_ok=True)
        saved_raw, cli_error = await cls.list_saved_voices(cli_cmd=cli_cmd, timeout_sec=60)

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

        for entry in VOICE_CATALOG:
            eid = entry["id"]
            ename = entry["name"]
            matched = saved_by_key.get(ename.lower()) or saved_by_key.get(eid.lower())
            is_saved = matched is not None
            voicestudio_voice = str((matched or {}).get("name") or (matched or {}).get("id") or ename)
            if matched:
                if str(matched.get("name") or "").strip():
                    used_keys.add(str(matched["name"]).strip().lower())
                if str(matched.get("id") or "").strip():
                    used_keys.add(str(matched["id"]).strip().lower())

            merged.append(
                {
                    **entry,
                    "voicestudio_id": str((matched or {}).get("id") or (matched or {}).get("name") or ""),
                    "voicestudio_voice": voicestudio_voice,
                    "saved": is_saved,
                    "source": "voicestudio" if is_saved else "catalog",
                    "preview_url": f"/api/voices/preview/{eid}",
                    "preview_cached": cls._find_valid_cached_preview(previews_dir, cls.safe_voice_id(eid)) is not None,
                }
            )

        # Dopisz własne głosy użytkownika zapisane w VoiceStudio spoza predefiniowanego katalogu
        for idx, item in enumerate(saved_raw):
            name = str(item.get("name") or item.get("id") or "").strip()
            vid = str(item.get("id") or name).strip()
            if not name or name.lower() in used_keys or vid.lower() in used_keys:
                continue
            safe_id = cls.safe_voice_id(vid)
            merged.insert(
                0,
                {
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
                },
            )

        return {
            "categories": VOICE_CATEGORIES,
            "voices": merged,
            "cli_error": cli_error,
        }

    @classmethod
    async def create_voice_from_description(
        cls,
        name: str,
        description: str,
        language: str = "pl",
        cli_cmd: str = "voicestudio",
    ) -> dict[str, Any]:
        """Tworzy nowy głos w VoiceStudio z opisu tekstowego (`voicestudio voices design`)."""
        cls._cli_bin(cli_cmd)
        clean_name = name.strip()
        clean_desc = description.strip()
        if not clean_name or not clean_desc:
            raise ValueError("Podaj nazwę i opis głosu.")

        res = await asyncio.to_thread(
            subprocess.run,
            [
                cli_cmd,
                "--json",
                "--timeout",
                "60",
                "voices",
                "design",
                "--name",
                clean_name,
                "--language",
                language,
                "--description",
                clean_desc,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=70,
        )
        if res.returncode != 0:
            err = (res.stderr or res.stdout or "").strip() or f"kod wyjścia {res.returncode}"
            raise RuntimeError(f"voicestudio voices design: {err}")
        return {"created": True, "name": clean_name, "raw": (res.stdout or "").strip()}

    @classmethod
    async def create_voice_from_audio(
        cls,
        name: str,
        audio_path: Path,
        ref_text: str = "",
        language: str = "pl",
        cli_cmd: str = "voicestudio",
    ) -> dict[str, Any]:
        """Tworzy (klonuje) nowy głos w VoiceStudio z pliku audio (`voicestudio voices clone`)."""
        cls._cli_bin(cli_cmd)
        clean_name = name.strip()
        if not clean_name or not audio_path.exists():
            raise ValueError("Podaj nazwę głosu i poprawny plik audio.")

        cmd = [
            cli_cmd,
            "--json",
            "--timeout",
            "60",
            "voices",
            "clone",
            "--name",
            clean_name,
            "--language",
            language,
            "--audio",
            str(audio_path),
        ]
        if ref_text.strip():
            cmd.extend(["--ref-text", ref_text.strip()])

        res = await asyncio.to_thread(
            subprocess.run,
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=70,
        )
        if res.returncode != 0:
            err = (res.stderr or res.stdout or "").strip() or f"kod wyjścia {res.returncode}"
            raise RuntimeError(f"voicestudio voices clone: {err}")
        return {"created": True, "name": clean_name, "raw": (res.stdout or "").strip()}

    @classmethod
    async def delete_voice(
        cls,
        voice_id: str,
        previews_dir: Path,
        cli_cmd: str = "voicestudio",
    ) -> dict[str, Any]:
        """Usuwa zapisany głos w VoiceStudio (`voicestudio voices delete <id> --yes`) i jego cache próbki."""
        clean_id = (voice_id or "").strip()
        if not clean_id:
            raise ValueError("Podaj ID głosu do usunięcia.")
        cls._cli_bin(cli_cmd)

        res = await asyncio.to_thread(
            subprocess.run,
            [
                cli_cmd,
                "voices",
                "delete",
                clean_id,
                "--yes",
                "--timeout",
                "60",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=70,
        )
        if res.returncode != 0:
            err = (res.stderr or res.stdout or "").strip() or f"kod wyjścia {res.returncode}"
            raise RuntimeError(f"voicestudio voices delete ({clean_id}): {err}")

        if previews_dir.exists():
            safe_id = cls.safe_voice_id(clean_id)
            for ext in (".wav", ".mp3"):
                (previews_dir / f"{safe_id}{ext}").unlink(missing_ok=True)
        return {"ok": True, "deleted_id": clean_id}

    @classmethod
    def _find_valid_cached_preview(cls, previews_dir: Path, safe_id: str) -> Path | None:
        """Zwraca plik próbki (.wav / .mp3) jeśli ma >= 2048 B; mniejsze pliki usuwa automatycznie."""
        for ext in (".wav", ".mp3"):
            cand = previews_dir / f"{safe_id}{ext}"
            if cand.exists():
                if cand.stat().st_size >= 2048:
                    return cand
                cand.unlink(missing_ok=True)
        return None

    @classmethod
    async def get_or_generate_preview(
        cls,
        voice_id: str,
        previews_dir: Path,
        cli_cmd: str = "voicestudio",
    ) -> Path:
        """Zwraca zcache'owany plik .wav/.mp3 (>= 2 KB) lub generuje próbkę przez CLI `voicestudio`."""
        previews_dir.mkdir(parents=True, exist_ok=True)
        safe_id = cls.safe_voice_id(voice_id)
        existing = cls._find_valid_cached_preview(previews_dir, safe_id)
        if existing is not None:
            return existing

        cls._cli_bin(cli_cmd)
        catalog_entry = next((v for v in VOICE_CATALOG if v["id"] == safe_id), None)
        saved_raw, _ = await cls.list_saved_voices(cli_cmd=cli_cmd, timeout_sec=60)
        saved_lookup: dict[str, str] = {}
        first_saved_voice: str | None = None
        for v in saved_raw:
            v_name = str(v.get("name") or "").strip()
            v_id = str(v.get("id") or "").strip()
            resolved = v_name or v_id
            if not resolved:
                continue
            if not first_saved_voice:
                first_saved_voice = resolved
            if v_name:
                saved_lookup[v_name.lower()] = resolved
            if v_id:
                saved_lookup[cls.safe_voice_id(v_id)] = resolved

        target_voice = saved_lookup.get(safe_id) or (
            saved_lookup.get(catalog_entry["name"].lower()) if catalog_entry else None
        )

        # Jeśli profil katalogowy nie istnieje jeszcze w VoiceStudio, spróbuj `voices design`
        # (gdy aktywny silnik to np. OmniVoice bez funkcji design, użyj pierwszego dostępnego głosu z `voices list`)
        if not target_voice and catalog_entry:
            try:
                await cls.create_voice_from_description(
                    name=catalog_entry["name"],
                    description=catalog_entry["description"],
                    language=catalog_entry.get("language", "pl"),
                    cli_cmd=cli_cmd,
                )
                target_voice = catalog_entry["name"]
            except Exception as design_err:
                print(
                    f"[VoicesCatalog] `voicestudio voices design` nie powiodło się ({design_err}) "
                    f"— fallback na pierwszy zapisany głos VoiceStudio: {first_saved_voice}"
                )
                if first_saved_voice:
                    target_voice = first_saved_voice
                else:
                    raise RuntimeError(
                        f"`voicestudio voices design` nie powiodło się ({design_err}), "
                        "a lista zapisanych głosów VoiceStudio jest pusta."
                    ) from design_err

        if not target_voice:
            target_voice = first_saved_voice or voice_id.strip()

        sample_text = (
            catalog_entry["sample_text"]
            if catalog_entry
            else f"Cześć, jestem {target_voice}. Tak brzmi mój głos w studiu VoiceStudio."
        )
        profile_speed = float((catalog_entry or {}).get("speed", 1.0))
        out_wav = previews_dir / f"{safe_id}.wav"

        res = await asyncio.to_thread(
            subprocess.run,
            [
                cli_cmd,
                "speak",
                "--voice",
                target_voice,
                "--language",
                "pl",
                "--speed",
                f"{max(0.5, min(2.0, profile_speed)):.2f}",
                "--timeout",
                "120",
                "--overwrite",
                "-o",
                str(out_wav),
                "--",
                sample_text,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=130,
        )
        valid_out = cls._find_valid_cached_preview(previews_dir, safe_id)
        if res.returncode != 0 or valid_out is None:
            for ext in (".wav", ".mp3"):
                cand = previews_dir / f"{safe_id}{ext}"
                if cand.exists() and cand.stat().st_size < 2048:
                    cand.unlink(missing_ok=True)
            err = (res.stderr or res.stdout or "").strip() or f"kod wyjścia {res.returncode}"
            raise RuntimeError(f"voicestudio speak ({target_voice}): {err}")

        return valid_out
