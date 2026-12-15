"""
Cel pliku:
    Sesja Playwright dla NotebookLM: limity dzienne, status połączenia, lista notatników użytkownika i ekstrakcja AI Brief.

Format danych wejściowych:
    Konfiguracja `visual.notebooklm.*` oraz adres URL notatnika.

Format danych wyjściowych:
    Metadane sesji, lista notatników oraz tekst esencji AI Brief.

Klucze używane z `config.json`:
    `visual.notebooklm.profile_dir`, `visual.notebooklm.daily_limit`, `visual.notebooklm.usage_file`, `visual.notebooklm.timeout_ms`.
"""

from __future__ import annotations

import json
import re
import time
from datetime import date
from pathlib import Path
from typing import Any, Callable

try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None

from config_loader import resolve_project_path
from engines.gemini_web_bot import CHROME_PROFILE_LOCK, launch_visible_chrome


class NotebookLMBrowserMixin:
    """Zarządzanie profilem Playwright, limitami użycia i czatem NotebookLM."""

    def _nlm_cfg(self) -> dict[str, Any]:
        return self.config.get("visual", {}).get("notebooklm", {})

    def _usage_file_path(self) -> Path:
        raw = self._nlm_cfg().get("usage_file", "temp/nlm_usage.json")
        return resolve_project_path(raw)

    def _profile_dir_path(self) -> Path:
        raw = self._nlm_cfg().get("profile_dir", "./chrome_nlm_profile")
        return resolve_project_path(raw)

    async def _ensure_notebook_workspace_ready(self, page: Any, log_cb: Callable[[str], None] | None = None) -> None:
        """Sprawdza logowanie Google oraz automatycznie klika przycisk wejścia na stronie powitalnej `/trynow`."""
        if "accounts.google.com" in page.url.lower():
            raise RuntimeError(
                "Brak aktywnej sesji Google w NotebookLM. Kliknij 'Otwórz okno bota (Jednorazowe logowanie Google)' i zaloguj się."
            )

        if "/trynow" in page.url.lower():
            if log_cb:
                log_cb("[NotebookLM] Wykryto stronę powitalną /trynow (Gemini Notebook) — klikam wejście...")
            try_btn = page.locator(
                'button:has-text("Wypróbuj"), a:has-text("Wypróbuj"), '
                'button:has-text("Try now"), a:has-text("Try now"), '
                'button:has-text("Try Gemini Notebook"), a:has-text("Try Gemini Notebook"), '
                'button:has-text("Rozpocznij"), a:has-text("Rozpocznij"), '
                'button:has-text("Get started"), a:has-text("Get started"), '
                'button:has-text("Open"), a:has-text("Open")'
            ).first
            try:
                if await try_btn.count() > 0 and await try_btn.is_visible():
                    await try_btn.click()
                    await page.wait_for_timeout(3500)
                else:
                    # Fallback bezpośredniego wejścia do aplikacji
                    await page.goto("https://notebooklm.google.com/?authuser=0", wait_until="domcontentloaded", timeout=30000)
                    await page.wait_for_timeout(3000)
            except Exception:
                pass

            if "accounts.google.com" in page.url.lower():
                raise RuntimeError(
                    "Brak aktywnej sesji Google w NotebookLM. Kliknij 'Otwórz okno bota (Jednorazowe logowanie Google)' i zaloguj się."
                )

    def _read_daily_usage(self) -> tuple[int, int]:
        limit = int(self._nlm_cfg().get("daily_limit", 20))
        usage_path = self._usage_file_path()
        today_str = date.today().isoformat()
        if not usage_path.exists():
            return 0, limit
        try:
            data = json.loads(usage_path.read_text(encoding="utf-8"))
            if data.get("date") != today_str:
                return 0, limit
            return int(data.get("count", 0)), limit
        except Exception:
            return 0, limit

    def _increment_daily_usage(self) -> tuple[int, int]:
        used, limit = self._read_daily_usage()
        new_count = used + 1
        usage_path = self._usage_file_path()
        usage_path.parent.mkdir(parents=True, exist_ok=True)
        usage_path.write_text(
            json.dumps({"date": date.today().isoformat(), "count": new_count}, indent=2),
            encoding="utf-8",
        )
        return new_count, limit

    async def check_status(self) -> dict[str, Any]:
        """Sprawdza dzienny limit zapytań NotebookLM."""
        used, limit = self._read_daily_usage()
        remaining = max(0, limit - used)
        if remaining <= 0:
            return {
                "online": False,
                "label": f"Limit dzienny wyczerpany ({used}/{limit})",
                "details": {"used": used, "limit": limit},
            }
        return {
            "online": True,
            "label": f"Limit dzienny: {used}/{limit}",
            "details": {"used": used, "limit": limit, "remaining": remaining},
        }

    async def list_user_notebooks(self) -> list[dict[str, str]]:
        """Otwiera NotebookLM w Edge na profilu bota i pobiera listę istniejących notatników użytkownika."""
        profile_dir = self._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir)
                page = await context.new_page()
                await page.bring_to_front()
                try:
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

    async def _send_chat_and_read_clean_reply(
        self,
        page: Any,
        prompt_text: str,
        wait_sec: float = 60.0,
        log_cb: Callable[[str], None] | None = None,
    ) -> str:
        """Wysyła prompt do czatu NotebookLM, czeka na NOWĄ stabilną odpowiedź (3s) i usuwa przypisy cytowań."""
        chat_input = page.locator(
            "textarea[placeholder*='Ask a question or create something' i], "
            "textarea[placeholder*='Ask a question' i], "
            "textarea[placeholder*='Ask' i], "
            "textarea[placeholder*='Zapytaj' i], "
            "textarea"
        ).last
        if await chat_input.count() == 0:
            if log_cb:
                log_cb("[NotebookLM] Brak pola czatu w notatniku.")
            return ""

        msg_locator = page.locator(".message-content, [data-testid*='response'], article")
        prev_count = await msg_locator.count()

        await chat_input.fill(prompt_text)
        await chat_input.press("Enter")

        deadline = time.monotonic() + wait_sec
        raw_reply = ""
        last_text = ""
        stable_sec = 0

        while time.monotonic() < deadline:
            await page.wait_for_timeout(1000)
            cur_count = await msg_locator.count()
            if cur_count <= prev_count:
                continue

            current_text: str = await page.evaluate(
                """() => {
                    const nodes = Array.from(document.querySelectorAll('.message-content, [data-testid*="response"], article'));
                    if (nodes.length === 0) return '';
                    const clone = nodes[nodes.length - 1].cloneNode(true);
                    clone.querySelectorAll('sup, button, [class*="citation"], .citation-marker').forEach(el => el.remove());
                    return (clone.innerText || clone.textContent || '').trim();
                }"""
            )
            if current_text and current_text == last_text:
                stable_sec += 1
            else:
                last_text = current_text
                stable_sec = 0

            raw_reply = current_text
            if current_text and stable_sec >= 3:
                break

        cleaned = re.sub(r" ?\[\s*\d+(?:\s*,\s*\d+)*\s*\]", "", raw_reply).strip()
        cleaned = re.sub(r"(?<=[.!?])\s*\d+(?:\s*,\s*\d+)*(?=\s*(?:\n|$))", "", cleaned).strip()
        return cleaned

    async def _extract_brief_on_page(
        self,
        page: Any,
        log_cb: Callable[[str], None] | None = None,
    ) -> str:
        """Wysyła w czacie otwartego notatnika prompt wyciągający esencję pod prezentację i zwraca czysty brief."""
        if log_cb:
            log_cb("[NotebookLM] Wyciąganie esencji z notatnika pod prezentację (AI Brief)...")
        brief = await self._send_chat_and_read_clean_reply(page, self.BRIEF_EXTRACT_PROMPT, wait_sec=75.0, log_cb=log_cb)
        if log_cb:
            log_cb(f"[NotebookLM] Pobrano esencję pod prezentację ({len(brief)} znaków).")
        return brief

    async def extract_brief(
        self,
        notebook_url: str = "",
        notebook_title: str = "",
        topic: str = "",
        log_cb: Callable[[str], None] | None = None,
    ) -> str:
        """Otwiera wskazany notatnik (lub tworzy nowy przez Fast Research) i wyciąga esencję pod prezentację."""
        clean_url = (notebook_url or "").strip()
        clean_title = (notebook_title or "").strip()
        clean_topic = (topic or "").strip()
        if not clean_url.startswith("http") and not clean_title and not clean_topic:
            raise ValueError("Podaj URL/tytuł gotowego notatnika albo temat do utworzenia nowego.")

        profile_dir = self._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir, log_cb=log_cb)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    target_url = clean_url if clean_url.startswith("http") else "https://notebooklm.google.com/"
                    await page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(2500)
                    await self._ensure_notebook_workspace_ready(page, log_cb=log_cb)

                    if not clean_url.startswith("http") and clean_title:
                        card = page.get_by_text(clean_title, exact=True).first
                        if await card.count() == 0:
                            card = page.get_by_text(clean_title, exact=False).first
                        await card.wait_for(state="visible", timeout=20000)
                        await card.scroll_into_view_if_needed()
                        await card.click()
                        await page.wait_for_timeout(3000)
                    elif not clean_url.startswith("http") and clean_topic:
                        await self._create_notebook_and_fast_research(page, topic=clean_topic, log_cb=log_cb)
                        await self._rename_notebook(page, clean_topic, log_cb)

                    return await self._extract_brief_on_page(page, log_cb=log_cb)
                finally:
                    try:
                        await page.close()
                    except Exception:
                        pass
                    await context.close()