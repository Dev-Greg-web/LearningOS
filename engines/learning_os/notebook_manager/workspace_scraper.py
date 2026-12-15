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

from playwright.async_api import async_playwright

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


class NotebookWorkspaceScraperMixin:
    """Scrapowanie listy źródeł/artefaktów oraz otwieranie notatników NLM."""

    async def _scrape_notebook_workspace(self, page: Any, notebook_url: str, fallback_title: str = "") -> dict[str, Any]:
        """Odczytuje tytuł, listę źródeł oraz przefiltrowane artefakty Studio (bez nazw ikon Material)."""
        await page.wait_for_timeout(1200)
        scraped = await page.evaluate(
            """() => {
                const titleEl = document.querySelector('input[aria-label*="title" i], input[aria-label*="tytuł" i], h1, .notebook-title');
                const title = titleEl ? (titleEl.value || titleEl.textContent || '').trim() : '';

                const sources = [];
                const seenSrc = new Set();
                document.querySelectorAll('.source-title, [class*="source-title"], [data-testid*="source-name"], .source-item-title').forEach((el, idx) => {
                    const txt = (el.textContent || '').trim();
                    if (txt && txt.length < 180 && !seenSrc.has(txt)) {
                        seenSrc.add(txt);
                        const row = el.closest('[role="listitem"], .source-item, mat-list-item, div');
                        const chk = row ? row.querySelector('input[type="checkbox"], [role="checkbox"]') : null;
                        const selected = chk ? (chk.checked !== undefined ? Boolean(chk.checked) : chk.getAttribute('aria-checked') !== 'false') : true;
                        sources.push({ id: `src_${idx + 1}`, title: txt, selected, kind: 'NLM Source', snippet: '' });
                    }
                });

                const artifacts = [];
                const seenArt = new Set();
                const isMetaLine = (ln) => /^(\\d+\\s*(source|sources|źródeł|źródła|źródło)|just now|today|yesterday|\\d+\\s*(min|sec|h|d|m|s|godz|dni)\\s*(ago|temu)?)/i.test(ln) || /\\b(sources?|źródeł)\\b.*[·•]/i.test(ln);
                document.querySelectorAll('[class*="artifact"], [data-testid*="artifact"], .studio-card, .generated-item').forEach((el) => {
                    const iconTokens = Array.from(el.querySelectorAll('mat-icon, .google-symbols, .material-icons, .material-symbols-outlined, .material-symbols-rounded, .material-symbols-sharp'))
                        .map(n => (n.textContent || n.getAttribute('aria-label') || '').trim())
                        .filter(Boolean);
                    const iconHint = [el.className || '', ...iconTokens].join(' ');
                    const clone = el.cloneNode(true);
                    clone.querySelectorAll('mat-icon, .google-symbols, .material-icons, .material-symbols-outlined, .material-symbols-rounded, .material-symbols-sharp, svg, button[aria-label*="more" i], [aria-hidden="true"]').forEach(n => n.remove());
                    const lines = (clone.innerText || clone.textContent || '')
                        .split('\\n')
                        .map(s => s.trim())
                        .filter(Boolean);
                    let pickedTitle = '';
                    let pickedMeta = '';
                    for (const line of lines) {
                        if (isMetaLine(line)) {
                            if (!pickedMeta) pickedMeta = line;
                            continue;
                        }
                        if (!pickedTitle && line.length >= 3 && line.length < 180) {
                            pickedTitle = line;
                        }
                    }
                    if (pickedTitle && !seenArt.has(pickedTitle)) {
                        seenArt.add(pickedTitle);
                        artifacts.push({ title: pickedTitle, meta: pickedMeta, icon_hint: iconHint });
                    }
                });

                return { title, sources, artifacts };
            }"""
        )

        cached = self.load_cache(notebook_url)
        cached["notebook_url"] = notebook_url
        cached["notebook_id"] = notebook_id_from_url(notebook_url)
        scraped_title = str(scraped.get("title") or "").strip()
        if scraped_title:
            cached["title"] = scraped_title
        elif fallback_title:
            cached["title"] = fallback_title

        if scraped.get("sources"):
            existing_by_title = {s.get("title"): s for s in cached.get("sources", [])}
            merged_sources = list(scraped["sources"])
            for s in cached.get("sources", []):
                if s.get("kind") == "Przypięta notatka" and s.get("title") not in {m["title"] for m in merged_sources}:
                    merged_sources.append(s)
                elif s.get("title") in existing_by_title and s.get("snippet"):
                    for m in merged_sources:
                        if m.get("title") == s.get("title"):
                            m["snippet"] = s["snippet"]
            cached["sources"] = merged_sources

        # Zachowaj własne / przerobione artefakty oraz przefiltrowane artefakty z NLM (nadpisując tymczasowe 'Generating...')
        def _is_temp_gen(t: str) -> bool:
            return bool(re.match(r"^(?:generating|generowanie|tworzenie|loading)\b", str(t or "").strip(), re.I))

        custom_or_remixed = [
            a for a in cached.get("artifacts", []) if a.get("source_origin") in ("Własny", "Przerobiony z NLM")
        ]
        nlm_filtered: list[dict[str, Any]] = []
        scraped_types_present: set[str] = set()
        for idx, raw_item in enumerate(scraped.get("artifacts") or [], start=1):
            raw_name = raw_item.get("title", "") if isinstance(raw_item, dict) else str(raw_item or "")
            raw_meta = raw_item.get("meta", "") if isinstance(raw_item, dict) else ""
            raw_hint = raw_item.get("icon_hint", "") if isinstance(raw_item, dict) else ""
            if not is_valid_artifact_title(raw_name):
                continue
            art_type = infer_artifact_type_from_title(raw_name, icon_hint=raw_hint)
            scraped_types_present.add(art_type)
            existing = next((a for a in cached.get("artifacts", []) if a.get("title") == raw_name), None)
            if not existing and not _is_temp_gen(raw_name):
                placeholder = next(
                    (
                        a for a in cached.get("artifacts", [])
                        if a.get("source_origin") == "NotebookLM"
                        and a.get("artifact_type") == art_type
                        and _is_temp_gen(str(a.get("title") or ""))
                    ),
                    None,
                )
                if placeholder:
                    placeholder["title"] = raw_name
                    placeholder["status"] = "Gotowy"
                    existing = placeholder
            if existing:
                if raw_meta:
                    existing["meta"] = raw_meta
                nlm_filtered.append(existing)
            else:
                nlm_filtered.append(
                    {
                        "id": f"nlm_art_{idx}",
                        "title": raw_name,
                        "meta": raw_meta,
                        "artifact_type": art_type,
                        "source_origin": "NotebookLM",
                        "status": "Gotowy",
                        "created_at": datetime.now().strftime("%H:%M"),
                        "payload": {},
                    }
                )
        if nlm_filtered or custom_or_remixed:
            seen_titles = {a["title"] for a in custom_or_remixed}
            final_nlm = [
                a for a in nlm_filtered
                if a["title"] not in seen_titles
                and not (_is_temp_gen(str(a.get("title") or "")) and any(not _is_temp_gen(str(o.get("title") or "")) and o.get("artifact_type") == a.get("artifact_type") for o in nlm_filtered))
            ]
            cached["artifacts"] = custom_or_remixed + final_nlm
        return self.save_cache(cached)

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
