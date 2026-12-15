"""
Cel pliku:
    Heurystyczny silnik „Smart Auto-Transitions” (bez modeli AI), który analizuje
    sąsiednie pary slajdów (jasność, różnicę wizualną kadrów, gęstość tekstu/krawędzi,
    nasycenie kolorów) oraz tempo lektora (czas trwania audio), aby dobrać spójne,
    optymalne przejście z katalogu 25 przejść dla każdej pary slajdów.

Format danych wejściowych:
    - `visuals` (`list[VisualAsset]`): lista slajdów ze ścieżkami obrazów.
    - `audios` (`list[AudioAsset]`): lista ścieżek audio z `duration_sec`.
    - `transitions` (`dict | None`): konfiguracja przejść (`enabled`, `default_type`, `duration`, `pairs`).
    - `log_cb` (`Callable[[str], None] | None`): opcjonalny callback logowania SSE.

Format danych wyjściowych:
    - Słownik konfiguracji przejść (`dict | None`) z rozwiązanymi parami (`type` i `duration`)
      lub oryginalny `transitions` bez zmian, jeśli tryb `auto` nie ma zastosowania.

Klucze używane z `config.json`:
    - Brak (konfiguracja przejść pochodzi dynamicznie z projektu lub Slide Deck v2.0).
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageChops, ImageFilter, ImageStat

from engines.base import AudioAsset, VisualAsset


def _analyze_slide_image(image_path: str) -> dict[str, Any]:
    """Wyciąga lekkie metryki wizualne z miniatury slajdu (96x54 px)."""
    path = Path(image_path)
    if not path.exists():
        return {
            "thumb": None,
            "brightness": 110.0,
            "saturation": 60.0,
            "edge_density": 18.0,
        }
    try:
        with Image.open(path) as img:
            rgb = img.convert("RGB").resize((96, 54), Image.Resampling.BILINEAR)
            gray = rgb.convert("L")
            hsv = rgb.convert("HSV")
            edges = gray.filter(ImageFilter.FIND_EDGES)

            brightness = float(ImageStat.Stat(gray).mean[0])
            saturation = float(ImageStat.Stat(hsv).mean[1])
            edge_density = float(ImageStat.Stat(edges).mean[0])
            return {
                "thumb": rgb,
                "brightness": brightness,
                "saturation": saturation,
                "edge_density": edge_density,
            }
    except Exception:
        return {
            "thumb": None,
            "brightness": 110.0,
            "saturation": 60.0,
            "edge_density": 18.0,
        }


def _compute_visual_diff(thumb_a: Image.Image | None, thumb_b: Image.Image | None) -> float:
    """Zwraca średnią różnicę RGB (0..255) między dwoma sąsiednimi slajdami."""
    if thumb_a is None or thumb_b is None:
        return 35.0
    try:
        diff = ImageChops.difference(thumb_a, thumb_b)
        rms = ImageStat.Stat(diff).rms
        return float(sum(rms) / len(rms))
    except Exception:
        return 35.0


def _pick_non_repeating(candidates: list[str], last_used: str | None) -> str:
    """Wybiera pierwsze przejście z listy, które nie powtarza poprzedniego."""
    for cand in candidates:
        if cand != last_used:
            return cand
    return candidates[0] if candidates else "cross_dissolve"


def resolve_smart_transitions(
    visuals: list[VisualAsset],
    audios: list[AudioAsset],
    transitions: dict[str, Any] | None,
    log_cb: Callable[[str], None] | None = None,
) -> dict[str, Any] | None:
    """
    Jeśli `default_type == "auto"` lub którakolwiek para ma `type == "auto"`,
    wylicza konkretne przejścia i czasy trwania dla wszystkich par przed renderem
    FFmpeg oraz generowaniem napisów (gwarantuje 100% synchronizacji offsetów).
    """
    if not transitions or transitions.get("enabled") is False or len(visuals) < 2 or len(audios) < len(visuals):
        return transitions

    default_type = str(transitions.get("default_type") or "cross_dissolve")
    raw_pairs = transitions.get("pairs") if isinstance(transitions.get("pairs"), dict) else {}

    has_auto_pair = any(
        isinstance(v, dict) and str(v.get("type") or "") == "auto"
        for v in raw_pairs.values()
    )
    if default_type != "auto" and not has_auto_pair:
        return transitions

    resolved = copy.deepcopy(transitions)
    resolved_pairs: dict[str, dict[str, Any]] = {}
    try:
        base_dur = max(0.2, min(1.0, float(transitions.get("duration", 0.4))))
    except (TypeError, ValueError):
        base_dur = 0.4

    metrics = [_analyze_slide_image(v.image_path) for v in visuals]
    total_pairs = len(visuals) - 1
    last_used: str | None = None

    if log_cb:
        log_cb(f"[SmartTransitions] Analizuję {len(visuals)} slajdów (jasność, różnica kadrów, gęstość tekstu, tempo audio)...")

    for idx in range(total_pairs):
        existing = raw_pairs.get(str(idx), raw_pairs.get(idx, {})) or {}
        explicit_type = str(existing.get("type") or "default")

        # Jeśli użytkownik ręcznie nadpisał tę konkretną parę (i nie jest to 'default'/'auto'), zachowaj ją
        if explicit_type not in ("default", "auto", ""):
            try:
                dur = max(0.2, min(1.0, float(existing.get("duration", base_dur))))
            except (TypeError, ValueError):
                dur = base_dur
            resolved_pairs[str(idx)] = {**existing, "type": explicit_type, "duration": dur}
            last_used = explicit_type
            continue

        # Jeśli default nie jest 'auto', a tylko wybrane pary mają 'auto', to 'default' zostaje bez zmian
        if explicit_type == "default" and default_type != "auto":
            try:
                dur = max(0.2, min(1.0, float(existing.get("duration", base_dur))))
            except (TypeError, ValueError):
                dur = base_dur
            resolved_pairs[str(idx)] = {**existing, "type": default_type, "duration": dur}
            last_used = default_type
            continue

        m_a = metrics[idx]
        m_b = metrics[idx + 1]
        dur_a = max(1.0, float(audios[idx].duration_sec))
        dur_b = max(1.0, float(audios[idx + 1].duration_sec))
        avg_dur = (dur_a + dur_b) / 2.0

        visual_diff = _compute_visual_diff(m_a["thumb"], m_b["thumb"])
        avg_brightness = (m_a["brightness"] + m_b["brightness"]) / 2.0
        bright_jump = abs(m_a["brightness"] - m_b["brightness"])
        dense_text = m_b["edge_density"] >= 26.0
        vivid_colors = m_b["saturation"] >= 95.0
        is_dark = avg_brightness < 90.0
        is_light = avg_brightness > 170.0

        # 1. Dobór kategorii i kandydatów
        reason = ""
        if idx == 0:
            candidates = ["subtle_zoom_dissolve", "radial_reveal", "smooth_push"]
            reason = "otwarcie prezentacji"
        elif idx == total_pairs - 1:
            if is_light:
                candidates = ["dip_to_white", "zoom_out_reveal", "cross_dissolve"]
            elif is_dark:
                candidates = ["brand_color_dip", "dip_to_black", "zoom_out_reveal"]
            else:
                candidates = ["zoom_out_reveal", "dip_to_black", "cross_dissolve"]
            reason = "domknięcie / podsumowanie"
        elif visual_diff >= 58.0 or bright_jump >= 75.0:
            if is_light:
                candidates = ["dip_to_white", "split_reveal", "diagonal_soft_wipe"]
            elif is_dark:
                candidates = ["brand_color_dip", "dip_to_black", "split_reveal", "subtle_light_leak"]
            else:
                candidates = ["split_reveal", "diagonal_soft_wipe", "dip_to_black"]
            reason = f"duża zmiana sceny (diff={visual_diff:.0f})"
        elif avg_dur < 4.2 and not dense_text:
            candidates = ["whip_pan", "card_deck", "slide_over", "squeeze_slide", "smooth_push"]
            reason = f"szybkie tempo ({avg_dur:.1f}s)"
        elif dense_text:
            candidates = ["blur_dissolve", "cross_dissolve", "soft_linear_wipe", "slide_over"]
            reason = "gęsty tekst/wykres na kolejnym slajdzie"
        elif visual_diff < 24.0:
            candidates = ["vertical_push", "smooth_push", "slide_over", "uncover"]
            reason = "kontynuacja tego samego wątku"
        elif avg_dur >= 9.0:
            candidates = ["parallax_slide", "luma_fade", "cross_dissolve", "blur_dissolve"]
            reason = f"spokojna narracja ({avg_dur:.1f}s)"
        elif is_dark and vivid_colors:
            candidates = ["additive_dissolve", "subtle_light_leak", "luma_fade", "parallax_slide"]
            reason = "ciemny slajd z żywymi akcentami"
        else:
            candidates = ["smooth_push", "parallax_slide", "soft_linear_wipe", "cross_dissolve", "uncover"]
            reason = "zrównoważone przejście"

        chosen = _pick_non_repeating(candidates, last_used)
        last_used = chosen

        # 2. Dobór czasu trwania zależnie od tempa audio (bez przekraczania 35% najkrótszego slajdu)
        if avg_dur < 4.0:
            chosen_dur = 0.28
        elif avg_dur > 9.0:
            chosen_dur = 0.55
        else:
            chosen_dur = base_dur
        max_safe_dur = max(0.2, min(1.0, min(dur_a, dur_b) * 0.35))
        chosen_dur = round(max(0.2, min(chosen_dur, max_safe_dur)), 2)

        resolved_pairs[str(idx)] = {"type": chosen, "duration": chosen_dur}
        if log_cb:
            log_cb(f"[SmartTransitions] Slajd {idx + 1} → {idx + 2}: {chosen} ({chosen_dur:.2f}s) — {reason}")

    resolved["default_type"] = "cross_dissolve" if default_type == "auto" else default_type
    resolved["pairs"] = resolved_pairs
    return resolved