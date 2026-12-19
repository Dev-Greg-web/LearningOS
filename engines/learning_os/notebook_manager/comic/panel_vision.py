"""
Cel pliku:
    Detekcja prostokątnych kadrów komiksu w OpenCV oraz klasyfikacja wycinków zwojów
    i dymków dialogowych na role (`narrator`, `speaker_m`, `speaker_f`).

Format danych wejściowych:
    Ścieżka do pliku obrazu planszy (`Path`) oraz wycinki kadrów/dymków (`np.ndarray`).

Format danych wyjściowych:
    Lista prostokątów kadrów `[{"x", "y", "w", "h"}]`, krotka `(role, bubble_type)` oraz `focus_box`.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

from engines.learning_os.notebook_manager.comic.text_ocr import sort_reading_order

RoleType = Literal["narrator", "speaker_m", "speaker_f"]

_FEMALE_HINT_RE = re.compile(
    r"(?:^\s*(?:uczennica|ania|kasia|zosia|zofia|natalia|kobieta|dziewczynka|ola|ala|ewa|mama)\s*:)"
    r"|\b(?:zrozumiałam|widziałam|policzyłam|zrobiłam|sprawdziłam|wiedziałam|myślałam|jestem pewna|chciałabym|mogłabym|lekka|zanurzona|gotowa|wciskam|zanurzam|idę)\b",
    re.IGNORECASE,
)
_MALE_HINT_RE = re.compile(
    r"(?:^\s*(?:nauczyciel|profesor|pan|marek|bartek|archimedes|mężczyzna|chłopiec|janek|tomek|tata)\s*:)"
    r"|\b(?:zrozumiałem|widziałem|policzyłem|zrobiłem|sprawdziłem|wiedziałem|myślałem|jestem pewien|chciałbym|mógłbym|zauważ|zróbmy)\b",
    re.IGNORECASE,
)
_NARRATOR_PREFIX_RE = re.compile(
    r"^\s*(?:narrator|opis|komentarz|ramka|przypadek\s*\d+|stan\s+wyjściowy|prawo\s+archimedesa|po\s+kolana|po\s+szyję|tonie|wypływa|pływa)\s*:",
    re.IGNORECASE,
)


def _bbox_iou(a: dict[str, int], b: dict[str, int]) -> float:
    ix1, iy1 = max(a["x"], b["x"]), max(a["y"], b["y"])
    ix2, iy2 = min(a["x"] + a["w"], b["x"] + b["w"]), min(a["y"] + a["h"], b["y"] + b["h"])
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    inter = (ix2 - ix1) * (iy2 - iy1)
    union = (a["w"] * a["h"]) + (b["w"] * b["h"]) - inter
    return inter / max(1, union)


def detect_panels_opencv(image_path: Path) -> list[dict[str, int]]:
    """Wykrywa prostokątne kadry komiksu w kolejności czytania (lewo->prawo, góra->dół)."""
    import cv2

    img = cv2.imread(str(image_path))
    if img is None:
        return []
    h_img, w_img = img.shape[:2]
    page_area = max(1, w_img * h_img)

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    thresh = cv2.adaptiveThreshold(blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 15, 6)
    combined = cv2.bitwise_or(thresh, cv2.Canny(blurred, 40, 140))
    closed = cv2.morphologyEx(combined, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7)), iterations=2)

    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if len(contours) <= 1:
        contours, _ = cv2.findContours(closed, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)

    candidates: list[dict[str, int]] = []
    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        rect_area = w * h
        ratio = rect_area / page_area
        if ratio < 0.03 or ratio > 0.96 or w < 60 or h < 60:
            continue
        if max(w / max(1, h), h / max(1, w)) > 8.0:
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.03 * peri, True)
        if len(approx) >= 4 and (cv2.contourArea(cnt) / max(1.0, float(rect_area))) >= 0.55:
            candidates.append({"x": int(x), "y": int(y), "w": int(w), "h": int(h)})

    candidates.sort(key=lambda b: b["w"] * b["h"], reverse=True)
    unique: list[dict[str, int]] = []
    for cand in candidates:
        if any(_bbox_iou(cand, existing) > 0.72 for existing in unique):
            continue
        if (cand["w"] * cand["h"]) / page_area > 0.88 and any(
            c is not cand
            and c["x"] >= cand["x"]
            and c["y"] >= cand["y"]
            and (c["x"] + c["w"]) <= (cand["x"] + cand["w"])
            and (c["y"] + c["h"]) <= (cand["y"] + cand["h"])
            for c in candidates
        ):
            continue
        unique.append(cand)

    if not unique:
        return [{"x": 0, "y": 0, "w": int(w_img), "h": int(h_img)}]
    return sort_reading_order(unique)


def _is_warm_scroll_or_rect_narrator(crop_bgr: np.ndarray, rel_y_center: float) -> tuple[bool, str]:
    import cv2

    if crop_bgr.size == 0:
        return False, "speech_bubble"
    hsv = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2HSV)
    mean_h, mean_s, mean_v = hsv.mean(axis=(0, 1))
    if 8 <= mean_h <= 40 and mean_s >= 26 and mean_v >= 125:
        return True, "scroll"

    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
    _, bin_inv = cv2.threshold(gray, 225, 255, cv2.THRESH_BINARY_INV)
    contours, _ = cv2.findContours(bin_inv, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if contours:
        largest = max(contours, key=cv2.contourArea)
        bx, by, bw, bh = cv2.boundingRect(largest)
        if (cv2.contourArea(largest) / max(1, bw * bh)) >= 0.80 and (bw * bh) >= 0.35 * (crop_bgr.shape[0] * crop_bgr.shape[1]):
            return True, "narrative_box"

    if (rel_y_center <= 0.14 or rel_y_center >= 0.88) and mean_s >= 18:
        return True, "narrative_box"
    return False, "speech_bubble"


def classify_bubble_role(
    text: str,
    crop_bgr: np.ndarray | None = None,
    rel_y_center: float = 0.5,
    turn_index: int = 0,
) -> tuple[RoleType, str]:
    """Klasyfikuje blok tekstu/dymek na rolę (`narrator`, `speaker_m`, `speaker_f`) i typ."""
    clean = (text or "").strip()
    if _NARRATOR_PREFIX_RE.match(clean):
        return "narrator", "narrative_box"
    if crop_bgr is not None and crop_bgr.size > 0:
        is_narr, btype = _is_warm_scroll_or_rect_narrator(crop_bgr, rel_y_center)
        if is_narr:
            return "narrator", btype
    if _FEMALE_HINT_RE.search(clean):
        return "speaker_f", "speech_bubble"
    if _MALE_HINT_RE.search(clean):
        return "speaker_m", "speech_bubble"
    return ("speaker_m" if turn_index % 2 == 0 else "speaker_f"), "speech_bubble"


def compute_panel_focus_box(dialogues: list[dict[str, Any]]) -> list[float]:
    """Wyznacza znormalizowany prostokąt [fx, fy, fw, fh] obejmujący aktywny obszar dymków w kadrze."""
    boxes = [d.get("focus_box") for d in dialogues if isinstance(d.get("focus_box"), list) and len(d["focus_box"]) == 4]
    if not boxes:
        return [0.15, 0.15, 0.70, 0.70]
    x1 = min(float(b[0]) for b in boxes)
    y1 = min(float(b[1]) for b in boxes)
    x2 = max(float(b[0]) + float(b[2]) for b in boxes)
    y2 = max(float(b[1]) + float(b[3]) for b in boxes)
    return [
        round(max(0.0, x1), 4),
        round(max(0.0, y1), 4),
        round(min(1.0 - max(0.0, x1), max(0.15, x2 - x1)), 4),
        round(min(1.0 - max(0.0, y1), max(0.15, y2 - y1)), 4),
    ]