"""
Cel pliku:
    Ekstraktory źródeł multimedialnych i internetowych: obrazy, transkrypcja audio (Whisper), YouTube i WWW.

Format danych wejściowych:
    Ścieżka do pliku obrazu/audio lub adres URL (YouTube / artykuł WWW).

Format danych wyjściowych:
    Opis obrazu, transkrypcja audio/YouTube lub oczyszczona treść strony WWW.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import subprocess
import sys

import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from engines.sources.loader_pkg.models import URL_REGEX


class SourceMediaWebParsersMixin:
    """Obsługa obrazów, plików audio, linków YouTube oraz stron WWW."""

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
        vid = SourceMediaWebParsersMixin.extract_youtube_video_id(url)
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
