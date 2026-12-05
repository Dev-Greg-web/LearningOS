"""
Cel pliku:
    Moduł ekstrakcji wiedzy z lokalnych źródeł użytkownika (`Moje źródła`) dla
    trybu bez wyszukiwania w sieci: obsługuje PDF, DOCX, TXT/MD/RTF, arkusze
    XLSX/XLS/CSV (Markdown), prezentacje PPTX (slajdy + notatki), obrazy PNG/JPG/WEBP,
    pliki audio MP3/WAV/M4A (transkrypcja, jeśli dostępny Whisper) oraz linki
    YouTube (transkrypcja) i WWW (oczyszczony tekst artykułu).

Format danych wejściowych:
    - Lista ścieżek plików, ścieżka do folderu lokalnego (`Brain`) z podfolderami
      lub lista surowych adresów URL (w tym osadzonych w `.txt` / `.md`).

Format danych wyjściowych:
    - Lista obiektów `SourceItem` (status, liczba znaków, typ, tekst, ścieżka obrazu)
      oraz scalony kontekst tekstowy z nagłówkami `=== ŹRÓDŁO: nazwa ===`.

Klucze używane z `config.json`:
    - Brak (opcjonalne biblioteki wykrywane dynamicznie w środowisku Python).
"""

from __future__ import annotations

import csv
import io
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from pydantic import BaseModel

SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules", ".pytest_cache"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a"}
TEXT_EXTS = {".txt", ".md", ".rtf"}
SPREADSHEET_EXTS = {".xlsx", ".xls", ".csv"}

URL_REGEX = re.compile(r"https?://[^\s<>()\"'\]]+", flags=re.IGNORECASE)


class SourceItem(BaseModel):
    """Pojedyncze przetworzone źródło lokalne lub link w kolejce użytkownika."""

    id: str
    name: str
    source_type: str
    icon: str
    status: str = "ok"  # ok | error | skipped
    error: str = ""
    char_count: int = 0
    text: str = ""
    file_path: str | None = None
    is_image: bool = False
    enabled: bool = True


class SourceLoader:
    """Ekstrahuje treść ze wszystkich obsługiwanych formatów plików i linków."""

    @staticmethod
    def _icon_for_type(source_type: str) -> str:
        mapping = {
            "pdf": "📕",
            "docx": "📘",
            "text": "📄",
            "spreadsheet": "📊",
            "pptx": "📽️",
            "image": "🖼️",
            "audio": "🎵",
            "youtube": "🎬",
            "web": "🌐",
            "unsupported": "⚠️",
        }
        return mapping.get(source_type, "📎")

    @staticmethod
    def extract_links_from_text(text: str) -> list[str]:
        """Wykrywa unikalne adresy `http(s)://` (w tym linki YouTube) wewnątrz tekstu."""
        seen: set[str] = set()
        found: list[str] = []
        for match in URL_REGEX.findall(text or ""):
            cleaned = match.rstrip(".,;:!?)")
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                found.append(cleaned)
        return found

    @staticmethod
    def is_youtube_url(url: str) -> bool:
        """Sprawdza, czy adres URL wskazuje na film YouTube."""
        host = (urlparse(url).netloc or "").lower()
        return any(dom in host for dom in ("youtube.com", "youtu.be"))

    @staticmethod
    def extract_youtube_video_id(url: str) -> str | None:
        """Wyciąga identyfikator filmu YouTube z adresów watch/youtu.be/shorts."""
        parsed = urlparse(url.strip())
        host = (parsed.netloc or "").lower()
        if "youtu.be" in host:
            vid = parsed.path.strip("/").split("/")[0]
            return vid or None
        if "youtube.com" in host:
            qs = parse_qs(parsed.query)
            if "v" in qs and qs["v"]:
                return qs["v"][0]
            parts = [p for p in parsed.path.split("/") if p]
            for marker in ("shorts", "embed", "live"):
                if marker in parts:
                    idx = parts.index(marker)
                    if idx + 1 < len(parts):
                        return parts[idx + 1]
        return None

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
                md = SourceLoader._rows_to_markdown(rows)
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
            return SourceLoader._rows_to_markdown(rows)

        if ext == ".xlsx":
            import openpyxl

            wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
            sheets_out: list[str] = []
            try:
                for sheet_name in wb.sheetnames:
                    ws = wb[sheet_name]
                    rows = [[str(v) if v is not None else "" for v in row] for row in ws.iter_rows(values_only=True)]
                    md = SourceLoader._rows_to_markdown(rows)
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
                md = SourceLoader._rows_to_markdown(rows)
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
                    md = SourceLoader._rows_to_markdown(rows)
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

    @staticmethod
    def parse_image(path: Path) -> str:
        """Odczytuje metadane obrazu (wymiary/format) oraz opcjonalny tekst OCR."""
        from PIL import Image

        with Image.open(str(path)) as img:
            width, height = img.size
            fmt = img.format or path.suffix.lstrip(".").upper()
            ocr_text = ""
            try:
                import pytesseract  # type: ignore[import-not-found]

                ocr_text = (pytesseract.image_to_string(img, lang="pol+eng") or "").strip()
            except Exception:
                ocr_text = ""

        summary = f"Obraz użytkownika: {path.name} ({fmt}, {width}x{height} px)."
        if ocr_text:
            summary += f"\nTekst odczytany z obrazu (OCR):\n{ocr_text}"
        return summary

    @staticmethod
    def parse_audio(path: Path) -> str:
        """Transkrybuje lokalny plik audio (.mp3/.wav/.m4a) przy użyciu faster-whisper lub whisper."""
        try:
            from faster_whisper import WhisperModel  # type: ignore[import-not-found]

            model = WhisperModel("base", device="cpu", compute_type="int8")
            segments, _ = model.transcribe(str(path), language="pl")
            transcript = " ".join((seg.text or "").strip() for seg in segments if (seg.text or "").strip())
            if transcript:
                return transcript
        except ImportError:
            pass

        try:
            import whisper  # type: ignore[import-not-found]

            model = whisper.load_model("base")
            result = model.transcribe(str(path), language="pl")
            transcript = str(result.get("text") or "").strip()
            if transcript:
                return transcript
        except ImportError:
            pass

        raise RuntimeError(
            "Brak zainstalowanego silnika transkrypcji audio (faster-whisper / openai-whisper) — pominięto audio."
        )

    @staticmethod
    def fetch_youtube_transcript(url: str) -> str:
        """Pobiera napisy/transkrypcję filmu YouTube bez pobierania pliku wideo."""
        vid = SourceLoader.extract_youtube_video_id(url)
        if not vid:
            raise ValueError(f"Nieprawidłowy adres YouTube: {url}")

        # 1. Próba przez youtube-transcript-api (obsługa API v1.x oraz starszego v0.6)
        try:
            from youtube_transcript_api import YouTubeTranscriptApi

            if hasattr(YouTubeTranscriptApi, "fetch"):
                api = YouTubeTranscriptApi()
                fetched = api.fetch(vid, languages=["pl", "en"])
                lines = [getattr(snip, "text", "").strip() for snip in fetched]
            else:
                entries = YouTubeTranscriptApi.get_transcript(vid, languages=["pl", "en"])
                lines = [str(item.get("text") or "").strip() for item in entries]
            text = re.sub(r"\s+", " ", " ".join(l for l in lines if l)).strip()
            if text:
                return text
        except Exception:
            pass

        # 2. Fallback przez `yt_dlp --skip-download --write-auto-sub` do pliku tymczasowego VTT
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            cmd = [
                sys.executable,
                "-m",
                "yt_dlp",
                "--skip-download",
                "--write-auto-sub",
                "--write-sub",
                "--sub-langs",
                "pl.*,en.*",
                "--sub-format",
                "vtt",
                "-o",
                str(tmp_path / f"{vid}.%(ext)s"),
                url,
            ]
            subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            vtt_files = sorted(tmp_path.glob("*.vtt"))
            if vtt_files:
                vtt_raw = vtt_files[0].read_text(encoding="utf-8", errors="replace")
                cleaned_lines = []
                for line in vtt_raw.splitlines():
                    s = line.strip()
                    if not s or s.startswith("WEBVTT") or "-->" in s or s.startswith("Kind:") or s.startswith("Language:"):
                        continue
                    s = re.sub(r"<[^>]+>", "", s)
                    if s and (not cleaned_lines or cleaned_lines[-1] != s):
                        cleaned_lines.append(s)
                text = " ".join(cleaned_lines).strip()
                if text:
                    return text

        raise RuntimeError(f"Brak dostępnych napisów/transkrypcji dla filmu YouTube: {url}")

    @staticmethod
    def fetch_web_article(url: str, timeout_sec: int = 15) -> str:
        """Pobiera oczyszczoną treść artykułu WWW przez `requests` + `BeautifulSoup`."""
        import requests
        from bs4 import BeautifulSoup

        resp = requests.get(
            url,
            timeout=timeout_sec,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) VideoFactory/1.0"},
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "aside"]):
            tag.decompose()

        title = soup.title.string.strip() if soup.title and soup.title.string else ""
        main_node = soup.find("article") or soup.find("main") or soup.body or soup
        blocks = [
            re.sub(r"\s+", " ", el.get_text(" ", strip=True))
            for el in main_node.find_all(["h1", "h2", "h3", "p", "li"])
        ]
        blocks = [b for b in blocks if len(b) > 20]
        if not blocks:
            raw_text = re.sub(r"\s+", " ", main_node.get_text(" ", strip=True)).strip()
            blocks = [raw_text] if raw_text else []

        body_text = "\n".join(blocks).strip()
        if title and body_text:
            return f"{title}\n\n{body_text}"
        return body_text

    @classmethod
    def load_file(cls, path: Path) -> tuple[SourceItem, list[str]]:
        """Parsuje pojedynczy plik z dysku; nigdy nie przerywa przy uszkodzonym/nieobsługiwanym pliku."""
        ext = path.suffix.lower()
        item_id = f"src_{uuid.uuid4().hex[:10]}"
        detected_links: list[str] = []

        if ext == ".pdf":
            stype = "pdf"
        elif ext == ".docx":
            stype = "docx"
        elif ext in TEXT_EXTS:
            stype = "text"
        elif ext in SPREADSHEET_EXTS:
            stype = "spreadsheet"
        elif ext == ".pptx":
            stype = "pptx"
        elif ext in IMAGE_EXTS:
            stype = "image"
        elif ext in AUDIO_EXTS:
            stype = "audio"
        else:
            return (
                SourceItem(
                    id=item_id,
                    name=path.name,
                    source_type="unsupported",
                    icon=cls._icon_for_type("unsupported"),
                    status="skipped",
                    error=f"Nieobsługiwany format pliku: {ext or '(brak rozszerzenia)'}",
                    file_path=str(path.resolve()),
                    enabled=False,
                ),
                [],
            )

        try:
            if stype == "pdf":
                text = cls.parse_pdf(path)
            elif stype == "docx":
                text = cls.parse_docx(path)
            elif stype == "text":
                text = cls.parse_text(path)
                detected_links = cls.extract_links_from_text(text)
            elif stype == "spreadsheet":
                text = cls.parse_spreadsheet(path)
            elif stype == "pptx":
                text = cls.parse_pptx(path)
            elif stype == "image":
                text = cls.parse_image(path)
            elif stype == "audio":
                text = cls.parse_audio(path)
            else:
                text = ""

            if not text and stype != "image":
                return (
                    SourceItem(
                        id=item_id,
                        name=path.name,
                        source_type=stype,
                        icon=cls._icon_for_type(stype),
                        status="skipped",
                        error="Plik nie zawiera czytelnego tekstu.",
                        file_path=str(path.resolve()),
                        enabled=False,
                    ),
                    detected_links,
                )

            return (
                SourceItem(
                    id=item_id,
                    name=path.name,
                    source_type=stype,
                    icon=cls._icon_for_type(stype),
                    status="ok",
                    char_count=len(text),
                    text=text,
                    file_path=str(path.resolve()),
                    is_image=(stype == "image"),
                    enabled=True,
                ),
                detected_links,
            )
        except Exception as exc:
            return (
                SourceItem(
                    id=item_id,
                    name=path.name,
                    source_type=stype,
                    icon=cls._icon_for_type(stype),
                    status="error",
                    error=str(exc),
                    file_path=str(path.resolve()),
                    is_image=(stype == "image"),
                    enabled=False,
                ),
                detected_links,
            )

    @classmethod
    def load_url(cls, url: str) -> SourceItem:
        """Pobiera treść z linku YouTube (transkrypcja) lub WWW (artykuł)."""
        clean_url = (url or "").strip()
        item_id = f"src_{uuid.uuid4().hex[:10]}"
        is_yt = cls.is_youtube_url(clean_url)
        stype = "youtube" if is_yt else "web"

        try:
            text = cls.fetch_youtube_transcript(clean_url) if is_yt else cls.fetch_web_article(clean_url)
            if not text:
                return SourceItem(
                    id=item_id,
                    name=clean_url,
                    source_type=stype,
                    icon=cls._icon_for_type(stype),
                    status="skipped",
                    error="Nie udało się wyciągnąć treści spod wskazanego adresu.",
                    enabled=False,
                )
            return SourceItem(
                id=item_id,
                name=clean_url,
                source_type=stype,
                icon=cls._icon_for_type(stype),
                status="ok",
                char_count=len(text),
                text=text,
                enabled=True,
            )
        except Exception as exc:
            return SourceItem(
                id=item_id,
                name=clean_url,
                source_type=stype,
                icon=cls._icon_for_type(stype),
                status="error",
                error=str(exc),
                enabled=False,
            )

    @classmethod
    def load_urls(cls, urls: list[str]) -> list[SourceItem]:
        """Przetwarza listę unikalnych linków YouTube/WWW bez przerywania przy pojedynczych błędach."""
        seen: set[str] = set()
        items: list[SourceItem] = []
        for raw in urls:
            for url in cls.extract_links_from_text(raw):
                if url in seen:
                    continue
                seen.add(url)
                items.append(cls.load_url(url))
        return items

    @classmethod
    def load_files(cls, paths: list[Path], extra_links: list[str] | None = None) -> list[SourceItem]:
        """Przetwarza listę plików oraz wykryte w `.txt`/`.md` lub przekazane linki."""
        items: list[SourceItem] = []
        discovered_links: list[str] = list(extra_links or [])

        for path in paths:
            if not path.is_file():
                continue
            item, links = cls.load_file(path)
            items.append(item)
            discovered_links.extend(links)

        if discovered_links:
            items.extend(cls.load_urls(discovered_links))
        return items

    @classmethod
    def load_folder(cls, folder_path: Path, extra_links: list[str] | None = None) -> list[SourceItem]:
        """Rekurencyjnie skanuje lokalny folder (np. `Brain`) i parsuje wszystkie pliki oraz linki."""
        if not folder_path.exists() or not folder_path.is_dir():
            raise FileNotFoundError(f"Podany folder nie istnieje: {folder_path}")

        collected_files: list[Path] = []
        for root, dirs, files in os.walk(folder_path):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
            for fname in sorted(files):
                if fname.startswith("."):
                    continue
                collected_files.append(Path(root) / fname)

        return cls.load_files(collected_files, extra_links=extra_links)

    @staticmethod
    def build_combined_context(
        items: list[SourceItem | dict[str, Any]],
        selected_ids: list[str] | None = None,
        max_chars: int = 80000,
    ) -> str:
        """Scala wybrane źródła w uporządkowany kontekst z nagłówkami `=== ŹRÓDŁO: nazwa ===`."""
        selected_set = set(selected_ids) if selected_ids is not None else None
        sections: list[str] = []
        total_len = 0

        for raw_item in items:
            item = raw_item if isinstance(raw_item, SourceItem) else SourceItem(**raw_item)
            if item.status != "ok" or not item.enabled or not item.text.strip():
                continue
            if selected_set is not None and item.id not in selected_set:
                continue

            header = f"=== ŹRÓDŁO: {item.name} ==="
            block = f"{header}\n{item.text.strip()}"
            if total_len + len(block) > max_chars:
                remaining = max(0, max_chars - total_len - len(header) - 32)
                if remaining > 200:
                    sections.append(f"{header}\n{item.text.strip()[:remaining]}\n[...skrócono...]")
                break
            sections.append(block)
            total_len += len(block) + 2

        return "\n\n".join(sections).strip()

    @staticmethod
    def collect_broll_images(
        items: list[SourceItem | dict[str, Any]],
        selected_ids: list[str] | None = None,
    ) -> list[str]:
        """Zwraca ścieżki do obrazów użytkownika przeznaczonych jako opcjonalne slajdy/B-roll."""
        selected_set = set(selected_ids) if selected_ids is not None else None
        images: list[str] = []
        for raw_item in items:
            item = raw_item if isinstance(raw_item, SourceItem) else SourceItem(**raw_item)
            if not item.is_image or item.status != "ok" or not item.enabled or not item.file_path:
                continue
            if selected_set is not None and item.id not in selected_set:
                continue
            if Path(item.file_path).exists():
                images.append(item.file_path)
        return images
