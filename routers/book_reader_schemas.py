"""
Cel pliku:
    Modele Pydantic żądań HTTP dla modułu Book Reader 3D (`routers/book_reader.py`).

Format danych wejściowych:
    Dane JSON z żądań POST/PATCH/PUT API `/api/books/*`.

Format danych wyjściowych:
    Zwalidowane obiekty Pydantic używane przez endpointy FastAPI.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from pydantic import BaseModel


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
    file_url: str = ""


class BlobTokenPayload(BaseModel):
    book_id: str
    filename: str
    file_size: int = 0


class BookRenamePayload(BaseModel):
    title: str


class BookNotePayload(BaseModel):
    note_text: str
    highlight_quote: str = ""


class BookAnnotationsPayload(BaseModel):
    annotations: list[dict] = []
