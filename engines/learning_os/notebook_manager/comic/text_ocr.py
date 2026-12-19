"""
Cel pliku:
    Odczyt polskiego tekstu z kadrów komiksu (natywny Windows Media OCR `pl-PL` z fallbackiem
    EasyOCR `pl` i RapidOCR), rozdzielanie osobnych dymków/zwojów, filtrowanie mikro-etykiet
    i podpisów postaci oraz normalizacja wzorów i jednostek fizycznych pod polski TTS.

Format danych wejściowych:
    Wycięty kadr obrazu (`np.ndarray` BGR) lub surowy tekst z dymku (`str`).

Format danych wyjściowych:
    Lista słowników bloków tekstowych `[{"x", "y", "w", "h", "text"}]` oraz znormalizowany tekst TTS (`str`).

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import asyncio
import logging
import re
import threading
from typing import Any

from engines.audio.tts_mastering import normalize_polish_tts_text

logger = logging.getLogger(__name__)

_WINOCR_AVAILABLE: bool | None = False
_EASYOCR_READER: Any | None = None
_EASYOCR_FAILED: bool = False
_RAPID_OCR_ENGINE: Any | None = None
_RAPID_OCR_FAILED: bool = False

_NOISE_LABEL_RE = re.compile(
    r"^(?:[\d.,]+\s*(?:N|ml|l|kg|g|cm³|m³|cm3|m3)?|[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż]{1,2}|[FVdg]\s*[=≈<>]\s*[\d.,]+\s*[A-Za-z³/]*)$"
)
_CHARACTER_BIO_RE = re.compile(
    r"^\s*[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż]+(?:\s+[A-ZĄĆĘŁŃÓŚŹŻ][a-ząćęłńóśźż]+){0,2}\s*[:\-—]\s*"
    r"(?:\d{1,2}[-\s]*letni[ae]?|uczennica|uczeń|nauczyciel|profesor|klasa\b).*$",
    re.IGNORECASE,
)


def normalize_comic_tts_text(raw_text: str) -> str:
    """Normalizuje polskie wzory, wersaliki i jednostki fizyczne/matematyczne do naturalnej wymowy TTS."""
    clean = (raw_text or "").strip()
    if not clean:
        return ""
    return normalize_polish_tts_text(clean)


def clean_ocr_polish_text(raw: str) -> str:
    """Czyści drobne artefakty interpunkcyjne OCR bez agresywnego cięcia poprawnych słów."""
    txt = re.sub(r"\s+", " ", (raw or "")).strip()
    if not txt:
        return ""
    txt = re.sub(r"\s+([,.!?;:])", r"\1", txt)
    txt = re.sub(r"([,.!?;:])(?=[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż])", r"\1 ", txt)
    return re.sub(r"\s+", " ", txt).strip()


def is_meaningful_comic_text(text: str) -> bool:
    """Odfiltrowuje mikro-etykiety (`1N`, `300 ml`, `Fc`, `Vz`) oraz podpisy postaci (`Zosia Kowalska: 13-letnia uczennica`)."""
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if len(clean) < 4 or _NOISE_LABEL_RE.match(clean) or _CHARACTER_BIO_RE.match(clean):
        return False
    return sum(1 for ch in clean if ch.isalpha()) >= 3


def sort_reading_order(boxes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sortuje kadry/bloki w kolejności czytania: wierszami z góry na dół, w wierszu od lewej do prawej."""
    if not boxes:
        return []
    by_y = sorted(boxes, key=lambda b: (b["y"] + b["h"] / 2.0, b["x"]))
    rows: list[list[dict[str, Any]]] = []
    for box in by_y:
        cy = box["y"] + box["h"] / 2.0
        placed = False
        for row in rows:
            ref = row[0]
            if abs(cy - (ref["y"] + ref["h"] / 2.0)) <= 0.45 * min(box["h"], ref["h"]):
                row.append(box)
                placed = True
                break
        if not placed:
            rows.append([box])
    ordered: list[dict[str, Any]] = []
    for row in rows:
        row.sort(key=lambda b: b["x"])
        ordered.extend(row)
    return ordered


def _run_coro_sync(coro: Any) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    res_box: list[Any] = []
    err_box: list[BaseException] = []

    def _worker() -> None:
        try:
            res_box.append(asyncio.run(coro))
        except BaseException as exc:
            err_box.append(exc)

    th = threading.Thread(target=_worker, daemon=True)
    th.start()
    th.join(timeout=30.0)
    if err_box:
        raise err_box[0]
    return res_box[0] if res_box else None


def _recognize_winocr_pl(panel_bgr: np.ndarray) -> list[dict[str, Any]] | None:
    global _WINOCR_AVAILABLE
    if _WINOCR_AVAILABLE is False:
        return None
    try:
        import winocr

        _WINOCR_AVAILABLE = True
    except Exception:
        _WINOCR_AVAILABLE = False
        return None
    try:
        import cv2
        from PIL import Image

        scale = 1.5
        upscaled = cv2.resize(panel_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        pil_img = Image.fromarray(cv2.cvtColor(upscaled, cv2.COLOR_BGR2RGB))
        raw_res = _run_coro_sync(winocr.recognize_pil(pil_img, lang="pl"))
        lines = getattr(raw_res, "lines", None) or (raw_res.get("lines") if isinstance(raw_res, dict) else [])
        items: list[dict[str, Any]] = []
        for line in lines or []:
            txt = re.sub(r"\s+", " ", str(getattr(line, "text", None) or (line.get("text") if isinstance(line, dict) else "") or "")).strip()
            if not txt:
                continue
            words = getattr(line, "words", None) or (line.get("words") if isinstance(line, dict) else [])
            xs, ys = [], []
            for w in words or []:
                rect = getattr(w, "bounding_rect", None) or (w.get("bounding_rect") if isinstance(w, dict) else None)
                if rect is None:
                    continue
                g = (lambda k: float(rect.get(k, 0))) if isinstance(rect, dict) else (lambda k: float(getattr(rect, k, 0)))
                rx, ry, rw, rh = g("x"), g("y"), g("width"), g("height")
                xs.extend([rx / scale, (rx + rw) / scale])
                ys.extend([ry / scale, (ry + rh) / scale])
            x1, y1 = (int(max(0.0, min(xs))), int(max(0.0, min(ys)))) if xs else (0, 0)
            x2, y2 = (int(max(x1 + 2, max(xs))), int(max(y1 + 2, max(ys)))) if xs else (panel_bgr.shape[1], panel_bgr.shape[0])
            items.append({"x": x1, "y": y1, "w": x2 - x1, "h": y2 - y1, "text": txt})
        return items
    except Exception as exc:
        logger.warning("Błąd winocr (pl) — przełączam na fallback OCR: %s", exc)
        _WINOCR_AVAILABLE = False
        return None


def _recognize_easyocr_pl(panel_bgr: np.ndarray) -> list[dict[str, Any]] | None:
    global _EASYOCR_READER, _EASYOCR_FAILED
    if _EASYOCR_FAILED:
        return None
    if _EASYOCR_READER is None:
        try:
            import easyocr

            use_gpu = False
            try:
                import torch

                use_gpu = bool(torch.cuda.is_available())
            except Exception:
                use_gpu = False
            try:
                _EASYOCR_READER = easyocr.Reader(["pl"], gpu=use_gpu, verbose=False)
            except Exception:
                if use_gpu:
                    _EASYOCR_READER = easyocr.Reader(["pl"], gpu=False, verbose=False)
                else:
                    raise
        except Exception:
            _EASYOCR_FAILED = True
            return None
    import cv2

    h_in, w_in = panel_bgr.shape[:2]
    max_dim = max(h_in, w_in)
    scale = (1280.0 / max_dim) if max_dim > 1280 else 1.0
    work_img = (
        cv2.resize(panel_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        if scale < 1.0
        else panel_bgr
    )
    inv_scale = 1.0 / scale
    items: list[dict[str, Any]] = []
    for pts, txt, score in _EASYOCR_READER.readtext(work_img) or []:
        clean = str(txt or "").strip()
        if not clean or float(score or 0.0) < 0.35:
            continue
        xs = [float(p[0]) * inv_scale for p in pts]
        ys = [float(p[1]) * inv_scale for p in pts]
        x1, y1 = int(max(0.0, min(xs))), int(max(0.0, min(ys)))
        items.append({"x": x1, "y": y1, "w": max(2, int(max(xs)) - x1), "h": max(2, int(max(ys)) - y1), "text": clean})
    return items


def _recognize_rapidocr(panel_bgr: np.ndarray) -> list[dict[str, Any]]:
    global _RAPID_OCR_ENGINE, _RAPID_OCR_FAILED
    if _RAPID_OCR_FAILED:
        return []
    if _RAPID_OCR_ENGINE is None:
        try:
            from rapidocr_onnxruntime import RapidOCR

            _RAPID_OCR_ENGINE = RapidOCR()
        except Exception:
            _RAPID_OCR_FAILED = True
            return []
    import cv2

    scale = 1.5
    upscaled = cv2.resize(panel_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    result, _ = _RAPID_OCR_ENGINE(upscaled)
    items: list[dict[str, Any]] = []
    for entry in result or []:
        if not entry or len(entry) < 2:
            continue
        pts, txt = entry[0], str(entry[1] or "").strip()
        score = float(entry[2]) if len(entry) >= 3 and entry[2] is not None else 1.0
        if not txt or score < 0.45:
            continue
        xs = [float(p[0]) / scale for p in pts]
        ys = [float(p[1]) / scale for p in pts]
        x1, y1 = int(max(0.0, min(xs))), int(max(0.0, min(ys)))
        items.append({"x": x1, "y": y1, "w": max(2, int(max(xs)) - x1), "h": max(2, int(max(ys)) - y1), "text": txt})
    return items


def extract_panel_ocr_blocks(panel_bgr: np.ndarray) -> list[dict[str, Any]]:
    """Odczytuje polskie napisy w kadrze i łączy sąsiednie linie tego samego dymku (z zachowaniem separacji > 2 znaków)."""
    if panel_bgr.size == 0:
        return []
    raw_items = _recognize_winocr_pl(panel_bgr)
    if raw_items is None:
        raw_items = _recognize_easyocr_pl(panel_bgr)
    if raw_items is None:
        raw_items = _recognize_rapidocr(panel_bgr)
    if not raw_items:
        return []

    groups: list[dict[str, Any]] = []
    for item in sorted(raw_items, key=lambda b: (b["y"], b["x"])):
        ix, iy, iw, ih = item["x"], item["y"], item["w"], item["h"]
        icx = ix + iw / 2.0
        char_w = max(8.0, ih * 0.55)
        merged = False
        for grp in groups:
            gx, gy, gw, gh = grp["x"], grp["y"], grp["w"], grp["h"]
            gcx = gx + gw / 2.0
            v_gap = iy - (gy + gh)
            h_gap = max(0.0, max(ix, gx) - min(ix + iw, gx + gw))
            max_lh = max(ih, grp["line_h"])
            # Nie łącz osobnych dymków oddalonych w poziomie o więcej niż szerokość 2 znaków
            if h_gap > 2.0 * char_w:
                continue
            if -max_lh * 0.5 <= v_gap <= max_lh * 1.15 and (min(ix + iw, gx + gw) > max(ix, gx) or abs(icx - gcx) <= max(iw, gw) * 0.65):
                nx1, ny1 = min(gx, ix), min(gy, iy)
                nx2, ny2 = max(gx + gw, ix + iw), max(gy + gh, iy + ih)
                grp.update({"x": nx1, "y": ny1, "w": nx2 - nx1, "h": ny2 - ny1, "line_h": max_lh})
                grp["texts"].append(item["text"])
                merged = True
                break
        if not merged:
            groups.append({"x": ix, "y": iy, "w": iw, "h": ih, "line_h": ih, "texts": [item["text"]]})

    blocks: list[dict[str, Any]] = []
    for grp in sort_reading_order(groups):
        joined = clean_ocr_polish_text(" ".join(t.strip() for t in grp["texts"] if t.strip()))
        if is_meaningful_comic_text(joined):
            blocks.append({"x": int(grp["x"]), "y": int(grp["y"]), "w": int(grp["w"]), "h": int(grp["h"]), "text": joined})
    return blocks
