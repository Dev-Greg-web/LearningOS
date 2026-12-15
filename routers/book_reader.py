"""
Cel pliku:
    Router FastAPI dla modułu Book Reader 3D (`/api/books/*`): upload plików PDF,
    lista książek, zapis postępu czytania (zakładka) oraz notatki per strona.

Format danych wejściowych:
    Żądania HTTP (MultipartFile `.pdf`, JSON z `current_page` oraz `note_text`/`highlight_quote`).

Format danych wyjściowych:
    Odpowiedzi JSON z metadanymi książek i notatek oraz strumień `FileResponse` dla PDF.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

import config_loader
from database import BookRepository, CloudRepository
from routers.auth import require_module

router = APIRouter(prefix="/api/books", tags=["book-reader"])
_REPO = BookRepository()


def _reader_user(request: Request) -> dict:
    """Wymaga sesji i dostępu do modułu przed każdym endpointem czytnika."""
    return require_module(request, "book_reader")


def _books_dir() -> Path:
    storage_path = "books" if config_loader.IS_VERCEL else "data/books"
    target = config_loader.resolve_project_path(storage_path)
    target.mkdir(parents=True, exist_ok=True)
    return target


def _public_book(book: dict) -> dict:
    """Pomija ścieżkę pliku serwera w odpowiedziach API i dodaje flagę has_server_file."""
    out = {key: value for key, value in book.items() if key != "file_path"}
    fpath = book.get("file_path")
    out["has_server_file"] = bool(fpath and Path(str(fpath)).is_file())
    return out


class BookProgressPayload(BaseModel):
    current_page: int = 1
    total_pages: int = 0
    title: str | None = None


class BookBookmarkPayload(BaseModel):
    bookmark_page: int = 1


class BookRegisterPayload(BaseModel):
    id: str | None = None
    title: str
    total_pages: int = 0
    current_page: int = 1


class BookLocalRegisterPayload(BaseModel):
    book_id: str
    title: str
    filename: str | None = None
    total_pages: int = 0
    file_size: int = 0


class BookRenamePayload(BaseModel):
    title: str


class BookNotePayload(BaseModel):
    note_text: str
    highlight_quote: str = ""


class BookAnnotationsPayload(BaseModel):
    annotations: list[dict] = []


@router.get("/{book_id}/annotations")
async def get_book_annotations(book_id: str, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    _REPO.ensure_book_record(user_id=user_id, book_id=book_id)
    items = CloudRepository().get_kv(f"book_ann_{user_id}_{book_id}", [])
    return {"annotations": items if isinstance(items, list) else []}


@router.put("/{book_id}/annotations")
async def save_book_annotations(book_id: str, payload: BookAnnotationsPayload, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    _REPO.ensure_book_record(user_id=user_id, book_id=book_id)
    CloudRepository().set_kv(f"book_ann_{user_id}_{book_id}", payload.annotations)
    return {"ok": True, "count": len(payload.annotations)}


@router.get("")
async def list_books(request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    raw = _REPO.list_books(user_id=user_id)
    by_title: dict[str, dict] = {}
    for b in raw:
        title = str(b.get("title") or "").strip()
        if not title or title == "Lokalny PDF":
            if title == "Lokalny PDF" and b.get("id"):
                _REPO.delete_book(str(b["id"]), user_id=user_id)
            continue
        key = title.lower()
        prev = by_title.get(key)
        if not prev or int(b.get("total_pages") or 0) > int(prev.get("total_pages") or 0):
            by_title[key] = b
    return {"books": [_public_book(book) for book in by_title.values()]}


@router.post("/upload")
async def upload_book(request: Request, file: UploadFile = File(...)) -> dict:
    user_id = int(_reader_user(request)["id"])
    filename = file.filename or "book.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Obsługiwane są wyłącznie pliki .pdf")

    book_id = f"book_{uuid.uuid4().hex[:10]}"
    safe_stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", Path(filename).stem)[:60] or "book"
    dest = _books_dir() / f"{book_id}_{safe_stem}.pdf"
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Przesłany plik PDF jest pusty")
    dest.write_bytes(content)

    book = _REPO.upsert_book(
        {
            "id": book_id,
            "title": Path(filename).stem,
            "file_path": str(dest),
            "total_pages": 0,
            "current_page": 1,
        },
        user_id=user_id,
    )
    return {"book": _public_book(book)}


@router.post("/register")
async def register_local_book(request: Request, payload: BookRegisterPayload) -> dict:
    """Rejestruje metadane książki otwieranej lokalnie z IndexedDB/FileReader bez ponownego uploadu."""
    user_id = int(_reader_user(request)["id"])
    book = _REPO.upsert_book(
        {
            "id": payload.id,
            "title": payload.title,
            "file_path": "",
            "total_pages": payload.total_pages,
            "current_page": payload.current_page,
        },
        user_id=user_id,
    )
    return {"book": _public_book(book)}


@router.post("/register-local")
async def register_local_pdf(request: Request, payload: BookLocalRegisterPayload) -> dict:
    """Rejestruje lokalny plik PDF w bazie bez przesyłania pliku binarnego na serwer."""
    user_id = int(_reader_user(request)["id"])
    book = _REPO.upsert_book(
        {
            "id": payload.book_id,
            "title": payload.title,
            "file_path": "",
            "total_pages": payload.total_pages,
            "current_page": 1,
        },
        user_id=user_id,
    )
    return {"book": _public_book(book)}


@router.patch("/{book_id}/rename")
async def rename_book_endpoint(book_id: str, payload: BookRenamePayload, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    new_title = payload.title.strip()
    if not new_title:
        raise HTTPException(status_code=400, detail="Nazwa książki nie może być pusta")
    existing = _REPO.get_book(book_id, user_id=user_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Nie znaleziono książki")
    updated = _REPO.upsert_book({**existing, "title": new_title}, user_id=user_id)
    return {"book": _public_book(updated)}


@router.delete("/{book_id}")
async def delete_book_endpoint(book_id: str, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    deleted = _REPO.delete_book(book_id, user_id=user_id)
    return {"ok": True, "deleted": deleted}


@router.get("/{book_id}/file")
async def get_book_file(book_id: str, request: Request):
    user_id = int(_reader_user(request)["id"])
    book = _REPO.get_book(book_id, user_id=user_id)
    if not book or not book.get("file_path"):
        return JSONResponse({"missing_local_file": True}, status_code=200)
    root = _books_dir().resolve()
    path = Path(book["file_path"]).resolve()
    if root not in path.parents or not path.is_file():
        return JSONResponse({"missing_local_file": True}, status_code=200)
    return FileResponse(path, media_type="application/pdf", filename=f"{book['title']}.pdf")


@router.patch("/{book_id}/progress")
async def update_book_progress(book_id: str, payload: BookProgressPayload, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    _REPO.ensure_book_record(user_id=user_id, book_id=book_id, title=payload.title, total_pages=payload.total_pages)
    updated = _REPO.update_progress(
        book_id=book_id,
        current_page=payload.current_page,
        total_pages=payload.total_pages,
        user_id=user_id,
    )
    return {"book": _public_book(updated)}


@router.patch("/{book_id}/bookmark")
async def update_book_bookmark(book_id: str, payload: BookBookmarkPayload, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    _REPO.ensure_book_record(user_id=user_id, book_id=book_id)
    updated = _REPO.set_bookmark(
        book_id=book_id,
        bookmark_page=payload.bookmark_page,
        user_id=user_id,
    )
    return {"book": _public_book(updated)}


@router.patch("/{book_id}/rename")
async def rename_book_endpoint(book_id: str, payload: BookRenamePayload, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    new_title = payload.title.strip()
    if not new_title:
        raise HTTPException(status_code=400, detail="Nazwa książki nie może być pusta")
    existing = _REPO.get_book(book_id, user_id=user_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Nie znaleziono książki")
    updated = _REPO.upsert_book({**existing, "title": new_title}, user_id=user_id)
    return {"book": _public_book(updated)}


@router.delete("/{book_id}")
async def delete_book(book_id: str, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    book = _REPO.get_book(book_id, user_id=user_id)
    if not book:
        raise HTTPException(status_code=404, detail="Nie znaleziono książki")
    if book.get("file_path"):
        try:
            Path(book["file_path"]).unlink(missing_ok=True)
        except OSError:
            pass
    _REPO.delete_book(book_id, user_id=user_id)
    return {"deleted": True, "id": book_id}


@router.get("/{book_id}/notes")
async def list_all_book_notes(book_id: str, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    _REPO.ensure_book_record(user_id=user_id, book_id=book_id)
    return {"notes": _REPO.list_notes(book_id, user_id=user_id)}


@router.get("/{book_id}/notes/{page}")
async def list_page_notes(book_id: str, page: int, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    _REPO.ensure_book_record(user_id=user_id, book_id=book_id)
    return {"notes": _REPO.list_notes(book_id, page_number=page, user_id=user_id)}


@router.post("/{book_id}/notes/{page}")
async def add_page_note(book_id: str, page: int, payload: BookNotePayload, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    _REPO.ensure_book_record(user_id=user_id, book_id=book_id)
    if not payload.note_text.strip() and not payload.highlight_quote.strip():
        raise HTTPException(status_code=400, detail="Notatka lub cytat nie może być pusty")
    note = _REPO.add_note(
        book_id=book_id,
        page_number=page,
        note_text=payload.note_text,
        highlight_quote=payload.highlight_quote,
        user_id=user_id,
    )
    return {"note": note}


@router.delete("/{book_id}/notes/{note_id}")
async def delete_page_note(book_id: str, note_id: str, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    if not _REPO.get_book(book_id, user_id=user_id):
        raise HTTPException(status_code=404, detail="Nie znaleziono książki")
    deleted = _REPO.delete_note(note_id, book_id, user_id=user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Nie znaleziono notatki")
    return {"deleted": True, "id": note_id}
