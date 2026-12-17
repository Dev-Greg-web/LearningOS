"""
Cel pliku:
    Testy jednostkowe i integracyjne modułu Book Reader 3D: strumieniowe serwowanie PDF
    z obsługą `Accept-Ranges: bytes` (206 Partial Content) oraz metadane plików udostępnionych.

Format danych wejściowych:
    Tymczasowe pliki PDF w `tmp_path` oraz żądania FastAPI `TestClient`.

Format danych wyjściowych:
    Asercje pytest dla nagłówków HTTP Range, kodów 200/206/404 i pól `is_shared`/`file_url`.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

import main as app_main
from routers import book_reader as br_router


def test_public_book_marks_shared_and_local_books(tmp_path: Path) -> None:
    pdf_file = tmp_path / "fce_book.pdf"
    pdf_file.write_bytes(b"%PDF-1.4\n%test-content-0123456789")

    shared = br_router._public_book({"id": "book_1", "title": "FCE Student's Book 1.pdf", "file_path": str(pdf_file)})
    assert shared["has_server_file"] is True
    assert shared["is_shared"] is True
    assert shared["file_url"] == "/api/books/book_1/file"
    assert "file_path" not in shared

    local_only = br_router._public_book({"id": "book_2", "title": "Local.pdf", "file_path": ""})
    assert local_only["has_server_file"] is False
    assert "is_shared" not in local_only


def test_book_file_supports_range_requests_and_head(tmp_path: Path, monkeypatch) -> None:
    books_dir = tmp_path / "books"
    books_dir.mkdir()
    sample_pdf = books_dir / "book_fce_FCE.pdf"
    payload = b"%PDF-1.4\n0123456789ABCDEF"
    sample_pdf.write_bytes(payload)

    class _FakeRepo:
        def get_book(self, book_id: str, user_id: int = 1):
            if book_id == "book_fce":
                return {"id": "book_fce", "title": "FCE Student's Book 1.pdf", "file_path": str(sample_pdf)}
            if book_id == "book_missing":
                return {"id": "book_missing", "title": "Missing.pdf", "file_path": str(books_dir / "nope.pdf")}
            return None

    monkeypatch.setattr(br_router, "_REPO", _FakeRepo())
    monkeypatch.setattr(br_router, "_books_dir", lambda: books_dir)
    monkeypatch.setattr(br_router, "_reader_user", lambda req: {"id": 1, "role": "admin"})
    monkeypatch.setattr(br_router.config_loader, "IS_VERCEL", False)

    client = TestClient(app_main.app)

    head_res = client.head("/api/books/book_fce/file")
    assert head_res.status_code == 200
    assert head_res.headers.get("accept-ranges") == "bytes"
    assert head_res.headers.get("content-length") == str(len(payload))
    assert head_res.content == b""

    range_res = client.get("/api/books/book_fce/file", headers={"Range": "bytes=0-8"})
    assert range_res.status_code == 206
    assert range_res.headers.get("accept-ranges") == "bytes"
    assert range_res.headers.get("content-range") == f"bytes 0-8/{len(payload)}"
    assert range_res.content == payload[:9]

    miss_res = client.get("/api/books/book_missing/file")
    assert miss_res.status_code == 404


def test_export_book_notes_md_zip(monkeypatch) -> None:
    import io
    import zipfile

    class _FakeNotesRepo:
        def get_book(self, book_id: str, user_id: int = 1):
            return {"id": book_id, "title": "FCE Student's Book 1.pdf"}

        def list_notes(self, book_id: str, user_id: int = 1):
            return [
                {
                    "id": "bnote_123456",
                    "page_number": 14,
                    "note_text": "Sprawdź [[Present Perfect]] i [[Past Simple|czas przeszły]].",
                    "highlight_quote": "Have you ever...",
                    "updated_at": "2026-12-17T16:00:00Z",
                }
            ]

    monkeypatch.setattr(br_router, "_REPO", _FakeNotesRepo())
    monkeypatch.setattr(br_router, "_reader_user", lambda req: {"id": 1, "role": "admin"})

    client = TestClient(app_main.app)
    res = client.get("/api/books/book_fce/notes/export-md")
    assert res.status_code == 200
    assert res.headers.get("content-type") == "application/zip"

    with zipfile.ZipFile(io.BytesIO(res.content), "r") as zf:
        names = zf.namelist()
        assert len(names) == 1
        assert names[0].endswith(".md")
        md_text = zf.read(names[0]).decode("utf-8")
        assert "type: ksiazka" in md_text
        assert "page: 14" in md_text
        assert '- "Present Perfect"' in md_text
        assert '- "Past Simple"' in md_text
        assert "> Have you ever..." in md_text
