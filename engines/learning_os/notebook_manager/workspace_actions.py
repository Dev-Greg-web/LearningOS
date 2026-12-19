"""
Cel pliku:
    Otwieranie i scrapowanie obszaru roboczego notatnika NotebookLM (źródła, artefakty Studio, tworzenie z tematu/źródeł).

Format danych wejściowych:
    Adres URL notatnika, temat lub lista źródeł lokalnych / linków.

Format danych wyjściowych:
    Zsynchronizowany stan cache notatnika z listą źródeł i artefaktów.

Klucze używane z `config.json`:
    `visual.notebooklm.profile_dir`, `visual.notebooklm.timeout_ms`.
"""

from __future__ import annotations

import re

import asyncio
import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None

from engines.gemini_web_bot import CHROME_PROFILE_LOCK, launch_visible_chrome
from engines.learning_os.notebook_manager.cache_store import (
    notebook_id_from_url,
    GENERIC_STUDIO_TILE_NAMES,
    infer_artifact_type_from_title,
    is_valid_artifact_title,
)


def load_notebooks_list_cache(cache_path: Path) -> dict[str, Any] | None:
    """Wczytuje trwały cache listy notatników z `data/notebooks_cache.json`, jeśli zawiera niepustą listę."""
    if not cache_path.is_file():
        return None
    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    notebooks = data.get("notebooks")
    if not isinstance(notebooks, list) or not notebooks:
        return None
    cleaned = [
        {"title": str(nb.get("title") or "Notatnik").strip(), "url": str(nb.get("url") or "").strip()}
        for nb in notebooks
        if isinstance(nb, dict) and str(nb.get("url") or "").strip()
    ]
    if not cleaned:
        return None
    return {"updated_at": str(data.get("updated_at") or ""), "notebooks": cleaned}


def save_notebooks_list_cache(cache_path: Path, notebooks: list[dict[str, Any]]) -> dict[str, Any]:
    """Zapisuje zdeduplikowaną listę notatników z ISO timestampem do `data/notebooks_cache.json`."""
    seen_urls: set[str] = set()
    cleaned: list[dict[str, str]] = []
    for nb in notebooks or []:
        if not isinstance(nb, dict):
            continue
        url = str(nb.get("url") or "").strip()
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        cleaned.append({"title": str(nb.get("title") or "Notatnik").strip() or "Notatnik", "url": url})
    payload = {
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "notebooks": cleaned,
    }
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def prepend_notebook_to_list_cache(cache_path: Path, title: str, url: str) -> dict[str, Any]:
    """Dopisuje nowy notatnik na początek `data/notebooks_cache.json` bez duplikatów po `url`."""
    clean_url = str(url or "").strip()
    clean_title = str(title or "").strip() or "Notatnik"
    existing = load_notebooks_list_cache(cache_path)
    items = list(existing["notebooks"]) if existing else []
    if clean_url:
        items = [nb for nb in items if nb.get("url") != clean_url]
        items.insert(0, {"title": clean_title, "url": clean_url})
    return save_notebooks_list_cache(cache_path, items)


class WorkspaceActionsMixin:
    async def create_from_topic(self, topic: str) -> dict[str, Any]:
        """Ścieżka 1: Tworzy nowy notatnik z tematu i uruchamia Fast Research (Discover / Web search)."""
        clean_topic = str(topic or "").strip()
        if not clean_topic:
            raise ValueError("Podaj temat do wyszukania źródeł w NotebookLM.")

        engine = self._nlm_engine()
        profile_dir = engine._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    await page.goto("https://notebooklm.google.com/", wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(2500)
                    if "accounts.google.com" in page.url.lower():
                        raise RuntimeError("Brak aktywnej sesji Google w NotebookLM. Otwórz okno bota i zaloguj się.")
                    await engine._create_notebook_and_fast_research(page, clean_topic)
                    await engine._rename_notebook(page, clean_topic)
                    saved = await self._scrape_notebook_workspace(page, page.url, fallback_title=clean_topic)
                    prepend_notebook_to_list_cache(
                        self.data_dir / "notebooks_cache.json",
                        str(saved.get("title") or clean_topic),
                        str(saved.get("notebook_url") or page.url),
                    )
                    return saved
                finally:
                    await context.close()

    async def create_from_sources(
        self,
        title: str,
        urls: list[str] | None = None,
        pasted_texts: list[dict[str, str]] | None = None,
        file_paths: list[str] | None = None,
    ) -> dict[str, Any]:
        """Ścieżka 2: Tworzy nowy notatnik i dodaje własne źródła."""
        clean_title = str(title or "Moje źródła — Learning OS").strip()
        clean_urls = [u.strip() for u in (urls or []) if u and u.strip()]
        clean_texts = [t for t in (pasted_texts or []) if str(t.get("content") or "").strip()]
        clean_files = [str(Path(fp)) for fp in (file_paths or []) if fp and Path(fp).is_file()]

        if not (clean_urls or clean_texts or clean_files):
            raise ValueError("Dodaj co najmniej jedno źródło: plik, folder lokalny lub link WWW/YouTube.")

        engine = self._nlm_engine()
        profile_dir = engine._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    await page.goto("https://notebooklm.google.com/", wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(2500)
                    if "accounts.google.com" in page.url.lower():
                        raise RuntimeError("Brak aktywnej sesji Google w NotebookLM. Otwórz okno bota i zaloguj się.")

                    combined_text = "\n\n".join(
                        f"=== {t.get('title', 'Źródło')} ===\n{t.get('content', '')}" for t in clean_texts
                    ).strip()
                    if combined_text:
                        await engine._create_notebook_from_pasted_text(page, clean_title, combined_text)
                    else:
                        create_btn = page.get_by_role(
                            "button",
                            name=re.compile(r"utwórz\s*nowy|create\s*new|new\s*notebook|nowy\s*notatnik", re.I),
                        ).first
                        await create_btn.wait_for(state="visible", timeout=30000)
                        await create_btn.click()
                        await page.wait_for_timeout(2000)

                    for fp in clean_files:
                        await self._add_file_on_page(page, Path(fp))
                    for url in clean_urls:
                        await self._add_url_on_page(page, url)

                    await engine._rename_notebook(page, clean_title)
                    saved = await self._scrape_notebook_workspace(page, page.url, fallback_title=clean_title)
                    prepend_notebook_to_list_cache(
                        self.data_dir / "notebooks_cache.json",
                        str(saved.get("title") or clean_title),
                        str(saved.get("notebook_url") or page.url),
                    )
                    return saved
                finally:
                    await context.close()

    async def open_existing_notebook(self, notebook_url_or_id: str, title: str | None = None) -> dict[str, Any]:
        """Ścieżka 3: Otwiera istniejący notatnik z konta Google i pobiera źródła oraz artefakty."""
        nb_url = self._normalize_notebook_url(notebook_url_or_id)
        engine = self._nlm_engine()
        profile_dir = engine._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    await page.goto(nb_url, wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(3000)
                    if "accounts.google.com" in page.url.lower():
                        raise RuntimeError("Brak aktywnej sesji Google w NotebookLM. Otwórz okno bota i zaloguj się.")
                    return await self._scrape_notebook_workspace(page, nb_url, fallback_title=title or "")
                finally:
                    await context.close()
