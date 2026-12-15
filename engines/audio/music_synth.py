"""
Cel pliku:
    Wektoryzowany syntezator (`numpy` + `wave`) 5 wielowarstwowych, bezszwowych podkładów
    muzycznych 48000 Hz Stereo 16-bit WAV (32s z 2s crossfadem pętli), bez modeli AI.

Format danych wejściowych:
    - `preset_id` (`str`): klucz z `MUSIC_PRESETS` lub `"all"`.
    - `music_dir` (`Path`): docelowy katalog `music/`.
    - `force` (`bool`): czy nadpisywać istniejące pliki `.wav`.

Format danych wyjściowych:
    - `generate_music_preset(...) -> Path`: ścieżka wygenerowanego pliku `.wav` (32s, 48 kHz Stereo).
    - `ensure_default_music_presets(...) -> list[str]`: nazwy wygenerowanych plików brakujących presetów.

Klucze używane z `config.json`:
    - Brak bezpośrednich odczytów; ścieżka `paths.music_dir` przekazywana z routera/startu aplikacji.
"""

from __future__ import annotations

import wave
from pathlib import Path
from typing import Any

import numpy as np

SAMPLE_RATE = 48000
LOOP_SECONDS = 32.0
CROSSFADE_SECONDS = 2.0

MUSIC_PRESETS: dict[str, dict[str, Any]] = {
    "cinematic_ambient": {
        "filename": "cinematic_ambient.wav",
        "label": "Cinematic Minimal Ambient",
        "description": "Głębokie pady Am – F – C – G (72 BPM), spokojny dokument i nauka.",
        "bpm": 72.0,
        "chords": [
            [220.00, 261.63, 329.63, 392.00],  # Am7
            [174.61, 220.00, 261.63, 329.63],  # Fmaj7
            [130.81, 164.81, 196.00, 246.94],  # Cmaj7
            [196.00, 246.94, 293.66, 392.00],  # G6
        ],
        "bass": [55.00, 87.31, 65.41, 98.00],
        "arp_mode": "gentle",
        "rhythm": "soft",
        "vinyl_noise": 0.0,
        "lpf_cutoff": 1450.0,
    },
    "study_lofi_pad": {
        "filename": "study_lofi_pad.wav",
        "label": "Clean Study Lo-Fi",
        "description": "Ciepłe akordy Rhodes Dm7 – G7 – Cmaj7 – Am7 (80 BPM) z subtelnym winylem.",
        "bpm": 80.0,
        "chords": [
            [146.83, 174.61, 220.00, 261.63],  # Dm7
            [196.00, 246.94, 293.66, 349.23],  # G7
            [130.81, 164.81, 196.00, 246.94],  # Cmaj7
            [220.00, 261.63, 329.63, 392.00],  # Am7
        ],
        "bass": [73.42, 98.00, 65.41, 55.00],
        "arp_mode": "rhodes",
        "rhythm": "lofi_pulse",
        "vinyl_noise": 0.012,
        "lpf_cutoff": 1250.0,
    },
    "modern_tech_pulse": {
        "filename": "modern_tech_pulse.wav",
        "label": "Modern Tech Pulse",
        "description": "Nowoczesny puls Em – C – G – D (104 BPM) z delikatnym arpeggio pod AI/Tech.",
        "bpm": 104.0,
        "chords": [
            [164.81, 196.00, 246.94, 293.66],  # Em7
            [130.81, 164.81, 196.00, 261.63],  # C
            [196.00, 246.94, 293.66, 392.00],  # G
            [146.83, 185.00, 220.00, 293.66],  # D
        ],
        "bass": [82.41, 65.41, 98.00, 73.42],
        "arp_mode": "pulse_arp",
        "rhythm": "tech_pulse",
        "vinyl_noise": 0.0,
        "lpf_cutoff": 1950.0,
    },
    "deep_focus_drone": {
        "filename": "deep_focus_drone.wav",
        "label": "Deep Focus & Physics",
        "description": "Przestrzenna harmonia Cm – Ab – Eb – Bb (66 BPM), zero perkusji, czytelna mowa.",
        "bpm": 66.0,
        "chords": [
            [130.81, 155.56, 196.00, 233.08],  # Cm7
            [207.65, 261.63, 311.13, 392.00],  # Abmaj7
            [155.56, 196.00, 233.08, 293.66],  # Ebmaj7
            [116.54, 146.83, 174.61, 233.08],  # Bb6
        ],
        "bass": [65.41, 103.83, 77.78, 58.27],
        "arp_mode": "shimmer",
        "rhythm": "none",
        "vinyl_noise": 0.0,
        "lpf_cutoff": 1150.0,
    },
    "warm_acoustic_keys": {
        "filename": "warm_acoustic_keys.wav",
        "label": "Warm Keys & Inspire",
        "description": "Jasne pianino elektryczne F – C – Am – G (92 BPM) pod podsumowania i Shortsy.",
        "bpm": 92.0,
        "chords": [
            [174.61, 220.00, 261.63, 329.63],  # Fmaj7
            [130.81, 164.81, 196.00, 261.63],  # C
            [220.00, 261.63, 329.63, 392.00],  # Am7
            [196.00, 246.94, 293.66, 392.00],  # G
        ],
        "bass": [87.31, 65.41, 55.00, 98.00],
        "arp_mode": "epiano",
        "rhythm": "soft",
        "vinyl_noise": 0.0,
        "lpf_cutoff": 1800.0,
    },
}


def _fft_lowpass(sig: np.ndarray, sample_rate: int, cutoff_hz: float) -> np.ndarray:
    """Łagodny filtr dolnoprzepustowy w dziedzinie częstotliwości dla ocieplenia brzmienia."""
    freqs = np.fft.rfftfreq(sig.shape[0], d=1.0 / sample_rate)
    # Płynne zbocze 2. rzędu zamiast ostrego ucięcia ceglastego
    response = 1.0 / (1.0 + (freqs / max(200.0, cutoff_hz)) ** 4)
    return np.fft.irfft(np.fft.rfft(sig) * response, n=sig.shape[0])


def _synthesize_preset_arrays(preset: dict[str, Any], sample_rate: int = SAMPLE_RATE) -> tuple[np.ndarray, np.ndarray]:
    """Syntetyzuje 4 warstwy audio (34s) i nakłada 2s crossfade końca z początkiem do 32s pętli."""
    total_dur = LOOP_SECONDS + CROSSFADE_SECONDS
    n_raw = int(round(total_dur * sample_rate))
    t = np.linspace(0.0, total_dur, n_raw, endpoint=False, dtype=np.float64)
    two_pi = 2.0 * np.pi

    chords: list[list[float]] = preset["chords"]
    bass_notes: list[float] = preset["bass"]
    bpm = float(preset["bpm"])
    beat_hz = bpm / 60.0
    n_chords = len(chords)
    bar_dur = LOOP_SECONDS / n_chords

    # Indeks akordu i płynna obwiednia zmiany akordów (bez kliknięć)
    chord_pos = (t % LOOP_SECONDS) / bar_dur
    chord_idx = np.floor(chord_pos).astype(np.int32) % n_chords
    frac = chord_pos - np.floor(chord_pos)
    fade_frac = 0.08
    chord_env = np.where(
        frac < fade_frac,
        0.5 - 0.5 * np.cos(np.pi * frac / fade_frac),
        np.where(frac > 1.0 - fade_frac, 0.5 - 0.5 * np.cos(np.pi * (1.0 - frac) / fade_frac), 1.0),
    )

    pad_l = np.zeros(n_raw, dtype=np.float64)
    pad_r = np.zeros(n_raw, dtype=np.float64)
    bass_sig = np.zeros(n_raw, dtype=np.float64)
    arp_l = np.zeros(n_raw, dtype=np.float64)
    arp_r = np.zeros(n_raw, dtype=np.float64)

    # Warstwa 1 + 2 + 3: akordy padu, sub-bas (55-110 Hz) oraz arpeggio/pianino elektryczne
    arp_mode = preset["arp_mode"]
    step_hz = beat_hz * (2.0 if arp_mode in ("pulse_arp", "epiano") else 1.0)
    step_idx = np.floor(t * step_hz).astype(np.int32)
    step_phase = (t * step_hz) - step_idx
    arp_decay = np.exp(-step_phase * (5.5 if arp_mode in ("epiano", "rhodes") else 4.0))
    arp_attack = np.minimum(1.0, step_phase * 28.0)
    arp_env = arp_attack * arp_decay

    for ci in range(n_chords):
        mask = (chord_idx == ci).astype(np.float64) * chord_env
        chord = chords[ci]
        # Warstwa 1: ciepłe akordy z lekkim rozstrojeniem stereo
        c_l = np.zeros(n_raw, dtype=np.float64)
        c_r = np.zeros(n_raw, dtype=np.float64)
        for vi, freq in enumerate(chord):
            w = two_pi * freq
            det = 1.0 + (0.0022 if vi % 2 == 0 else -0.0019)
            voice = np.sin(w * t) + 0.42 * np.sin(w * det * t + 0.6 * vi) + 0.14 * np.sin(2.0 * w * t)
            pan = 0.28 + 0.44 * (vi / max(1, len(chord) - 1))
            c_l += voice * np.cos(pan * np.pi * 0.5)
            c_r += voice * np.sin(pan * np.pi * 0.5)
        pad_l += c_l * mask * 0.22
        pad_r += c_r * mask * 0.22

        # Warstwa 2: głęboki sub-bas (55-110 Hz)
        bf = bass_notes[ci]
        sub = np.sin(two_pi * bf * t) + 0.25 * np.sin(two_pi * bf * 2.0 * t)
        bass_sig += sub * mask * 0.24

        # Warstwa 3: delikatne harmoniczne arpeggio / Rhodes
        arp_freqs = np.array(chord, dtype=np.float64) * (2.0 if arp_mode != "shimmer" else 1.0)
        note_f = arp_freqs[step_idx % len(arp_freqs)]
        phase = np.cumsum(two_pi * note_f / sample_rate)
        tone = (np.sin(phase) + 0.28 * np.sin(2.0 * phase) + 0.08 * np.sin(3.0 * phase)) * arp_env
        pan_arp = 0.5 + 0.22 * np.sin(two_pi * 0.18 * t)
        arp_gain = 0.12 if arp_mode != "shimmer" else 0.08
        arp_l += tone * mask * arp_gain * (1.0 - pan_arp * 0.5)
        arp_r += tone * mask * arp_gain * (0.5 + pan_arp * 0.5)

    # Modulacja LFO filtra dolnoprzepustowego na warstwie akordów
    cutoff = float(preset["lpf_cutoff"])
    pad_l_dark = _fft_lowpass(pad_l, sample_rate, cutoff * 0.55)
    pad_l_bright = _fft_lowpass(pad_l, sample_rate, cutoff * 1.45)
    pad_r_dark = _fft_lowpass(pad_r, sample_rate, cutoff * 0.55)
    pad_r_bright = _fft_lowpass(pad_r, sample_rate, cutoff * 1.45)
    lfo = 0.5 + 0.5 * np.sin(two_pi * (1.0 / 8.0) * t)
    mix_l = pad_l_dark * (1.0 - lfo) + pad_l_bright * lfo + bass_sig + _fft_lowpass(arp_l, sample_rate, cutoff * 1.8)
    mix_r = pad_r_dark * (1.0 - lfo) + pad_r_bright * lfo + bass_sig + _fft_lowpass(arp_r, sample_rate, cutoff * 1.8)

    # Warstwa 4: miękka tekstura rytmiczna / szum winylu (bez agresywnych werbli)
    rhythm = preset["rhythm"]
    if rhythm != "none":
        beat_phase = (t * beat_hz) % 1.0
        thump = np.sin(two_pi * (58.0 * np.exp(-beat_phase * 8.0)) * beat_phase) * np.exp(-beat_phase * 14.0)
        rhythm_gain = 0.11 if rhythm == "tech_pulse" else 0.06
        mix_l += thump * rhythm_gain
        mix_r += thump * rhythm_gain

    vinyl = float(preset.get("vinyl_noise", 0.0))
    if vinyl > 0.0:
        rng = np.random.default_rng(42)
        hiss = _fft_lowpass(rng.normal(0.0, 1.0, n_raw), sample_rate, 2400.0)
        mix_l += hiss * vinyl
        mix_r += hiss * vinyl * 0.9

    # 2-sekundowy bezszwowy crossfade końca (32-34s) z początkiem (0-2s) -> dokładnie 32s pętli
    n_loop = int(round(LOOP_SECONDS * sample_rate))
    n_xf = n_raw - n_loop
    out_l = mix_l[:n_loop].copy()
    out_r = mix_r[:n_loop].copy()
    w_head = np.linspace(0.0, 1.0, n_xf, dtype=np.float64)
    w_tail = 1.0 - w_head
    out_l[:n_xf] = out_l[:n_xf] * w_head + mix_l[n_loop:] * w_tail
    out_r[:n_xf] = out_r[:n_xf] * w_head + mix_r[n_loop:] * w_tail

    peak = float(max(np.max(np.abs(out_l)), np.max(np.abs(out_r)), 1e-6))
    scale = (0.44 * 32767.0) / peak
    return np.clip(out_l * scale, -32767, 32767).astype(np.int16), np.clip(out_r * scale, -32767, 32767).astype(np.int16)


def generate_music_preset(preset_id: str, music_dir: Path, force: bool = True) -> Path:
    """Generuje 32-sekundowy, bezszwowy plik `.wav` (48 kHz Stereo) dla wskazanego presetu."""
    preset = MUSIC_PRESETS.get(preset_id)
    if not preset:
        raise ValueError(f"Nieznany preset muzyczny: {preset_id}")

    music_dir.mkdir(parents=True, exist_ok=True)
    out_path = music_dir / str(preset["filename"])
    if out_path.exists() and not force:
        return out_path

    pcm_l, pcm_r = _synthesize_preset_arrays(preset, SAMPLE_RATE)
    interleaved = np.empty(pcm_l.size * 2, dtype=np.int16)
    interleaved[0::2] = pcm_l
    interleaved[1::2] = pcm_r

    with wave.open(str(out_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(interleaved.tobytes())
    return out_path


def ensure_default_music_presets(music_dir: Path) -> list[str]:
    """Automatycznie generuje brakujące presety przy starcie serwera, jeśli w `music/` jest <= 1 plik."""
    music_dir.mkdir(parents=True, exist_ok=True)
    allowed_ext = {".wav", ".mp3", ".ogg", ".m4a", ".flac"}
    existing = [p for p in music_dir.iterdir() if p.is_file() and p.suffix.lower() in allowed_ext]
    if len(existing) > 1:
        return []

    generated: list[str] = []
    for preset_id in MUSIC_PRESETS:
        out_path = generate_music_preset(preset_id, music_dir, force=False)
        generated.append(out_path.name)
    return generated
