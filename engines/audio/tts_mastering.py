"""
Cel pliku:
    Normalizacja polskiego tekstu pod kątem naturalnej prozodii TTS (jednostki, wzory,
    wersaliki, wiek, interpunkcja) oraz studyjny mastering audio przez FFmpeg.

Format danych wejściowych:
    Surowy tekst kwestii/slajdu (`str`) oraz ścieżka do pliku audio (`Path`).

Format danych wyjściowych:
    Znormalizowany tekst (`str`) oraz zmasterowany plik WAV 48000 Hz Stereo (`Path`).

Klucze używane z `config.json`:
    `audio.voicestudio.mastering_enabled`.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

PRONUNCIATION_MAP: dict[str, str] = {
    r"\bRiffle\s+Stacking\b": "Rifl Staking",
    r"\bZarrow\s+Shuffle\b": "Zarou Szafl",
    r"\bZarrow\b": "Zarou",
    r"\bSteve['’]a\s+Forte\b": "Stiwa Forte",
    r"\bSteve\s+Forte\b": "Stiw Forte",
    r"\bHenri\s+Decremps(?:a)?\b": "Ąri Dekrą",
    r"\bS\.W\.\s*Erdnase(?:a)?\b": "Es Wu Erdnejz",
    r"\bErdnase(?:a)?\b": "Erdnejz",
}

_UNIT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bkg\s*/\s*m(?:\^3|³|3)\b", re.IGNORECASE), "kilogramów na metr sześcienny"),
    (re.compile(r"\bg\s*/\s*cm(?:\^3|³|3)\b", re.IGNORECASE), "gramów na centymetr sześcienny"),
    (re.compile(r"\bN\s*/\s*kg\b"), "niutonów na kilogram"),
    (re.compile(r"\bN\s*/\s*m(?:\^2|²|2)\b"), "niutonów na metr kwadratowy"),
    (re.compile(r"\bm\s*/\s*s(?:\^2|²|2)\b"), "metrów na sekundę kwadrat"),
    (re.compile(r"\bm\s*/\s*s\b"), "metrów na sekundę"),
    (re.compile(r"\bkm\s*/\s*h\b", re.IGNORECASE), "kilometrów na godzinę"),
    (re.compile(r"\bcm(?:\^3|³)\b", re.IGNORECASE), "centymetrów sześciennych"),
    (re.compile(r"\bdm(?:\^3|³)\b", re.IGNORECASE), "decymetrów sześciennych"),
    (re.compile(r"\bmm(?:\^3|³)\b", re.IGNORECASE), "milimetrów sześciennych"),
    (re.compile(r"\bm(?:\^3|³)\b", re.IGNORECASE), "metrów sześciennych"),
    (re.compile(r"\bcm(?:\^2|²)\b", re.IGNORECASE), "centymetrów kwadratowych"),
    (re.compile(r"\bm(?:\^2|²)\b", re.IGNORECASE), "metrów kwadratowych"),
    (re.compile(r"°\s*C\b"), "stopni Celsjusza"),
    (re.compile(r"\bhPa\b"), "hektopaskali"),
    (re.compile(r"\bkPa\b"), "kilopaskali"),
    (re.compile(r"\bPa\b"), "paskali"),
    (re.compile(r"\bF(?:_wyp|_w|wyp|w|ᵥ)\b"), "ef wu"),
    (re.compile(r"\bF(?:_c|c)\b"), "ef ce"),
    (re.compile(r"\bF(?:_g|g)\b"), "ef gie"),
    (re.compile(r"\bF(?:_t|t)\b"), "ef te"),
    (re.compile(r"\bF(?:_s|s)\b"), "ef es"),
    (re.compile(r"\bF(?:_n|n)\b"), "ef en"),
    (re.compile(r"\bV(?:_z|z)\b"), "vau zanurzone"),
    (re.compile(r"\bd(?:_c|c)\b"), "de cieczy"),
    (re.compile(r"ρ"), " ro "),
    (re.compile(r"Δ"), " delta "),
    (re.compile(r"π"), " pi "),
    (re.compile(r"Ω"), " omów "),
    (re.compile(r"≈"), " około "),
    (re.compile(r"="), " równa się "),
    (re.compile(r"(?<=\w)\s*[×·]\s*(?=\w)"), " razy "),
]

_ABBREV_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bnp\.", re.IGNORECASE), "na przykład"),
    (re.compile(r"\bitd\.", re.IGNORECASE), "i tak dalej"),
    (re.compile(r"\bok\.", re.IGNORECASE), "około"),
    (re.compile(r"\btzn\.", re.IGNORECASE), "to znaczy"),
]

_AGE_STEMS = {
    1: "jedno", 2: "dwu", 3: "trzy", 4: "cztero", 5: "pięcio", 6: "sześcio", 7: "siedmio",
    8: "ośmio", 9: "dziewięcio", 10: "dziesięcio", 11: "jedenasto", 12: "dwunasto",
    13: "trzynasto", 14: "czternasto", 15: "piętnasto", 16: "szesnasto", 17: "siedemnasto",
    18: "osiemnasto", 19: "dziewiętnasto", 20: "dwudziesto", 30: "trzydziesto",
    40: "czterdziesto", 50: "pięćdziesięcio", 60: "sześćdziesięcio",
    70: "siedemdziesięcio", 80: "osiemdziesięcio", 90: "dziewięćdziesięcio",
}


def _age_prefix(num: int) -> str:
    if num in _AGE_STEMS:
        return _AGE_STEMS[num]
    tens, ones = (num // 10) * 10, num % 10
    if tens in _AGE_STEMS and ones in _AGE_STEMS:
        return f"{_AGE_STEMS[tens]}{_AGE_STEMS[ones]}"
    return str(num)


def _replace_age_expr(match: re.Match[str]) -> str:
    num = int(match.group(1))
    suffix = match.group(2).lower()
    if 1 <= num <= 99:
        return f"{_age_prefix(num)}{suffix}"
    return match.group(0)


def _normalize_all_caps_segment(segment: str) -> str:
    letters = [ch for ch in segment if ch.isalpha()]
    if len(letters) < 4:
        return segment
    upper_ratio = sum(1 for ch in letters if ch.isupper()) / len(letters)
    if upper_ratio < 0.70:
        return segment
    lowered = segment.lower()
    for idx, ch in enumerate(lowered):
        if ch.isalpha():
            return lowered[:idx] + ch.upper() + lowered[idx + 1 :]
    return lowered


def normalize_polish_tts_text(raw_text: str) -> str:
    """Normalizuje tekst pod polską prozodią TTS (wersaliki, wzory, jednostki, wiek, interpunkcja)."""
    text = (raw_text or "").strip()
    if not text:
        return "Slajd prezentacji."

    text = re.sub(r"(?:^|(?<=[.!?]\s))[A-ZĄĆĘŁŃÓŚŹŻ],\s+", "", text)
    text = text.replace(";", ", ")
    text = re.sub(r"\s+", " ", text).strip()

    sentences = re.split(r"(?<=[.!?,;])\s+|(?<=;)", text)
    text = " ".join(_normalize_all_caps_segment(s.strip()) for s in sentences if s.strip())

    text = re.sub(r"\b(\d{1,2})-(letni[aey]?|letniego|letniej|letnich|letnim|letnimi)\b", _replace_age_expr, text, flags=re.IGNORECASE)
    for pattern, replacement in _ABBREV_PATTERNS:
        text = pattern.sub(replacement, text)
    for pattern, replacement in _UNIT_PATTERNS:
        text = pattern.sub(f" {replacement} ", text)
    for pattern, replacement in PRONUNCIATION_MAP.items():
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    text = re.sub(r"\s+([,.!?;:])", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    if text and text[-1] not in ".!?":
        text += "."
    return text


def master_voice_ffmpeg(
    input_path: Path,
    output_path: Path | None = None,
    enabled: bool = True,
) -> Path:
    """Przepuszcza surowy głos VoiceStudio przez łańcuch filtrów FFmpeg (ciepłe, studyjne brzmienie 48kHz stereo)."""
    target_out = output_path or input_path
    if not enabled or not input_path.exists():
        return input_path
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return input_path

    tmp_out = target_out.with_name(f"{target_out.stem}.master_tmp.wav")
    af_chain = (
        "highpass=f=80,"
        "equalizer=f=160:width_type=h:width=120:g=2.5,"
        "equalizer=f=3200:width_type=h:width=800:g=-2.0,"
        "acompressor=threshold=-18dB:ratio=2.5:attack=15:release=120,"
        "aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo"
    )
    cmd = [
        ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(input_path.resolve()),
        "-af", af_chain,
        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le",
        str(tmp_out.resolve()),
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if res.returncode == 0 and tmp_out.exists() and tmp_out.stat().st_size > 2048:
            os.replace(str(tmp_out), str(target_out))
            return target_out
    except Exception:
        pass
    tmp_out.unlink(missing_ok=True)
    return input_path
