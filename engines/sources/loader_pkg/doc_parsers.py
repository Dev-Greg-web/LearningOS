"""
Cel pliku:
    Ekstraktory tekstu z dokumentów lokalnych: PDF, DOCX, TXT/MD/RTF, arkuszy XLSX/XLS/CSV i prezentacji PPTX.

Format danych wejściowych:
    Ścieżka pliku dokumentu na dysku.

Format danych wyjściowych:
    Czysty tekst / Markdown gotowy do kontekstu scenariusza i generowania wideo.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import re

import csv
import io
import subprocess
import sys
from pathlib import Path
from typing import Any


class SourceDocParsersMixin:
    """Metody statyczne parsujące dokumenty tekstowe, arkusze i prezentacje."""

    @staticmethod
    def parse_pdf(path: Path) -> str:
        """Wyciąga czysty tekst z pliku `.pdf` za pomocą PyMuPDF (`fitz`)."""
        import fitz

        chunks: list[str] = []
        with fitz.open(str(path)) as doc:
            for page_idx, page in enumerate(doc, start=1):
                page_text = (page.get_text("text") or "").strip()
                if page_text:
                    chunks.append(f"[Strona {page_idx}]\n{page_text}")
        return "\n\n".join(chunks).strip()

    @staticmethod
    def parse_docx(path: Path) -> str:
        """Wyciąga akapity oraz tabele z pliku Word `.docx` (`python-docx`)."""
        from docx import Document

        doc = Document(str(path))
        parts: list[str] = []
        for p in doc.paragraphs:
            txt = (p.text or "").strip()
            if txt:
                parts.append(txt)

        for table in doc.tables:
            rows = []
            for row in table.rows:
                cells = [re.sub(r"\s+", " ", (c.text or "").strip()) for c in row.cells]
                rows.append(cells)
            if rows:
                md = SourceDocParsersMixin._rows_to_markdown(rows)
                if md:
                    parts.append(md)
        return "\n\n".join(parts).strip()

    @staticmethod
    def parse_text(path: Path) -> str:
        """Czyta pliki `.txt`, `.md` i `.rtf` (usuwając znaczniki formatujące RTF)."""
        raw = path.read_text(encoding="utf-8", errors="replace")
        if path.suffix.lower() == ".rtf":
            # Usuń grupy RTF i sekwencje sterujące, zachowując akapity i czytelny tekst
            text = re.sub(r"\\par[d]?\b", "\n", raw)
            text = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: bytes.fromhex(m.group(1)).decode("cp1250", errors="replace"), text)
            text = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", text)
            text = re.sub(r"[{}]", "", text)
            text = re.sub(r"\n{3,}", "\n\n", text)
            return text.strip()
        return raw.strip()

    @staticmethod
    def _rows_to_markdown(rows: list[list[str]]) -> str:
        """Zamienia dwuwymiarową tablicę wierszy na czytelną tabelę Markdown."""
        clean_rows = [
            [str(cell if cell is not None else "").replace("|", "\\|").strip() for cell in row]
            for row in rows
            if any(str(cell or "").strip() for cell in row)
        ]
        if not clean_rows:
            return ""
        col_count = max(len(r) for r in clean_rows)
        padded = [r + [""] * (col_count - len(r)) for r in clean_rows]
        header = padded[0]
        sep = ["---"] * col_count
        lines = [
            "| " + " | ".join(header) + " |",
            "| " + " | ".join(sep) + " |",
        ]
        for row in padded[1:]:
            lines.append("| " + " | ".join(row) + " |")
        return "\n".join(lines)

    @staticmethod
    def parse_spreadsheet(path: Path) -> str:
        """Konwertuje `.xlsx`, `.xls` lub `.csv` na czytelne tabele Markdown z nagłówkami."""
        ext = path.suffix.lower()
        if ext == ".csv":
            raw = path.read_text(encoding="utf-8-sig", errors="replace")
            sample = raw[:2048]
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            except Exception:
                dialect = csv.excel
            reader = csv.reader(io.StringIO(raw), dialect=dialect)
            rows = list(reader)
            return SourceDocParsersMixin._rows_to_markdown(rows)

        if ext == ".xlsx":
            import openpyxl

            wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
            sheets_out: list[str] = []
            try:
                for sheet_name in wb.sheetnames:
                    ws = wb[sheet_name]
                    rows = [[str(v) if v is not None else "" for v in row] for row in ws.iter_rows(values_only=True)]
                    md = SourceDocParsersMixin._rows_to_markdown(rows)
                    if md:
                        sheets_out.append(f"### Arkusz: {sheet_name}\n{md}")
            finally:
                wb.close()
            return "\n\n".join(sheets_out).strip()

        if ext == ".xls":
            # Starszy format .xls obsługiwany przez xlrd, jeśli zainstalowany
            import xlrd  # type: ignore[import-not-found]

            book = xlrd.open_workbook(str(path))
            sheets_out = []
            for idx in range(book.nsheets):
                sh = book.sheet_by_index(idx)
                rows = [[str(sh.cell_value(r, c) or "") for c in range(sh.ncols)] for r in range(sh.nrows)]
                md = SourceDocParsersMixin._rows_to_markdown(rows)
                if md:
                    sheets_out.append(f"### Arkusz: {sh.name}\n{md}")
            return "\n\n".join(sheets_out).strip()

        return ""

    @staticmethod
    def parse_pptx(path: Path) -> str:
        """Wyciąga tekst ze slajdów oraz notatki prelegenta z prezentacji `.pptx`."""
        from pptx import Presentation

        prs = Presentation(str(path))
        slides_text: list[str] = []
        for idx, slide in enumerate(prs.slides, start=1):
            lines: list[str] = []
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False) and shape.text_frame:
                    txt = (shape.text_frame.text or "").strip()
                    if txt:
                        lines.append(txt)
                if getattr(shape, "has_table", False) and shape.table:
                    rows = [
                        [re.sub(r"\s+", " ", (cell.text or "").strip()) for cell in r.cells]
                        for r in shape.table.rows
                    ]
                    md = SourceDocParsersMixin._rows_to_markdown(rows)
                    if md:
                        lines.append(md)
            notes_txt = ""
            if getattr(slide, "has_notes_slide", False) and slide.notes_slide and slide.notes_slide.notes_text_frame:
                notes_txt = (slide.notes_slide.notes_text_frame.text or "").strip()
            block = f"[Slajd {idx}]\n" + "\n".join(lines)
            if notes_txt:
                block += f"\nNotatki prelegenta: {notes_txt}"
            if lines or notes_txt:
                slides_text.append(block.strip())
        return "\n\n".join(slides_text).strip()
