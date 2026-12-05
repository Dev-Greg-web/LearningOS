"""
Cel pliku:
    Automatyczny importer polskich głosów do VoiceStudio CLI (`voicestudio voices clone`):
    wyszukuje polskie materiały wideo na YouTube (> 5 min) przez `python -m yt_dlp`,
    pobiera 8-sekundowe fragmenty ze środka nagrania (`*00:02:15-00:02:23`),
    konwertuje je przez FFmpeg do formatu mono 24000 Hz WAV z filtrem `loudnorm`
    w katalogu `temp_voices/` i klonuje kolejne profile `AutoVoice_<nr>`.

Format danych wejściowych:
    - Argumenty CLI: liczba głosów `--count` (domyślnie 10), lista zapytań `--queries`,
      prefiks nazwy `--prefix`, język `--language`, wycinek `--section`, minimalna długość
      filmu `--min-duration` (domyślnie 300 s).

Format danych wyjściowych:
    - Nowe profile głosowe zarejestrowane w VoiceStudio (`voicestudio voices clone`),
      pliki tymczasowe WAV w `temp_voices/` oraz wyczyszczony cache `static/voice_previews/*`.

Klucze używane z `config.json`:
    - Brak bezpośredniego odczytu `config.json` (parametry przekazywane przez flagi CLI).
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Sequence

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from engines.audio.voicestudio_engine import VoiceStudioAudioEngine

DEFAULT_QUERIES: list[str] = [
    "polski podcast",
    "wywiad technologia",
    "recenzja",
    "komentarz",
]


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parsuje argumenty linii poleceń skryptu automatycznego importu głosów."""
    parser = argparse.ArgumentParser(
        description="Automatycznie pobiera próbki polskich głosów z YouTube i klonuje je w VoiceStudio.",
    )
    parser.add_argument(
        "-n",
        "--count",
        type=int,
        default=10,
        help="Docelowa liczba nowych głosów do zaimportowania (domyślnie: 10).",
    )
    parser.add_argument(
        "-q",
        "--queries",
        nargs="+",
        default=list(DEFAULT_QUERIES),
        help="Lista zapytań wyszukiwania YouTube.",
    )
    parser.add_argument(
        "--prefix",
        default="AutoVoice",
        help="Prefiks nazwy klonowanych głosów (domyślnie: AutoVoice).",
    )
    parser.add_argument(
        "--language",
        default="Polish",
        help="Język przekazywany do `voicestudio voices clone --language` (domyślnie: Polish).",
    )
    parser.add_argument(
        "--section",
        default="*00:02:15-00:02:23",
        help="Zakres czasowy wycinka z YouTube dla yt-dlp (domyślnie: *00:02:15-00:02:23).",
    )
    parser.add_argument(
        "--min-duration",
        type=int,
        default=300,
        help="Minimalna długość filmu na YouTube w sekundach (domyślnie: 300).",
    )
    parser.add_argument(
        "--temp-dir",
        type=Path,
        default=ROOT_DIR / "temp_voices",
        help="Folder tymczasowy na pobrane fragmenty i WAV.",
    )
    parser.add_argument(
        "--previews-dir",
        type=Path,
        default=ROOT_DIR / "static" / "voice_previews",
        help="Katalog cache próbek audio czyszczony po zakończeniu importu.",
    )
    parser.add_argument(
        "--cli",
        default="voicestudio",
        help="Polecenie CLI VoiceStudio (domyślnie: voicestudio).",
    )
    return parser.parse_args(argv)


def list_existing_voice_names(cli_cmd: str = "voicestudio") -> set[str]:
    """Zwraca zbiór nazw i ID głosów już zapisanych w VoiceStudio (małe litery)."""
    if not shutil.which(cli_cmd):
        return set()
    try:
        res = subprocess.run(
            [cli_cmd, "voices", "list", "--json", "--timeout", "60"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=65,
        )
        if res.returncode != 0:
            return set()
        items = VoiceStudioAudioEngine.parse_voices_json(res.stdout or "")
        names: set[str] = set()
        for item in items:
            for key in ("name", "id"):
                val = str(item.get(key) or "").strip()
                if val:
                    names.add(val.lower())
        return names
    except Exception:
        return set()


def search_youtube_candidates(
    query: str,
    max_results: int = 12,
    min_duration: int = 300,
) -> list[dict[str, Any]]:
    """Wyszukuje na YouTube filmy dłuższe niż `min_duration` sekund za pomocą `yt_dlp`."""
    cmd = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--flat-playlist",
        "--dump-json",
        f"ytsearch{max_results}:{query}",
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
    )
    if res.returncode != 0 and not (res.stdout or "").strip():
        err = (res.stderr or "").strip() or f"kod wyjścia {res.returncode}"
        raise RuntimeError(f"yt_dlp ytsearch nie powiodło się dla '{query}': {err}")

    candidates: list[dict[str, Any]] = []
    for line in (res.stdout or "").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        vid = str(item.get("id") or "").strip()
        dur = item.get("duration")
        if not vid or not isinstance(dur, (int, float)) or float(dur) <= float(min_duration):
            continue
        candidates.append(
            {
                "id": vid,
                "title": str(item.get("title") or vid).strip(),
                "duration": float(dur),
                "url": f"https://www.youtube.com/watch?v={vid}",
            }
        )
    return candidates


def download_audio_section(
    video_id: str,
    temp_dir: Path,
    section: str = "*00:02:15-00:02:23",
) -> Path:
    """Pobiera wyłącznie wskazany fragment audio z filmu YouTube do `temp_dir`."""
    temp_dir.mkdir(parents=True, exist_ok=True)
    for stale in temp_dir.glob(f"raw_{video_id}.*"):
        stale.unlink(missing_ok=True)

    output_tpl = temp_dir / f"raw_{video_id}.%(ext)s"
    cmd = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--no-playlist",
        "-f",
        "bestaudio/best",
        "--download-sections",
        section,
        "--force-keyframes-at-cuts",
        "-o",
        str(output_tpl),
        f"https://www.youtube.com/watch?v={video_id}",
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    if res.returncode != 0:
        err = (res.stderr or res.stdout or "").strip() or f"kod wyjścia {res.returncode}"
        raise RuntimeError(f"Błąd pobierania fragmentu ({video_id}): {err}")

    matches = sorted(
        p for p in temp_dir.glob(f"raw_{video_id}.*") if p.is_file() and not p.name.endswith(".part")
    )
    if not matches:
        raise FileNotFoundError(f"yt_dlp nie utworzyło pliku wyjściowego dla {video_id}.")
    return matches[0]


def convert_to_wav_24k_mono(input_path: Path, output_wav: Path) -> Path:
    """Konwertuje pobrany wycinek audio przez FFmpeg do mono 24000 Hz WAV z filtrem `loudnorm`."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise FileNotFoundError("Nie znaleziono programu `ffmpeg` w PATH.")

    output_wav.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(input_path),
        "-ac",
        "1",
        "-ar",
        "24000",
        "-af",
        "loudnorm",
        "-c:a",
        "pcm_s16le",
        str(output_wav),
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    if res.returncode != 0:
        err = (res.stderr or res.stdout or "").strip() or f"kod wyjścia {res.returncode}"
        raise RuntimeError(f"FFmpeg błąd konwersji ({input_path.name}): {err}")
    if not output_wav.exists() or output_wav.stat().st_size < 2048:
        raise RuntimeError(f"Plik wynikowy WAV jest pusty lub uszkodzony: {output_wav.name}")
    return output_wav


def clone_voice_in_voicestudio(
    cli_cmd: str,
    name: str,
    language: str,
    wav_path: Path,
) -> None:
    """Klonuje głos w VoiceStudio CLI (`voicestudio voices clone`)."""
    if not shutil.which(cli_cmd):
        raise FileNotFoundError(f"Brak polecenia '{cli_cmd}' w PATH.")

    cmd = [
        cli_cmd,
        "voices",
        "clone",
        "--name",
        name,
        "--language",
        language,
        "--audio",
        str(wav_path),
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )
    if res.returncode != 0:
        err = (res.stderr or res.stdout or "").strip() or f"kod wyjścia {res.returncode}"
        raise RuntimeError(f"voicestudio voices clone ({name}): {err}")


def clear_voice_previews(previews_dir: Path) -> int:
    """Usuwa wszystkie zcache'owane pliki próbek z `static/voice_previews/*`."""
    if not previews_dir.exists():
        return 0
    removed = 0
    for item in previews_dir.iterdir():
        if item.is_file():
            item.unlink(missing_ok=True)
            removed += 1
    return removed


def _next_voice_name(prefix: str, used_names: set[str], start_idx: int) -> tuple[str, int]:
    idx = max(1, start_idx)
    while True:
        candidate = f"{prefix}_{idx:02d}"
        if candidate.lower() not in used_names:
            return candidate, idx + 1
        idx += 1


def main(argv: Sequence[str] | None = None) -> int:
    """Uruchamia automatyczne wyszukiwanie, konwersję i klonowanie polskich głosów z YouTube."""
    args = parse_args(argv)
    target_count = max(1, int(args.count))
    temp_dir: Path = args.temp_dir
    previews_dir: Path = args.previews_dir
    temp_dir.mkdir(parents=True, exist_ok=True)

    print(
        f"[AutoImport] Start importu: cel={target_count} głosów, "
        f"zapytania={args.queries}, sekcja={args.section}"
    )

    used_names = list_existing_voice_names(args.cli)
    print(f"[AutoImport] Wykryto {len(used_names)} istniejących wpisów w VoiceStudio.")

    per_query_limit = max(8, target_count * 2)
    pools: list[list[dict[str, Any]]] = []
    seen_video_ids: set[str] = set()

    for query in args.queries:
        print(f"[AutoImport] Szukam na YouTube (> {args.min_duration}s): '{query}'...")
        try:
            items = search_youtube_candidates(
                query=query,
                max_results=per_query_limit,
                min_duration=args.min_duration,
            )
            unique_items = []
            for entry in items:
                if entry["id"] not in seen_video_ids:
                    seen_video_ids.add(entry["id"])
                    unique_items.append(entry)
            pools.append(unique_items)
            print(f"[AutoImport]   -> znaleziono {len(unique_items)} unikalnych filmów > {args.min_duration}s.")
        except Exception as exc:
            print(f"[AutoImport]   -> pomijam zapytanie '{query}' (błąd: {exc})")

    imported = 0
    next_idx = 1

    try:
        # Przeplataj kandydatów ze wszystkich zapytań (round-robin), aby głosy były różnorodne
        while imported < target_count and any(pools):
            for pool in list(pools):
                if imported >= target_count:
                    break
                if not pool:
                    continue
                cand = pool.pop(0)
                vid = cand["id"]
                title = cand["title"]
                voice_name, next_idx = _next_voice_name(args.prefix, used_names, next_idx)

                print(f"[AutoImport] ({imported + 1}/{target_count}) Pobieram fragment '{title[:55]}' [{vid}]...")
                raw_audio: Path | None = None
                try:
                    raw_audio = download_audio_section(vid, temp_dir=temp_dir, section=args.section)
                    wav_path = temp_dir / f"{voice_name}.wav"
                    convert_to_wav_24k_mono(raw_audio, wav_path)
                    print(f"[AutoImport] Klonuję w VoiceStudio jako '{voice_name}' ({args.language})...")
                    clone_voice_in_voicestudio(
                        cli_cmd=args.cli,
                        name=voice_name,
                        language=args.language,
                        wav_path=wav_path,
                    )
                    used_names.add(voice_name.lower())
                    imported += 1
                    print(f"[AutoImport] OK: dodano '{voice_name}' ({imported}/{target_count}).")
                except Exception as exc:
                    print(f"[AutoImport] Pominięto '{vid}' ({exc})")
                finally:
                    if raw_audio is not None and raw_audio.exists():
                        raw_audio.unlink(missing_ok=True)
            pools = [p for p in pools if p]
    finally:
        cleared = clear_voice_previews(previews_dir)
        print(f"[AutoImport] Wyczyszczono cache próbek ({cleared} plików) w {previews_dir}.")

    print(f"[AutoImport] Zakończono: zaimportowano {imported}/{target_count} głosów.")
    return 0 if imported > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
