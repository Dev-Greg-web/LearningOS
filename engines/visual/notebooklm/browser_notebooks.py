"""Cel pliku:
    Odczyt listy notatnikow.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

import re
from typing import Any

from engines.gemini_web_bot import CHROME_PROFILE_LOCK, launch_visible_chrome
from .browser_usage import async_playwright


class BrowserNotebooksMixin:
    async def list_user_notebooks(self) -> list[dict[str, str]]:
        """Otwiera NotebookLM w Edge na profilu bota i pobiera listę istniejących notatników użytkownika."""
        profile_dir = self._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir)
                page = await context.new_page()
                try:
                    await page.bring_to_front()
                    await page.goto("https://notebooklm.google.com/", wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(3000)
                    await self._ensure_notebook_workspace_ready(page)

                    my_notebooks_tab = page.locator(
                        'button:has-text("My notebooks"), '
                        '[role="tab"]:has-text("My notebooks"), '
                        'button:has-text("Moje notatniki"), '
                        '[role="tab"]:has-text("Moje notatniki")'
                    ).first
                    try:
                        if await my_notebooks_tab.count() > 0 and await my_notebooks_tab.is_visible():
                            await my_notebooks_tab.click()
                            await page.wait_for_timeout(1500)
                    except Exception:
                        pass

                    try:
                        await page.wait_for_selector(
                            'a[href*="/notebook/"], mat-card, .project-button, [role="listitem"]',
                            timeout=12000,
                        )
                    except Exception:
                        pass
                    await page.wait_for_timeout(1500)

                    raw_items: list[dict[str, str]] = await page.evaluate(
                        """() => {
                            const skip = [
                                'create new', 'utwórz nowy', 'new notebook', 'nowy notatnik',
                                'welcome', 'settings', 'ustawienia', 'help', 'pomoc',
                                'my notebooks', 'moje notatniki', 'featured', 'all', 'wszystkie',
                                'share', 'udostępnij', 'more_vert', 'delete', 'edit', 'public', 'lock', 'star'
                            ];
                            const zeroSourcesRe = /\\b0\\s+(source|sources|źródeł|źródła)\\b/i;
                            const sourceRe = /^\\d+\\s+(source|sources|źródł|źródeł|źródło)/i;
                            const dateRe = /^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|sty|lut|mar|kwi|maj|cze|lip|sie|wrz|paź|lis|gru)\\b|\\d{1,2}\\s+(sty|lut|mar|kwi|maj|cze|lip|sie|wrz|paź|lis|gru|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)|\\d{4}-\\d{2}-\\d{2}|\\d{1,2}[./]\\d{1,2}[./]\\d{2,4}/i;
                            const urlRe = /^https?:\\/\\//i;
                            const hasLetterOrDigit = /[\\p{L}\\p{N}]/u;

                            function cleanLines(rawText) {
                                if (!rawText) return [];
                                return rawText
                                    .split('\\n')
                                    .map(s => s.trim())
                                    .filter(line => {
                                        if (!line || line.length > 160) return false;
                                        if (!hasLetterOrDigit.test(line)) return false;
                                        if (urlRe.test(line)) return false;
                                        if (sourceRe.test(line)) return false;
                                        if (dateRe.test(line)) return false;
                                        const lower = line.toLowerCase();
                                        if (skip.some(k => lower === k || lower.startsWith(k + ' '))) return false;
                                        return true;
                                    });
                            }

                            const out = [];
                            const seenUrls = new Set();

                            const anchors = Array.from(document.querySelectorAll('a[href*="/notebook/"]'));
                            for (const link of anchors) {
                                const href = (link.href || '').trim();
                                if (!href || seenUrls.has(href)) continue;
                                seenUrls.add(href);

                                const card = link.closest('project-button, mat-card, [role="listitem"], [class*="project"], [class*="notebook"], [class*="card"]') || link.parentElement;
                                const cardText = card ? (card.innerText || '') : (link.innerText || '');
                                if (zeroSourcesRe.test(cardText)) continue;

                                let title = '';
                                const attrTitle = (link.getAttribute('aria-label') || link.getAttribute('title') || '').trim();
                                if (attrTitle && !urlRe.test(attrTitle)) {
                                    title = cleanLines(attrTitle)[0] || '';
                                }

                                if (!title && card) {
                                    const titleEl = card.querySelector('h1, h2, h3, [class*="title"], [class*="name"]');
                                    if (titleEl) {
                                        title = cleanLines(titleEl.innerText || titleEl.textContent || '')[0] || '';
                                    }
                                    if (!title) {
                                        title = cleanLines(card.innerText || '')[0] || '';
                                    }
                                }

                                if (!title) {
                                    title = cleanLines(link.innerText || '')[0] || '';
                                }

                                out.push({ title, url: href });
                            }

                            if (out.length === 0) {
                                const cards = Array.from(
                                    document.querySelectorAll('project-button, mat-card, .project-button, .notebook-card, [role="listitem"], [role="button"]')
                                );
                                const seenTitles = new Set();
                                for (const card of cards) {
                                    const cardText = (card.innerText || '');
                                    if (zeroSourcesRe.test(cardText)) continue;
                                    const titleEl = card.querySelector('h1, h2, h3, [class*="title"], [class*="name"]');
                                    const title = cleanLines(titleEl ? (titleEl.innerText || titleEl.textContent || '') : cardText)[0] || '';
                                    if (!title || seenTitles.has(title)) continue;
                                    seenTitles.add(title);
                                    out.push({ title, url: '' });
                                }
                            }
                            return out;
                        }"""
                    )

                    card_loc = page.locator(
                        'project-button, mat-card, [role="listitem"], .project-button, .notebook-card'
                    )
                    fallback_titles: list[str] = []
                    try:
                        card_count = await card_loc.count()
                        skip_prefixes = (
                            "create new", "utwórz nowy", "new notebook", "nowy notatnik",
                            "welcome", "settings", "ustawienia", "help", "pomoc",
                        )
                        for idx in range(card_count):
                            card_item = card_loc.nth(idx)
                            try:
                                full_card_text = (await card_item.inner_text()).strip()
                            except Exception:
                                full_card_text = ""
                            if re.search(r"\b0\s+(?:source|sources|źródeł|źródła)\b", full_card_text, re.I):
                                continue

                            heading = card_item.locator('h1, h2, h3, [class*="title"], [class*="name"]').first
                            raw_txt = ""
                            try:
                                if await heading.count() > 0:
                                    raw_txt = (await heading.inner_text()).strip()
                            except Exception:
                                raw_txt = ""
                            if not raw_txt:
                                raw_txt = full_card_text
                            first_line = next(
                                (
                                    ln.strip()
                                    for ln in raw_txt.splitlines()
                                    if ln.strip()
                                    and not ln.strip().lower().startswith("http")
                                    and not ln.strip().lower().startswith(skip_prefixes)
                                    and not re.match(r"^\d+\s+(source|sources|źródł)", ln.strip(), re.I)
                                    and ln.strip().lower() not in {"more_vert", "share", "delete", "edit"}
                                ),
                                "",
                            )
                            if first_line:
                                fallback_titles.append(first_line)
                    except Exception:
                        fallback_titles = []

                    notebooks: list[dict[str, str]] = []
                    for idx, item in enumerate(raw_items or []):
                        full_url = str(item.get("url") or "").strip()
                        clean_title = str(item.get("title") or "").strip()
                        if (not clean_title or clean_title.lower().startswith("http")) and idx < len(fallback_titles):
                            clean_title = fallback_titles[idx]
                        if not clean_title and full_url:
                            clean_title = f"Notatnik ({full_url.rstrip('/').split('/')[-1][:8]})"
                        if clean_title or full_url:
                            notebooks.append({"title": clean_title, "url": full_url})
                    return notebooks
                finally:
                    try:
                        await page.close()
                    except Exception:
                        pass
                    await context.close()
