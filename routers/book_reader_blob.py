"""
Cel pliku:
    Integracja z Vercel Blob dla trwałych plików PDF w chmurze: generowanie tokena
    bezpośredniego uploadu z przeglądarki oraz upload serwerowy przez `httpx`.

Format danych wejściowych:
    Nazwa pliku, rozmiar, identyfikator książki oraz zmienna środowiskowa `BLOB_READ_WRITE_TOKEN`.

Format danych wyjściowych:
    Słownik z `client_token` i `upload_url` lub publiczny `file_url` w Vercel Blob.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import time
from pathlib import Path

import httpx

_BLOB_API_URL = "https://blob.vercel-storage.com"


def get_blob_token() -> str:
    return (os.getenv("BLOB_READ_WRITE_TOKEN") or "").strip()


def sanitize_blob_pathname(book_id: str, filename: str) -> str:
    book_id = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(book_id or "")).strip("_")[:80] or "book"
    safe_stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", Path(filename or "book.pdf").stem).strip("_")[:60] or "book"
    return f"books/{book_id}/{safe_stem}.pdf"


def create_client_upload_token(book_id: str, filename: str, max_bytes: int = 250 * 1024 * 1024) -> dict:
    """Tworzy podpisany token Vercel Blob (bez ujawniania `BLOB_READ_WRITE_TOKEN` przeglądarce)."""
    token = get_blob_token()
    if not token:
        return {
            "configured": False,
            "missing_env": ["BLOB_READ_WRITE_TOKEN"],
            "detail": "Brak zmiennej środowiskowej BLOB_READ_WRITE_TOKEN na Vercel.",
        }
    parts = token.split("_")
    store_id = parts[3] if len(parts) >= 4 else ""
    pathname = sanitize_blob_pathname(book_id, filename)
    payload = {
        "p": pathname,
        "s": store_id,
        "v": int(time.time() * 1000) + 15 * 60 * 1000,
        "m": max(1, int(max_bytes)),
        "c": ["application/pdf"],
    }
    encoded_payload = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii").rstrip("=")
    sig = hmac.new(token.encode("utf-8"), encoded_payload.encode("utf-8"), hashlib.sha256).digest()
    encoded_sig = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    client_token = f"vercel_blob_client_{store_id}_{encoded_payload}.{encoded_sig}"
    return {
        "configured": True,
        "client_token": client_token,
        "pathname": pathname,
        "upload_url": f"{_BLOB_API_URL}/{pathname}",
    }


async def upload_bytes_to_blob(book_id: str, filename: str, content: bytes) -> str:
    """Wysyła plik PDF bezpośrednio z backendu do Vercel Blob i zwraca publiczny `url`."""
    token = get_blob_token()
    if not token:
        return ""
    pathname = sanitize_blob_pathname(book_id, filename)
    async with httpx.AsyncClient(timeout=60.0) as client:
        res = await client.put(
            f"{_BLOB_API_URL}/{pathname}",
            content=content,
            headers={
                "Authorization": f"Bearer {token}",
                "x-api-version": "7",
                "x-content-type": "application/pdf",
                "x-add-random-suffix": "1",
            },
        )
        res.raise_for_status()
        data = res.json()
        return str(data.get("url") or "")
