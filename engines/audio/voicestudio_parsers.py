"""
Cel pliku:
    Stałe głosów VoiceStudio, rozwiązywanie ID lektora oraz parsery wyjścia JSON/TSV CLI `voicestudio`.

Format danych wejściowych:
    Surowe wyjście `voicestudio voices list` (JSON/TSV/tabela) lub nazwa/ID głosu.

Format danych wyjściowych:
    Lista słowników głosów oraz znormalizowane 8-znakowe ID głosu VoiceStudio.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable

DEFAULT_POLISH_VOICE_ID = "53a45846"

FALLBACK_VOICESTUDIO_VOICES: list[dict[str, str]] = [
    {"id": "ac40cdf6", "name": "Natalia", "language": "Polish", "kind": "clone"},
    {"id": "ebe9e232", "name": "Bartek", "language": "Polish", "kind": "clone"},
    {"id": "6ba08ea7", "name": "Ola", "language": "Polish", "kind": "clone"},
    {"id": "e92f7e3f", "name": "Kuba", "language": "Polish", "kind": "clone"},
    {"id": "53a45846", "name": "Marek", "language": "Polish", "kind": "clone"},
    {"id": "d77572db", "name": "Zuzanna", "language": "Polish", "kind": "clone"},
    {"id": "71567259", "name": "Lektor 2", "language": "Polish", "kind": "clone"},
    {"id": "aad2554b", "name": "Lektor 1", "language": "Polish", "kind": "clone"},
    {"id": "04279f83", "name": "Polish Explainer", "language": "Polish", "kind": "design"},
    {"id": "91f28acb", "name": "Polish Narrator", "language": "Polish", "kind": "design"},
]


def resolve_voicestudio_voice_id(
    voice_input: str | None,
    voices: list[dict[str, Any]] | None = None,
    log_cb: Callable[[str], None] | None = None,
) -> str:
    """Zamienia nazwę, ID lub pusty/stary głos na istniejące 8-znakowe ID z bazy VoiceStudio."""
    voice_list = [dict(v) for v in (voices or []) if isinstance(v, dict) and str(v.get("id") or "").strip()]
    if not voice_list:
        voice_list = [dict(v) for v in FALLBACK_VOICESTUDIO_VOICES]

    candidate = (voice_input or "").strip()
    if candidate and candidate.lower() not in ("auto", "pl_default", "default"):
        for item in voice_list:
            vid = str(item.get("id") or "").strip()
            if vid.lower() == candidate.lower():
                return vid
        for item in voice_list:
            vname = str(item.get("name") or "").strip()
            vid = str(item.get("id") or "").strip()
            if vname and vname.lower() == candidate.lower() and vid:
                if log_cb:
                    log_cb(f"[VoiceStudio CLI] Zmapowano nazwę głosu „{candidate}” -> ID {vid}.")
                return vid
        if log_cb:
            log_cb(
                f"[VoiceStudio CLI] Głos „{candidate}” nie istnieje w aktualnej bazie VoiceStudio — "
                "wybieram domyślny polski głos."
            )

    for item in voice_list:
        if str(item.get("id") or "").strip().lower() == DEFAULT_POLISH_VOICE_ID.lower():
            vid = str(item["id"]).strip()
            vname = str(item.get("name") or "Marek").strip()
            if log_cb:
                log_cb(f"[VoiceStudio CLI] Wybrano domyślny polski głos: {vname} (ID: {vid}).")
            return vid

    for item in voice_list:
        lang = str(item.get("language") or "").strip().lower()
        if "polish" in lang or lang in ("pl", "pl-pl", "polski"):
            vid = str(item["id"]).strip()
            vname = str(item.get("name") or vid).strip()
            if log_cb:
                log_cb(f"[VoiceStudio CLI] Wybrano pierwszy polski głos: {vname} (ID: {vid}).")
            return vid

    first = voice_list[0]
    vid = str(first["id"]).strip()
    vname = str(first.get("name") or vid).strip()
    if log_cb:
        log_cb(f"[VoiceStudio CLI] Wybrano pierwszy dostępny głos: {vname} (ID: {vid}).")
    return vid


def parse_voices_json_payload(raw_json: str) -> list[dict[str, Any]]:
    """Parsuje wyjście JSON z `voicestudio voices list --json`."""
    text = (raw_json or "").strip()
    if not text:
        return []
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return []

    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("voices", "items", "data", "results"):
            val = payload.get(key)
            if isinstance(val, list):
                return [item for item in val if isinstance(item, dict)]
    return []


def parse_voices_cli_text(raw_output: str) -> list[dict[str, str]]:
    """Parsuje wyjście `voicestudio voices list` (JSON/TSV/tabela) do {id, name, language, kind}."""
    text = (raw_output or "").strip()
    if not text:
        return []

    json_items = parse_voices_json_payload(text)
    parsed: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    if json_items:
        for item in json_items:
            vid = str(item.get("id") or "").strip()
            name = str(item.get("name") or vid).strip()
            if not vid:
                continue
            key = vid.lower()
            if key in seen_ids:
                continue
            seen_ids.add(key)
            parsed.append(
                {
                    "id": vid,
                    "name": name or vid,
                    "language": str(item.get("language") or "Polish").strip() or "Polish",
                    "kind": str(item.get("kind") or item.get("type") or "clone").strip() or "clone",
                }
            )
        return parsed

    for line in text.splitlines():
        raw_line = line.strip()
        if not raw_line or set(raw_line) <= {"-", "=", "|", "+", " "}:
            continue
        if "\t" in line:
            cols = [c.strip() for c in line.split("\t")]
        elif "|" in raw_line:
            cols = [c.strip() for c in raw_line.strip("|").split("|")]
        else:
            cols = [c.strip() for c in re.split(r"\s{2,}", raw_line) if c.strip()]

        if len(cols) < 2:
            continue
        vid = cols[0].strip()
        name = cols[1].strip()
        if not vid or vid.lower() in ("id", "voice_id") or not re.fullmatch(r"[a-zA-Z0-9_-]{4,32}", vid):
            continue
        key = vid.lower()
        if key in seen_ids:
            continue
        seen_ids.add(key)
        language = (cols[2].strip() if len(cols) >= 3 and cols[2].strip() else "Polish")
        kind = (cols[3].strip() if len(cols) >= 4 and cols[3].strip() else "clone")
        parsed.append(
            {
                "id": vid,
                "name": name or vid,
                "language": language,
                "kind": kind,
            }
        )
    return parsed
