"""
Cel pliku:
    Klient konta ElevenLabs API (Free Tier): pobieranie darmowych głosów z `/v1/voices`
    (z odfiltrowaniem płatnych głosów `professional`), sprawdzanie salda kredytów
    (`/v1/user/subscription`) oraz budowanie wpisów katalogu lektorów.

Format danych wejściowych:
    Klucz API ElevenLabs (`str`), słownik `config.json` oraz katalog próbek `assets/voice_previews/`.

Format danych wyjściowych:
    Lista darmowych głosów konta, słownik salda kredytów oraz znormalizowane wpisy katalogowe.

Klucze używane z `config.json`:
    `audio.elevenlabs.api_key`, `audio.elevenlabs.custom_voices`.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable

import httpx

ELEVENLABS_VOICES_URL = "https://api.elevenlabs.io/v1/voices"
ELEVENLABS_SUBSCRIPTION_URL = "https://api.elevenlabs.io/v1/user/subscription"

ELEVENLABS_MODELS: dict[str, str] = {
    "eleven_flash_v2_5": "Flash v2.5 (0.5 kredytu/znak — do 20 000 znaków/mies.)",
    "eleven_multilingual_v2": "Multilingual v2 (najwyższa jakość — 10 000 znaków/mies.)",
}

_ACCOUNT_VOICES_CACHE: dict[str, tuple[float, list[dict[str, Any]], int]] = {}
_CACHE_TTL_SEC = 60.0


def clear_elevenlabs_voices_cache() -> None:
    """Czyści pamięć podręczną listy głosów z konta ElevenLabs."""
    _ACCOUNT_VOICES_CACHE.clear()


async def fetch_account_voices(api_key: str, timeout_sec: float = 5.0) -> tuple[list[dict[str, Any]], int]:
    """Pobiera darmowe głosy z `GET /v1/voices`, pomijając głosy `professional` zablokowane w Free Tier."""
    key = (api_key or "").strip()
    if not key:
        return [], 0

    now = time.monotonic()
    cached = _ACCOUNT_VOICES_CACHE.get(key)
    if cached and (now - cached[0]) < _CACHE_TTL_SEC:
        return [dict(v) for v in cached[1]], cached[2]

    try:
        async with httpx.AsyncClient(timeout=timeout_sec) as client:
            resp = await client.get(ELEVENLABS_VOICES_URL, headers={"xi-api-key": key})
        if resp.status_code >= 400:
            return [], 0
        raw_voices = resp.json().get("voices") or []
    except Exception:
        return [], 0

    free_voices: list[dict[str, Any]] = []
    skipped_professional = 0
    for item in raw_voices:
        if not isinstance(item, dict):
            continue
        vid = str(item.get("voice_id") or "").strip()
        if not vid:
            continue
        cat = str(item.get("category") or "premade").strip().lower()
        if cat == "professional":
            skipped_professional += 1
            continue
        free_voices.append({
            "voice_id": vid,
            "name": str(item.get("name") or vid).strip(),
            "category": cat,
            "labels": item.get("labels") if isinstance(item.get("labels"), dict) else {},
        })

    _ACCOUNT_VOICES_CACHE[key] = (now, [dict(v) for v in free_voices], skipped_professional)
    return free_voices, skipped_professional


async def fetch_subscription(api_key: str, timeout_sec: float = 8.0) -> dict[str, Any]:
    """Pobiera stan darmowych kredytów z `GET /v1/user/subscription`."""
    key = (api_key or "").strip()
    if not key:
        raise ValueError("Brak klucza ElevenLabs API Key.")

    async with httpx.AsyncClient(timeout=timeout_sec) as client:
        resp = await client.get(ELEVENLABS_SUBSCRIPTION_URL, headers={"xi-api-key": key})
    if resp.status_code >= 400:
        detail = resp.text.strip()[:240]
        raise RuntimeError(f"ElevenLabs API HTTP {resp.status_code}: {detail}")

    data = resp.json() if resp.content else {}
    used = int(data.get("character_count") or 0)
    limit = int(data.get("character_limit") or 10000)
    remaining = max(0, limit - used)
    tier = str(data.get("tier") or "free")
    label = f"Pozostało: {remaining:,} / {limit:,} kredytów".replace(",", " ")
    return {
        "ok": True,
        "tier": tier,
        "character_count": used,
        "character_limit": limit,
        "remaining": remaining,
        "label": label,
    }


def build_elevenlabs_catalog_entries(
    config: dict[str, Any] | None,
    account_voices: list[dict[str, Any]],
    previews_dir: Path,
    safe_id_fn: Callable[[str], str],
    find_preview_fn: Callable[[Path, str], Path | None],
    avatar_palette: list[str],
) -> list[dict[str, Any]]:
    """Łączy `custom_voices` i darmowe głosy konta ElevenLabs do formatu katalogu lektorów."""
    raw_custom = (config or {}).get("audio", {}).get("elevenlabs", {}).get("custom_voices", [])
    combined: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for item in [*(raw_custom or []), *(account_voices or [])]:
        if not isinstance(item, dict):
            continue
        vid = str(item.get("voice_id") or "").strip()
        if not vid or vid.lower() in seen_ids:
            continue
        seen_ids.add(vid.lower())
        combined.append(item)

    entries: list[dict[str, Any]] = []
    for idx, item in enumerate(combined):
        raw_vid = str(item.get("voice_id") or "").strip()
        name = str(item.get("name") or raw_vid).strip()
        el_id = f"el_{raw_vid}"
        safe_el_id = safe_id_fn(el_id)
        entries.append({
            "id": el_id,
            "elevenlabs_voice_id": raw_vid,
            "name": name,
            "subtitle": f"ElevenLabs Free ({raw_vid})",
            "category": str(item.get("category") or "Narracja") if item.get("category") not in ("premade", "generated", "cloned") else "Narracja",
            "language": "pl",
            "avatar_color": avatar_palette[(idx + 2) % len(avatar_palette)],
            "description": f"Darmowy głos ElevenLabs API (Voice ID: {raw_vid}).",
            "sample_text": f"Cześć, jestem {name}. To jest próbka mojego głosu z ElevenLabs API.",
            "voicestudio_id": f"elevenlabs:{raw_vid}",
            "voicestudio_voice": f"elevenlabs:{raw_vid}",
            "saved": True,
            "source": "elevenlabs",
            "preview_url": f"/api/voices/preview/{el_id}",
            "preview_cached": find_preview_fn(previews_dir, safe_el_id) is not None,
        })
    return entries
