"""
Cel pliku:
    Główny procesor komiksów PDF i plansz graficznych (`ComicProcessor`), łączący
    renderowanie stron (`PyMuPDF`), cięcie kadrów (`panel_vision`) oraz odczyt dialogów (`text_ocr`).

Format danych wejściowych:
    Lista ścieżek plików `.pdf`, `.png`, `.jpg`, `.jpeg`, `.webp`, katalog wyjściowy oraz opcjonalny tytuł i `temp_root`.

Format danych wyjściowych:
    Słownik projektu komiksowego (`pages`, `panels`, `default_cast`, `voice_cast`).

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from typing import Any

from config_loader import resolve_project_path

from engines.learning_os.notebook_manager.comic.panel_vision import (
    classify_bubble_role,
    compute_panel_focus_box,
    detect_panels_opencv,
)
from engines.learning_os.notebook_manager.comic.text_ocr import (
    clean_ocr_polish_text,
    extract_panel_ocr_blocks,
    is_meaningful_comic_text,
    normalize_comic_tts_text,
    sort_reading_order,
)

DEFAULT_COMIC_CAST: dict[str, str] = {
    "narrator": "pl-PL-MarekNeural",
    "speaker_m": "pl-PL-MarekNeural",
    "speaker_f": "pl-PL-ZofiaNeural",
}


class ComicProcessor:
    """Przetwarza pliki komiksowe (PDF / plansze PNG/JPG) na hierarchię Strona -> Kadr -> Kwestia."""

    SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

    @staticmethod
    def _to_temp_url(path: Path, temp_root: Path | None) -> str:
        if temp_root is None:
            return ""
        try:
            rel = path.resolve().relative_to(temp_root.resolve())
            return f"/temp/{rel.as_posix()}"
        except Exception:
            return ""

    @classmethod
    def _extract_pdf_page_blocks(cls, page: Any, scale_x: float, scale_y: float) -> list[dict[str, Any]]:
        blocks: list[dict[str, Any]] = []
        for blk in page.get_text("blocks") or []:
            if len(blk) < 5:
                continue
            x0, y0, x1, y1, text = blk[0], blk[1], blk[2], blk[3], str(blk[4] or "")
            clean = clean_ocr_polish_text(text)
            if not is_meaningful_comic_text(clean):
                continue
            blocks.append(
                {
                    "x": int(round(x0 * scale_x)),
                    "y": int(round(y0 * scale_y)),
                    "w": max(10, int(round((x1 - x0) * scale_x))),
                    "h": max(10, int(round((y1 - y0) * scale_y))),
                    "text": clean,
                }
            )
        return blocks

    @classmethod
    def _compute_files_sha256(cls, file_paths: list[Path], dpi: int) -> str:
        hasher = hashlib.sha256()
        for src_path in file_paths:
            if not src_path.exists() or not src_path.is_file():
                continue
            with src_path.open("rb") as fh:
                while chunk := fh.read(65536):
                    hasher.update(chunk)
            hasher.update(b"\x00")
        hasher.update(f"dpi={dpi}".encode("utf-8"))
        return hasher.hexdigest()

    @classmethod
    def _load_cached_comic(cls, cache_file: Path, title: str, temp_root: Path | None) -> dict[str, Any] | None:
        if not cache_file.is_file():
            return None
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
        except Exception:
            return None
        panels = cached.get("panels") if isinstance(cached, dict) else None
        if not isinstance(panels, list) or not panels:
            return None
        for panel in panels:
            img_path = Path(str(panel.get("image_path") or ""))
            if not img_path.is_file():
                return None
            if temp_root is not None:
                refreshed_url = cls._to_temp_url(img_path, temp_root)
                if not refreshed_url:
                    return None
                panel["image_url"] = refreshed_url
        if title.strip():
            cached["title"] = title.strip()
        return cached

    @classmethod
    def process_comic(
        cls,
        file_paths: list[Path],
        output_dir: Path,
        title: str = "",
        temp_root: Path | None = None,
        dpi: int = 200,
    ) -> dict[str, Any]:
        """Tnie PDF/plansze komiksu na kadry przez OpenCV, odczytuje tekst OCR i przypisuje role."""
        digest = cls._compute_files_sha256(file_paths, dpi=dpi)
        cache_dir = resolve_project_path("temp/comics/cache")
        cache_file = cache_dir / f"{digest[:16]}.json"
        cached_result = cls._load_cached_comic(cache_file, title=title, temp_root=temp_root)
        if cached_result is not None:
            return cached_result

        output_dir.mkdir(parents=True, exist_ok=True)
        comic_id = f"comic_{uuid.uuid4().hex[:10]}"
        page_entries: list[dict[str, Any]] = []
        all_panels: list[dict[str, Any]] = []
        page_counter = 0

        for src_path in file_paths:
            if not src_path.exists() or not src_path.is_file():
                continue
            ext = src_path.suffix.lower()
            if ext == ".pdf":
                import pymupdf as fitz

                doc = fitz.open(str(src_path))
                try:
                    mat = fitz.Matrix(dpi / 72.0, dpi / 72.0)
                    for pdf_page in doc:
                        page_counter += 1
                        pix = pdf_page.get_pixmap(matrix=mat, alpha=False)
                        page_img_path = output_dir / f"page_{page_counter:03d}.png"
                        pix.save(str(page_img_path))
                        scale_x = pix.width / max(1.0, float(pdf_page.rect.width))
                        scale_y = pix.height / max(1.0, float(pdf_page.rect.height))
                        text_blocks = cls._extract_pdf_page_blocks(pdf_page, scale_x, scale_y)
                        page_data, panels_data = cls._process_single_page(
                            page_counter, page_img_path, text_blocks, output_dir, temp_root
                        )
                        page_entries.append(page_data)
                        all_panels.extend(panels_data)
                finally:
                    doc.close()
            elif ext in cls.SUPPORTED_IMAGE_EXTS:
                page_counter += 1
                page_data, panels_data = cls._process_single_page(
                    page_counter, src_path, [], output_dir, temp_root
                )
                page_entries.append(page_data)
                all_panels.extend(panels_data)

        resolved_title = (title or "").strip() or (file_paths[0].stem if file_paths else "Komiks edukacyjny")
        result = {
            "comic_id": comic_id,
            "title": resolved_title,
            "source_kind": "comic",
            "default_cast": dict(DEFAULT_COMIC_CAST),
            "voice_cast": dict(DEFAULT_COMIC_CAST),
            "page_count": len(page_entries),
            "panel_count": len(all_panels),
            "dialogue_count": sum(len(p.get("dialogues", [])) for p in all_panels),
            "pages": page_entries,
            "panels": all_panels,
        }
        try:
            cache_dir.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
        return result

    @classmethod
    def _process_single_page(
        cls,
        page_number: int,
        page_image_path: Path,
        text_blocks: list[dict[str, Any]],
        output_dir: Path,
        temp_root: Path | None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        import cv2

        img_bgr = cv2.imread(str(page_image_path))
        if img_bgr is None:
            raise ValueError(f"Nie udało się wczytać obrazu strony komiksu: {page_image_path}")
        h_img, w_img = img_bgr.shape[:2]

        panel_boxes = detect_panels_opencv(page_image_path)
        page_panels: list[dict[str, Any]] = []

        for p_idx, box in enumerate(panel_boxes, start=1):
            px, py, pw, ph = box["x"], box["y"], box["w"], box["h"]
            crop_bgr = img_bgr[py : py + ph, px : px + pw]
            panel_id = f"panel_p{page_number:02d}_{p_idx:02d}"
            panel_path = output_dir / f"{panel_id}.png"
            cv2.imwrite(str(panel_path), crop_bgr)

            local_blocks = [
                {
                    "x": max(0, blk["x"] - px),
                    "y": max(0, blk["y"] - py),
                    "w": max(1, min(pw - max(0, blk["x"] - px), blk["w"])),
                    "h": max(1, min(ph - max(0, blk["y"] - py), blk["h"])),
                    "text": blk["text"],
                }
                for blk in text_blocks
                if px <= (blk["x"] + blk["w"] / 2.0) <= px + pw and py <= (blk["y"] + blk["h"] / 2.0) <= py + ph
            ]
            local_blocks = sort_reading_order(local_blocks) if local_blocks else extract_panel_ocr_blocks(crop_bgr)

            dialogues: list[dict[str, Any]] = []
            turn_idx = 0
            for d_idx, blk in enumerate(local_blocks, start=1):
                lx, ly, lw, lh = blk["x"], blk["y"], blk["w"], blk["h"]
                pad = 10
                bubble_crop = crop_bgr[max(0, ly - pad) : min(ph, ly + lh + pad), max(0, lx - pad) : min(pw, lx + lw + pad)]
                role, btype = classify_bubble_role(
                    blk["text"], crop_bgr=bubble_crop, rel_y_center=(ly + lh / 2.0) / max(1, ph), turn_index=turn_idx
                )
                if role != "narrator":
                    turn_idx += 1
                raw_txt = blk["text"]
                dialogues.append(
                    {
                        "id": f"{panel_id}_dlg_{d_idx:02d}",
                        "role": role,
                        "bubble_type": btype,
                        "text": raw_txt,
                        "subtitle_text": raw_txt,
                        "tts_text": normalize_comic_tts_text(raw_txt),
                        "bbox": {"x": lx, "y": ly, "w": lw, "h": lh},
                        "focus_box": [round(lx / max(1, pw), 4), round(ly / max(1, ph), 4), round(lw / max(1, pw), 4), round(lh / max(1, ph), 4)],
                        "voice_override": None,
                        "audio_path": None,
                        "audio_url": None,
                        "duration_sec": 0.0,
                    }
                )

            if not dialogues:
                fallback_txt = f"Kadr {p_idx} ze strony {page_number}."
                dialogues = [
                    {
                        "id": f"{panel_id}_dlg_01",
                        "role": "narrator",
                        "bubble_type": "narrative_box",
                        "text": fallback_txt,
                        "subtitle_text": fallback_txt,
                        "tts_text": normalize_comic_tts_text(fallback_txt),
                        "bbox": {"x": 0, "y": 0, "w": pw, "h": ph},
                        "focus_box": [0.15, 0.15, 0.70, 0.70],
                        "voice_override": None,
                        "audio_path": None,
                        "audio_url": None,
                        "duration_sec": 0.0,
                    }
                ]

            page_panels.append(
                {
                    "panel_id": panel_id,
                    "page_number": page_number,
                    "panel_index": p_idx,
                    "image_path": str(panel_path.resolve()),
                    "image_url": cls._to_temp_url(panel_path, temp_root),
                    "width": int(pw),
                    "height": int(ph),
                    "bbox": box,
                    "focus_box": compute_panel_focus_box(dialogues),
                    "dialogues": dialogues,
                }
            )

        return {"page_number": page_number, "width": int(w_img), "height": int(h_img), "panels": page_panels}, page_panels