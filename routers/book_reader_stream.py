"""
Cel pliku:
    Helper strumieniowego serwowania plików PDF z obsługą HTTP Range (`Accept-Ranges: bytes`,
    kod 206 Partial Content) dla szybkiego progresywnego ładowania w Book Reader 3D.

Format danych wejściowych:
    Ścieżka do pliku `.pdf` (`Path`), obiekt żądania FastAPI (`Request`) oraz nazwa pliku.

Format danych wyjściowych:
    Odpowiedź `StreamingResponse` / `Response` z nagłówkami `Accept-Ranges: bytes` i `Content-Range`.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote

from fastapi import HTTPException, Request, Response
from fastapi.responses import StreamingResponse

_CHUNK_SIZE = 65536
_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")


def _iter_file_range(path: Path, start: int, length: int):
    """Generator czytający plik PDF porcjami po 64 KB bez ładowania całości do RAM."""
    remaining = length
    with path.open("rb") as fh:
        fh.seek(start)
        while remaining > 0:
            chunk = fh.read(min(_CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def _parse_range_header(range_header: str, file_size: int) -> tuple[int, int]:
    """Parsuje nagłówek `Range: bytes=start-end` i zwraca `(start, end)` włącznie."""
    match = _RANGE_RE.match(range_header.strip())
    if not match or file_size <= 0:
        raise HTTPException(status_code=416, detail="Nieprawidłowy zakres bajtów")
    raw_start, raw_end = match.group(1), match.group(2)
    if not raw_start and not raw_end:
        raise HTTPException(status_code=416, detail="Pusty zakres bajtów")
    if not raw_start:
        suffix = int(raw_end)
        if suffix <= 0:
            raise HTTPException(status_code=416, detail="Nieprawidłowy sufiks zakresu")
        start = max(0, file_size - suffix)
        end = file_size - 1
    else:
        start = int(raw_start)
        end = int(raw_end) if raw_end else file_size - 1
    if start >= file_size or end < start:
        raise HTTPException(
            status_code=416,
            detail="Żądany zakres poza rozmiarem pliku",
            headers={"Content-Range": f"bytes */{file_size}"},
        )
    return start, min(end, file_size - 1)


def stream_pdf_response(path: Path, request: Request, title: str) -> Response:
    """Buduje odpowiedź PDF 200 lub 206 Partial Content z pełną obsługą `Accept-Ranges: bytes`."""
    file_size = path.stat().st_size
    safe_name = (title or "book.pdf").strip()
    if not safe_name.lower().endswith(".pdf"):
        safe_name = f"{safe_name}.pdf"
    encoded_name = quote(safe_name)

    base_headers = {
        "Accept-Ranges": "bytes",
        "Content-Disposition": f"inline; filename*=UTF-8''{encoded_name}",
        "Cache-Control": "private, max-age=3600",
    }

    range_header = request.headers.get("range")
    if range_header:
        start, end = _parse_range_header(range_header, file_size)
        content_length = end - start + 1
        headers = {
            **base_headers,
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Content-Length": str(content_length),
        }
        if request.method.upper() == "HEAD":
            return Response(status_code=206, media_type="application/pdf", headers=headers)
        return StreamingResponse(
            _iter_file_range(path, start, content_length),
            status_code=206,
            media_type="application/pdf",
            headers=headers,
        )

    headers = {**base_headers, "Content-Length": str(file_size)}
    if request.method.upper() == "HEAD":
        return Response(status_code=200, media_type="application/pdf", headers=headers)
    return StreamingResponse(
        _iter_file_range(path, 0, file_size),
        status_code=200,
        media_type="application/pdf",
        headers=headers,
    )
