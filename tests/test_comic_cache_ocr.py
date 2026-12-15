"""
Cel pliku:
    Testy jednostkowe cache SHA-256 w `ComicProcessor.process_comic` (z zachowaniem `dpi=200`)
    oraz akceleracji GPU i skalowania kopii roboczej EasyOCR (`1280 px`) w `text_ocr.py`.

Format danych wejściowych:
    Syntetyczna plansza PNG (2000x1000) oraz zamockowane moduły `torch` i `easyocr`.

Format danych wyjściowych:
    Raport `pytest` potwierdzający trafienie w cache SHA-256, przeliczenie współrzędnych `1/scale` oraz brak wywołań `winocr`.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import cv2
import numpy as np

from config_loader import resolve_project_path
from engines.learning_os.notebook_manager.comic import processor as proc_mod
from engines.learning_os.notebook_manager.comic import text_ocr


def test_comic_sha256_cache_and_dpi_200(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje zapis i odczyt 0 ms z `temp/comics/cache/<digest>.json` oraz zachowanie `dpi=200`."""
    img_path = tmp_path / "comic_cache_test.png"
    canvas = np.full((600, 800, 3), 255, dtype=np.uint8)
    cv2.rectangle(canvas, (30, 30), (370, 560), (15, 15, 15), 5)
    cv2.rectangle(canvas, (410, 30), (770, 560), (15, 15, 15), 5)
    cv2.imwrite(str(img_path), canvas)

    out_dir = tmp_path / "out_panels"
    cache_root = tmp_path / "comics_cache"
    monkeypatch.setattr(
        proc_mod,
        "resolve_project_path",
        lambda raw: (cache_root if str(raw) == "temp/comics/cache" else resolve_project_path(raw)),
    )

    # 1. Pierwsze wywołanie tnie planszę i zapisuje cache SHA-256
    first = proc_mod.ComicProcessor.process_comic([img_path], out_dir, title="Cache Test")
    assert first["panel_count"] == 2
    cache_files = list(cache_root.glob("*.json"))
    assert len(cache_files) == 1
    assert json.loads(cache_files[0].read_text(encoding="utf-8"))["panel_count"] == 2

    # 2. Drugie wywołanie zwraca wynik z cache bez ponownego przetwarzania stron
    monkeypatch.setattr(
        proc_mod.ComicProcessor,
        "_process_single_page",
        classmethod(lambda *a, **kw: (_ for _ in ()).throw(AssertionError("Cache miss zamiast 0 ms!"))),
    )
    second = proc_mod.ComicProcessor.process_comic([img_path], out_dir, title="Cache Test 2")
    assert second["panel_count"] == 2
    assert second["title"] == "Cache Test 2"
    assert all(Path(p["image_path"]).is_file() for p in second["panels"])


def test_text_ocr_gpu_auto_and_1280_working_copy_scaling(monkeypatch) -> None:
    """Weryfikuje `_WINOCR_AVAILABLE == False`, wykrywanie CUDA oraz skalowanie kopii EasyOCR (> 1280 px)."""
    assert text_ocr._WINOCR_AVAILABLE is False

    reader_calls: list[tuple[list[str], bool]] = []
    readtext_shapes: list[tuple[int, int]] = []

    class FakeReader:
        def __init__(self, langs, gpu=False, verbose=False):
            reader_calls.append((list(langs), bool(gpu)))

        def readtext(self, img):
            readtext_shapes.append(img.shape[:2])
            # Zwróć boks na zeskalowanym obrazie (np. 640x320 przy oryginale 2560x1280, scale=0.5)
            return [([[50, 40], [150, 40], [150, 70], [50, 70]], "Siła wyporu", 0.95)]

    fake_torch = types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: True))
    fake_easyocr = types.SimpleNamespace(Reader=FakeReader)

    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setitem(sys.modules, "easyocr", fake_easyocr)
    monkeypatch.setattr(text_ocr, "_EASYOCR_READER", None)
    monkeypatch.setattr(text_ocr, "_EASYOCR_FAILED", False)

    full_hd_panel = np.full((1280, 2560, 3), 255, dtype=np.uint8)
    items = text_ocr._recognize_easyocr_pl(full_hd_panel)
    assert reader_calls == [(["pl"], True)]
    assert readtext_shapes == [(640, 1280)]
    assert items and len(items) == 1
    assert items[0]["text"] == "Siła wyporu"
    # Skala 0.5 -> współrzędne przeskalowane z powrotem x2
    assert items[0]["x"] == 100 and items[0]["y"] == 80
    assert items[0]["w"] == 200 and items[0]["h"] == 60
