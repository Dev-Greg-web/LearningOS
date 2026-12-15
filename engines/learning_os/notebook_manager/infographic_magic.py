"""
Cel pliku:
    Ekstrakcja edytowalnych warstw Magic Layers z infografik PNG oraz eksport slajdu/infografiki do PDF.

Format danych wejściowych:
    Ścieżka do obrazu PNG lub data URL `data:image/...;base64,...`.

Format danych wyjściowych:
    Słownik warstw tekstowych + warstwa tła inpainted (data URL) lub binarny plik PDF.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any


class NotebookInfographicMagicMixin:
    """Obsługa Magic Layers (OCR + inpainting) i eksportu PNG do PDF."""

    def extract_infographic_magic_layers(self, notebook_url: str, artifact_id: str) -> dict[str, Any]:
        """Infographic v2.0 Magic Layers: rozbija infografikę na oczyszczone tło + edytowalne warstwy (cv2/OCR lub Pillow/NumPy)."""
        import numpy as np
        from PIL import Image, ImageDraw

        state = self.load_cache(notebook_url)
        art = next((a for a in state.get("artifacts", []) if a.get("id") == artifact_id), None)
        if not art:
            raise KeyError(f"Nie znaleziono artefaktu '{artifact_id}'.")

        payload = art.get("payload") or {}
        layers: list[dict[str, Any]] = []
        bg_name = f"magic_bg_{artifact_id}.png"
        bg_path = self.media_dir / bg_name

        media_url = str(art.get("media_url") or "")
        src_img_path = (self.media_dir / Path(media_url).name).resolve() if media_url else None
        width, height = 1280, 800

        if src_img_path and src_img_path.exists() and src_img_path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            pil_img = Image.open(src_img_path).convert("RGB")
            width, height = pil_img.size
            used_cv2 = False
            try:
                import cv2
                import pytesseract
                arr_bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
                ocr = pytesseract.image_to_data(pil_img, output_type=pytesseract.Output.DICT)
                mask = np.zeros((height, width), dtype=np.uint8)
                for idx_w, txt in enumerate(ocr.get("text") or []):
                    clean_w = str(txt or "").strip()
                    if not clean_w:
                        continue
                    x, y, w, h = int(ocr["left"][idx_w]), int(ocr["top"][idx_w]), int(ocr["width"][idx_w]), int(ocr["height"][idx_w])
                    cv2.rectangle(mask, (max(0, x - 4), max(0, y - 4)), (min(width, x + w + 4), min(height, y + h + 4)), 255, -1)
                    layers.append(
                        {
                            "id": f"lyr_ocr_{idx_w}",
                            "type": "text",
                            "x": x,
                            "y": y,
                            "w": max(80, w + 12),
                            "h": max(24, h + 6),
                            "text": clean_w,
                            "font_size": max(14, min(42, int(h * 0.9))),
                            "color": "#f8fafc",
                            "visible": True,
                        }
                    )
                inpainted = cv2.inpaint(arr_bgr, mask, 5, cv2.INPAINT_TELEA) if layers else arr_bgr
                cv2.imwrite(str(bg_path), inpainted)
                used_cv2 = True
            except Exception:
                used_cv2 = False

            if not used_cv2:
                # Fallback NumPy + Pillow: wykrywa pasma tekstu po wariancji luminancji i czyści je uśrednionym tłem
                arr = np.array(pil_img, dtype=np.uint8)
                gray = arr.mean(axis=2)
                row_std = gray.std(axis=1)
                active_rows = np.where(row_std > 18.0)[0]
                bg_arr = arr.copy()
                median_color = np.median(arr, axis=(0, 1)).astype(np.uint8)
                bands: list[tuple[int, int]] = []
                for r in active_rows:
                    if not bands or r - bands[-1][1] > 18:
                        bands.append((int(r), int(r)))
                    else:
                        bands[-1] = (bands[-1][0], int(r))
                for b_idx, (y0, y1) in enumerate(bands[:8]):
                    bg_arr[max(0, y0 - 2) : min(height, y1 + 3), :] = median_color
                    layers.append(
                        {
                            "id": f"lyr_band_{b_idx + 1}",
                            "type": "text",
                            "x": int(width * 0.08),
                            "y": y0,
                            "w": int(width * 0.84),
                            "h": max(32, y1 - y0),
                            "text": str(art.get("title") or f"Sekcja #{b_idx + 1}") if b_idx == 0 else f"Blok tekstowy #{b_idx + 1}",
                            "font_size": 28 if b_idx == 0 else 18,
                            "color": "#fde68a" if b_idx == 0 else "#e2e8f0",
                            "visible": True,
                        }
                    )
                Image.fromarray(bg_arr).save(bg_path)
        else:
            # Infografika strukturalna -> wyrenderuj czyste tło i pełny zestaw edytowalnych warstw
            bg_img = Image.new("RGB", (width, height), color=(11, 14, 20))
            draw = ImageDraw.Draw(bg_img)
            draw.rectangle([32, 32, width - 32, height - 32], outline=(245, 158, 11), width=3)
            bg_img.save(bg_path)

            headline = str(payload.get("headline") or art.get("title") or "Infografika")
            layers.append(
                {
                    "id": "lyr_headline",
                    "type": "text",
                    "x": 64,
                    "y": 56,
                    "w": width - 128,
                    "h": 54,
                    "text": headline,
                    "font_size": 34,
                    "color": "#fbbf24",
                    "visible": True,
                }
            )
            for s_idx, st in enumerate(payload.get("stats") or []):
                layers.append(
                    {
                        "id": f"lyr_stat_{s_idx + 1}",
                        "type": "card",
                        "x": 64 + (s_idx % 2) * 580,
                        "y": 140 + (s_idx // 2) * 140,
                        "w": 540,
                        "h": 116,
                        "text": f"{st.get('value', '')} — {st.get('label', '')}",
                        "font_size": 24,
                        "color": "#38bdf8",
                        "visible": True,
                    }
                )
            for t_idx, tk in enumerate((payload.get("takeaways") or [])[:5]):
                layers.append(
                    {
                        "id": f"lyr_take_{t_idx + 1}",
                        "type": "text",
                        "x": 64,
                        "y": 320 + t_idx * 78,
                        "w": width - 128,
                        "h": 60,
                        "text": f"• {tk}",
                        "font_size": 19,
                        "color": "#e2e8f0",
                        "visible": True,
                    }
                )

        magic_data = {
            "background_url": f"/api/notebook-manager/media/{bg_name}",
            "width": width,
            "height": height,
            "layers": layers,
        }
        art.setdefault("payload", {})["magic_layers"] = magic_data
        self.save_cache(state)
        return magic_data

    @staticmethod
    def export_png_data_url_to_pdf(png_data_url: str, title: str = "Infographic") -> bytes:
        """Konwertuje obraz PNG (data URL z Canvasa Magic Layers) na gotowy dokument PDF przez PyMuPDF."""
        import base64
        import fitz

        raw_b64 = str(png_data_url or "")
        if "," in raw_b64:
            raw_b64 = raw_b64.split(",", 1)[1]
        png_bytes = base64.b64decode(raw_b64)
        doc = fitz.open()
        img_doc = fitz.open(stream=png_bytes, filetype="png")
        rect = img_doc[0].rect
        page = doc.new_page(width=rect.width, height=rect.height)
        page.insert_image(rect, stream=png_bytes)
        pdf_bytes = doc.tobytes()
        doc.close()
        img_doc.close()
        return pdf_bytes
