"""
Cel pliku:
    Główna klasa `SourceLoader` agregująca pliki, foldery (`Brain`) i linki URL w kontekst wideo.

Format danych wejściowych:
    Lista ścieżek plików, katalogów lub adresów URL.

Format danych wyjściowych:
    Listy `SourceItem`, połączony kontekst tekstowy i lista obrazów B-Roll.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import os
from typing import Any

import uuid
from pathlib import Path

from engines.sources.loader_pkg.doc_parsers import SourceDocParsersMixin
from engines.sources.loader_pkg.media_web_parsers import SourceMediaWebParsersMixin
from engines.sources.loader_pkg.models import (
    AUDIO_EXTS,
    IMAGE_EXTS,
    SKIP_DIRS,
    SPREADSHEET_EXTS,
    TEXT_EXTS,
    SourceItem,
)


class SourceLoader(SourceDocParsersMixin, SourceMediaWebParsersMixin):
    """Ekstrahuje treść ze wszystkich obsługiwanych formatów plików i linków."""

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
