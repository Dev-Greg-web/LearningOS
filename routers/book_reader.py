"""
Cel pliku:
    Router FastAPI dla modułu Book Reader 3D (`/api/books/*`): rejestracja i upload PDF,
    lista książek, zmiana nazwy, usuwanie, zakładka postępu, notatki oraz adnotacje Smart Workbook.

Format danych wejściowych:
    Żądania HTTP (MultipartFile `.pdf`, JSON z `current_page`, `title`, `note_text`, `annotations`).

Format danych wyjściowych:
    Odpowiedzi JSON z metadanymi książek, notatek i adnotacji oraz strumień `FileResponse` dla PDF.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

import config_loader
from database import BookRepository, CloudRepository
from routers.auth import require_module
from routers.book_reader_blob import create_client_upload_token, get_blob_token, is_private_blob_url, proxy_private_blob, upload_bytes_to_blob
from routers.book_reader_export import build_notes_zip_response
from routers.book_reader_schemas import (
    BlobTokenPayload,
    BookAnnotationsPayload,
    BookBookmarkPayload,
    BookLocalRegisterPayload,
    BookNotePayload,
    BookProgressPayload,
    BookRegisterPayload,
    BookRenamePayload,
)
from routers.book_reader_stream import stream_pdf_response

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


def _public_book(book: dict | None) -> dict:
    """Pomija ścieżkę pliku serwera w odpowiedziach API i bezpiecznie sprawdza has_server_file."""
    if not book:
        return {}
    out = {key: value for key, value in book.items() if key != "file_path"}
    cloud_url = str(book.get("file_url") or "").strip()
    if cloud_url:
        out["file_url"] = f"/api/books/{book['id']}/file" if is_private_blob_url(cloud_url) and book.get("id") else cloud_url
        out["has_server_file"] = True
        out["is_shared"] = True
        return out
    fpath = str(book.get("file_path") or "").strip()
    has_file = False
    if fpath and not config_loader.IS_VERCEL:
        try:
            has_file = Path(fpath).is_file()
        except OSError:
            has_file = False
    out["has_server_file"] = has_file
    if has_file and book.get("id"):
        out["is_shared"] = True
        out["file_url"] = f"/api/books/{book['id']}/file"
    return out


@router.get("")
async def list_books(request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    try:
        raw = _REPO.list_books(user_id=user_id)
    except Exception:
        from database import init_db
        init_db()
        raw = _REPO.list_books(user_id=user_id)
    books = []
    for b in raw:
        title = str(b.get("title") or "").strip()
        if not title or title == "Lokalny PDF":
            if title == "Lokalny PDF" and b.get("id"):
                try:
                    _REPO.delete_book(str(b["id"]), user_id=user_id)
                except Exception:
                    pass
            continue
        books.append(b)
    return {"books": [_public_book(book) for book in books]}


@router.post("/upload")
async def upload_book(request: Request, file: UploadFile = File(...), book_id: str | None = Form(None)) -> dict:
    user_id = int(_reader_user(request)["id"])
    if config_loader.IS_VERCEL:
        raise HTTPException(status_code=503, detail="Na Vercel PDF należy wysłać bezpośrednio do Vercel Blob przez /api/books/blob-token.")
    filename = file.filename or "book.pdf"
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Obsługiwane są wyłącznie pliki .pdf")

    book_id = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(book_id or "")).strip("_")[:80] or f"book_{uuid.uuid4().hex[:10]}"
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Przesłany plik PDF jest pusty")
    file_hash = hashlib.sha256(content).hexdigest()

    file_url = ""
    dest_str = ""
    if get_blob_token():
        file_url = await upload_bytes_to_blob(book_id, filename, content)
    else:
        safe_stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", Path(filename).stem)[:60] or "book"
        dest = _books_dir() / f"{book_id}_{safe_stem}.pdf"
        dest.write_bytes(content)
        dest_str = str(dest)

    book = _REPO.upsert_book(
        {"id": book_id, "title": filename, "file_path": dest_str, "file_url": file_url, "file_size": len(content), "file_hash": file_hash, "total_pages": 0, "current_page": 1},
        user_id=user_id,
    )
    return {"book": _public_book(book)}


@router.post("/blob-token")
async def get_book_blob_token(request: Request, payload: BlobTokenPayload) -> dict:
    _reader_user(request)
    return {**create_client_upload_token(payload.book_id, payload.filename), "cloud_required": bool(config_loader.IS_VERCEL)}


@router.post("/register")
async def register_local_book(request: Request, payload: BookRegisterPayload) -> dict:
    user_id = int(_reader_user(request)["id"])
    book = _REPO.upsert_book(
        {"id": payload.id, "title": payload.title, "file_path": "", "total_pages": payload.total_pages, "current_page": payload.current_page},
        user_id=user_id,
    )
    return {"book": _public_book(book)}


@router.post("/register-local")
async def register_local_pdf(request: Request, payload: BookLocalRegisterPayload) -> dict:
    user_id = int(_reader_user(request)["id"])
    book = _REPO.upsert_book(
        {"id": payload.book_id, "title": payload.title, "file_path": "", "file_url": payload.file_url, "file_size": payload.file_size, "total_pages": payload.total_pages, "current_page": 1},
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
        updated = _REPO.upsert_book(
            {"id": book_id, "title": new_title, "file_path": "", "total_pages": 1, "current_page": 1},
            user_id=user_id,
        )
    else:
        updated = _REPO.upsert_book({**existing, "title": new_title}, user_id=user_id)
    return {"book": _public_book(updated)}


@router.delete("/{book_id}")
async def delete_book_endpoint(book_id: str, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    book = _REPO.get_book(book_id, user_id=user_id)
    if book and book.get("file_path") and not config_loader.IS_VERCEL:
        try:
            Path(book["file_path"]).unlink(missing_ok=True)
        except OSError:
            pass
    deleted = _REPO.delete_book(book_id, user_id=user_id)
    return {"ok": True, "deleted": deleted, "id": book_id}


@router.api_route("/{book_id}/file", methods=["GET", "HEAD"])
async def get_book_file(book_id: str, request: Request):
    user_id = int(_reader_user(request)["id"])
    book = _REPO.get_book(book_id, user_id=user_id)
    if not book:
        return JSONResponse({"missing_local_file": True}, status_code=404)
    cloud_url = str(book.get("file_url") or "").strip()
    if is_private_blob_url(cloud_url):
        return await proxy_private_blob(cloud_url, request, str(book.get("title") or "book.pdf"))
    if config_loader.IS_VERCEL or not book.get("file_path"):
        return JSONResponse({"missing_local_file": True}, status_code=404)
    try:
        root = _books_dir().resolve()
        path = Path(book["file_path"]).resolve()
        if root not in path.parents or not path.is_file():
            return JSONResponse({"missing_local_file": True}, status_code=404)
        return stream_pdf_response(path, request, str(book.get("title") or "book.pdf"))
    except OSError:
        return JSONResponse({"missing_local_file": True}, status_code=404)


@router.patch("/{book_id}/progress")
async def update_book_progress(book_id: str, payload: BookProgressPayload, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    if (payload.title or "").strip():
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
    updated = _REPO.set_bookmark(
        book_id=book_id,
        bookmark_page=payload.bookmark_page,
        user_id=user_id,
    )
    return {"book": _public_book(updated)}


@router.get("/{book_id}/annotations")
async def get_book_annotations(book_id: str, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    items = CloudRepository().get_kv(f"book_ann_{user_id}_{book_id}", [])
    return {"annotations": items if isinstance(items, list) else []}


@router.put("/{book_id}/annotations")
async def save_book_annotations(book_id: str, payload: BookAnnotationsPayload, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    CloudRepository().set_kv(f"book_ann_{user_id}_{book_id}", payload.annotations)
    return {"ok": True, "count": len(payload.annotations)}


@router.get("/{book_id}/notes")
async def list_all_book_notes(book_id: str, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    return {"notes": _REPO.list_notes(book_id, user_id=user_id)}


@router.get("/{book_id}/notes/export-md")
async def export_book_notes_md(book_id: str, request: Request):
    user_id = int(_reader_user(request)["id"])
    book = _REPO.get_book(book_id, user_id=user_id)
    notes = _REPO.list_notes(book_id, user_id=user_id)
    return build_notes_zip_response(notes, str((book or {}).get("title") or book_id))


@router.get("/{book_id}/notes/{page}")
async def list_page_notes(book_id: str, page: int, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
    return {"notes": _REPO.list_notes(book_id, page_number=page, user_id=user_id)}


@router.post("/{book_id}/notes/{page}")
async def add_page_note(book_id: str, page: int, payload: BookNotePayload, request: Request) -> dict:
    user_id = int(_reader_user(request)["id"])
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
    deleted = _REPO.delete_note(note_id, book_id, user_id=user_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Nie znaleziono notatki")
    return {"deleted": True, "id": note_id}
