"""
Cel pliku:
    Router FastAPI obsługujący upload plików lokalnych, skanowanie folderów
    oraz parsowanie linków YouTube / WWW (`/api/sources/*`).

Format danych wejściowych:
    - Pliki `UploadFile`, ścieżka folderu (`ScanFolderRequest`) lub URL-e (`ParseLinksRequest`).

Format danych wyjściowych:
    - Identyfikator sesji źródeł lokalnych (`session_id`) oraz lista `items` JSON.

Klucze używane z `config.json`:
    - `paths.temp_dir`
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import uuid
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from engines.learning_os.notebook_manager.comic_processor import ComicProcessor
from engines.sources.source_loader import SourceItem, SourceLoader
from routers import dependencies as deps

router = APIRouter()

class ScanFolderRequest(BaseModel):
    """Żądanie rekurencyjnego przeskanowania lokalnego folderu ze źródłami (`Brain`)."""

    folder_path: str
    links: str = ""
    session_id: str | None = None

class ParseLinksRequest(BaseModel):
    """Żądanie pobrania treści lub transkrypcji z listy wklejonych linków YouTube/WWW."""

    links: str
    session_id: str | None = None

@router.post("/api/sources/upload")
async def api_sources_upload(
    files: list[UploadFile] = File(default=[]),
    links: str = Form(""),
    session_id: str = Form(""),
) -> dict[str, Any]:
    """Wgrywa pliki lub zawartość folderu (`webkitdirectory`) i ekstrahuje treść przez `SourceLoader`."""
    sid = session_id.strip() or uuid.uuid4().hex[:12]
    upload_dir = deps.resolve_dep("TEMP_DIR") / "local_sources" / sid
    upload_dir.mkdir(parents=True, exist_ok=True)

    saved_paths: list[Path] = []
    for up in files:
        rel_name = Path(up.filename or f"file_{len(saved_paths)}").name
        dest = upload_dir / rel_name
        # Unikaj nadpisania plików o tej samej nazwie z różnych podfolderów
        if dest.exists():
            dest = upload_dir / f"{uuid.uuid4().hex[:6]}_{rel_name}"
        dest.write_bytes(await up.read())
        saved_paths.append(dest)

    extra_links = SourceLoader.extract_links_from_text(links)
    new_items = await asyncio.to_thread(SourceLoader.load_files, saved_paths, extra_links)
    existing = deps.resolve_dep("LOCAL_SOURCE_SESSIONS").get(sid, [])
    merged = existing + [item.model_dump() for item in new_items]
    deps.resolve_dep("LOCAL_SOURCE_SESSIONS")[sid] = merged
    return {"session_id": sid, "items": merged}


@router.post("/api/sources/upload-comic")
async def api_sources_upload_comic(
    files: list[UploadFile] = File(default=[]),
    title: str = Form(""),
) -> dict[str, Any]:
    """Wgrywa PDF lub plansze komiksu, tnie je na kadry OpenCV i przypisuje role wielogłosowe."""
    if not files:
        raise HTTPException(status_code=400, detail="Wgraj co najmniej jeden plik PDF lub planszę komiksu (.png/.jpg).")

    temp_root = deps.resolve_dep("TEMP_DIR")
    comic_dir = temp_root / "comics" / uuid.uuid4().hex[:10]
    raw_dir = comic_dir / "raw"
    panels_dir = comic_dir / "panels"
    raw_dir.mkdir(parents=True, exist_ok=True)
    panels_dir.mkdir(parents=True, exist_ok=True)

    saved_paths: list[Path] = []
    for idx, up in enumerate(files, start=1):
        fname = Path(up.filename or f"comic_{idx}.png").name
        dest = raw_dir / f"{idx:02d}_{fname}"
        dest.write_bytes(await up.read())
        saved_paths.append(dest)

    try:
        comic_project = await asyncio.to_thread(
            ComicProcessor.process_comic,
            saved_paths,
            panels_dir,
            title,
            temp_root,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Błąd przetwarzania komiksu: {exc}") from exc

    if not comic_project.get("panels"):
        raise HTTPException(status_code=400, detail="Nie udało się wyodrębnić kadrów z przesłanych plików.")
    return comic_project

@router.post("/api/sources/scan-folder")
async def api_sources_scan_folder(payload: ScanFolderRequest) -> dict[str, Any]:
    """Rekurencyjnie skanuje lokalny folder na dysku (`Brain`) i ekstrahuje obsługiwane źródła."""
    folder = Path(payload.folder_path.strip()).expanduser()
    if not folder.exists() or not folder.is_dir():
        raise HTTPException(status_code=400, detail=f"Folder nie istnieje: {payload.folder_path}")

    sid = (payload.session_id or "").strip() or uuid.uuid4().hex[:12]
    extra_links = SourceLoader.extract_links_from_text(payload.links)
    new_items = await asyncio.to_thread(SourceLoader.load_folder, folder, extra_links)
    existing = deps.resolve_dep("LOCAL_SOURCE_SESSIONS").get(sid, [])
    merged = existing + [item.model_dump() for item in new_items]
    deps.resolve_dep("LOCAL_SOURCE_SESSIONS")[sid] = merged
    return {"session_id": sid, "items": merged}


@router.post("/api/sources/upload-comic")
async def api_sources_upload_comic(
    files: list[UploadFile] = File(default=[]),
    title: str = Form(""),
) -> dict[str, Any]:
    """Wgrywa PDF lub plansze komiksu, tnie je na kadry OpenCV i przypisuje role wielogłosowe."""
    if not files:
        raise HTTPException(status_code=400, detail="Wgraj co najmniej jeden plik PDF lub planszę komiksu (.png/.jpg).")

    temp_root = deps.resolve_dep("TEMP_DIR")
    comic_dir = temp_root / "comics" / uuid.uuid4().hex[:10]
    raw_dir = comic_dir / "raw"
    panels_dir = comic_dir / "panels"
    raw_dir.mkdir(parents=True, exist_ok=True)
    panels_dir.mkdir(parents=True, exist_ok=True)

    saved_paths: list[Path] = []
    for idx, up in enumerate(files, start=1):
        fname = Path(up.filename or f"comic_{idx}.png").name
        dest = raw_dir / f"{idx:02d}_{fname}"
        dest.write_bytes(await up.read())
        saved_paths.append(dest)

    try:
        comic_project = await asyncio.to_thread(
            ComicProcessor.process_comic,
            saved_paths,
            panels_dir,
            title,
            temp_root,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Błąd przetwarzania komiksu: {exc}") from exc

    if not comic_project.get("panels"):
        raise HTTPException(status_code=400, detail="Nie udało się wyodrębnić kadrów z przesłanych plików.")
    return comic_project

@router.post("/api/sources/parse-links")
async def api_sources_parse_links(payload: ParseLinksRequest) -> dict[str, Any]:
    """Pobiera napisy YouTube lub oczyszczone artykuły WWW dla wklejonych adresów URL."""
    sid = (payload.session_id or "").strip() or uuid.uuid4().hex[:12]
    urls = SourceLoader.extract_links_from_text(payload.links)
    if not urls:
        raise HTTPException(status_code=400, detail="Nie wykryto żadnych poprawnych adresów http(s):// w tekście.")
    new_items = await asyncio.to_thread(SourceLoader.load_urls, urls)
    existing = deps.resolve_dep("LOCAL_SOURCE_SESSIONS").get(sid, [])
    merged = existing + [item.model_dump() for item in new_items]
    deps.resolve_dep("LOCAL_SOURCE_SESSIONS")[sid] = merged
    return {"session_id": sid, "items": merged}


@router.post("/api/sources/upload-comic")
async def api_sources_upload_comic(
    files: list[UploadFile] = File(default=[]),
    title: str = Form(""),
) -> dict[str, Any]:
    """Wgrywa PDF lub plansze komiksu, tnie je na kadry OpenCV i przypisuje role wielogłosowe."""
    if not files:
        raise HTTPException(status_code=400, detail="Wgraj co najmniej jeden plik PDF lub planszę komiksu (.png/.jpg).")

    temp_root = deps.resolve_dep("TEMP_DIR")
    comic_dir = temp_root / "comics" / uuid.uuid4().hex[:10]
    raw_dir = comic_dir / "raw"
    panels_dir = comic_dir / "panels"
    raw_dir.mkdir(parents=True, exist_ok=True)
    panels_dir.mkdir(parents=True, exist_ok=True)

    saved_paths: list[Path] = []
    for idx, up in enumerate(files, start=1):
        fname = Path(up.filename or f"comic_{idx}.png").name
        dest = raw_dir / f"{idx:02d}_{fname}"
        dest.write_bytes(await up.read())
        saved_paths.append(dest)

    try:
        comic_project = await asyncio.to_thread(
            ComicProcessor.process_comic,
            saved_paths,
            panels_dir,
            title,
            temp_root,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Błąd przetwarzania komiksu: {exc}") from exc

    if not comic_project.get("panels"):
        raise HTTPException(status_code=400, detail="Nie udało się wyodrębnić kadrów z przesłanych plików.")
    return comic_project
