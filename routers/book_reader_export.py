"""
Cel pliku:
    Generator paczki ZIP z notatkami Markdown (YAML frontmatter + [[wikilinki]])
    kompatybilnymi z Obsidianem dla modułu Book Reader 3D.

Format danych wejściowych:
    Lista słowników notatek z `BookRepository.list_notes()` oraz metadane książki.

Format danych wyjściowych:
    Odpowiedź `Response` z archiwum `application/zip` zawierającym pliki `.md`.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import io
import re
import zipfile
from urllib.parse import quote

from fastapi import Response

_WIKILINK_RE = re.compile(r"\[\[([^\]\r\n]+)\]\]")


def extract_wikilinks(text: str) -> list[str]:
    """Wyciąga unikalne `[[wikilinki]]` z treści notatki pod przyszły Knowledge Graph."""
    seen: set[str] = set()
    links: list[str] = []
    for raw in _WIKILINK_RE.findall(text or ""):
        target = raw.split("|")[0].split("#")[0].strip()
        if target and target not in seen:
            seen.add(target)
            links.append(target)
    return links


def _yaml_str(val: object) -> str:
    s = str(val or "").replace("\\", "\\\\").replace('"', '\\"').replace("\r\n", " ").replace("\n", " ")
    return f'"{s}"'


def note_to_markdown(note: dict, book_title: str) -> str:
    """Renderuje pojedynczą notatkę z bazy do formatu Markdown z YAML frontmatter."""
    body = str(note.get("note_text") or "").strip()
    quote_txt = str(note.get("highlight_quote") or "").strip()
    links = extract_wikilinks(body)
    page_num = int(note.get("page_number") or 1)
    lines = [
        "---",
        f"id: {_yaml_str(note.get('id') or '')}",
        "type: ksiazka",
        f"source: {_yaml_str(book_title)}",
        f"page: {page_num}",
        "tags: []",
        "links:\n" + "\n".join(f"  - {_yaml_str(l)}" for l in links) if links else "links: []",
        f"created: {_yaml_str(note.get('updated_at') or '')}",
        "---",
        "",
    ]
    if quote_txt:
        lines.extend([f"> {quote_txt}", ""])
    if body:
        lines.extend([body, ""])
    return "\n".join(lines)


def build_notes_zip_response(notes: list[dict], book_title: str) -> Response:
    """Pakuje wszystkie notatki książki do pliku `.zip` gotowego do vaultu Obsidiana."""
    buf = io.BytesIO()
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", (book_title or "book").replace(".pdf", ""))[:40].strip("_") or "book"
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, note in enumerate(notes, start=1):
            page_num = int(note.get("page_number") or 1)
            nid = str(note.get("id") or idx)[-6:]
            fname = f"SecondBrain/{slug}_str{page_num}_{nid}.md"
            zf.writestr(fname, note_to_markdown(note, book_title))
    encoded = quote(f"{slug}_second_brain.zip")
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded}"},
    )
