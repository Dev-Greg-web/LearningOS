"""
Cel pliku:
    Kolejkowanie zadań Studio Notebook Managera oraz automatyzacja okien modalnych w prawym panelu Studio NLM.

Format danych wejściowych:
    Typ artefaktu, opcje modala (`sanitize_studio_options`) i strona Playwright.

Format danych wyjściowych:
    Identyfikator zadania `task_id`, status postępu oraz gotowy artefakt w Studio NLM.

Klucze używane z `config.json`:
    `visual.notebooklm.profile_dir`, `visual.notebooklm.timeout_ms`.
"""

from __future__ import annotations

import re

import asyncio
import uuid
from datetime import datetime
from typing import Any

from playwright.async_api import async_playwright

from engines.gemini_web_bot import CHROME_PROFILE_LOCK, launch_visible_chrome
from engines.learning_os.notebook_manager.cache_store import (
    STUDIO_ARTIFACT_TYPES,
    notebook_id_from_url,
    VISUAL_STYLES_EXPLAINER,
    _is_english_language,
    is_valid_artifact_title,
    sanitize_studio_options,
)
from engines.visual.notebooklm_engine import NotebookLMVisualEngine, close_open_dropdowns


class NotebookStudioDialogsMixin:
    """Kolejka zadań Studio i wypełnianie okien konfiguracyjnych NLM."""

    def start_studio_generation(
        self,
        notebook_url: str,
        artifact_type: str,
        mode: str = "notebooklm",
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Uruchamia generowanie artefaktu Studio w trybie `notebooklm` lub `custom` ('Wersja własna')."""
        valid_ids = {a["id"] for a in STUDIO_ARTIFACT_TYPES}
        if artifact_type not in valid_ids:
            raise ValueError(f"Nieznany typ artefaktu Studio: {artifact_type}")
        nb_url = self._normalize_notebook_url(notebook_url)
        clean_mode = "custom" if (mode == "custom" or artifact_type in ("timeline", "cause_effect")) else "notebooklm"
        clean_opts = sanitize_studio_options(artifact_type, options)

        task_id = f"nlm_studio_{uuid.uuid4().hex[:8]}"
        if clean_mode == "custom":
            state = self.load_cache(nb_url)
            art = self._build_custom_artifact(state, artifact_type, options=clean_opts)
            self.save_cache(state)
            task_info = {
                "task_id": task_id,
                "notebook_url": nb_url,
                "artifact_type": artifact_type,
                "mode": "custom",
                "options": clean_opts,
                "status": "completed",
                "progress": 100,
                "message": f"Wygenerowano lokalną wersję własną: {art['title']}",
                "state": state,
            }
            self._studio_tasks[task_id] = task_info
            return dict(task_info)

        task_info = {
            "task_id": task_id,
            "notebook_url": nb_url,
            "artifact_type": artifact_type,
            "mode": "notebooklm",
            "options": clean_opts,
            "status": "running",
            "progress": 10,
            "message": f"Uruchamianie generatora {artifact_type} w NotebookLM...",
            "state": None,
        }
        self._studio_tasks[task_id] = task_info
        asyncio.create_task(self._run_studio_generation(task_id, nb_url, artifact_type, options=clean_opts))
        return dict(task_info)

    def get_studio_task(self, task_id: str) -> dict[str, Any]:
        """Zwraca status zadania generowania artefaktu Studio."""
        if task_id not in self._studio_tasks:
            raise KeyError(f"Nie znaleziono zadania Studio '{task_id}'.")
        return dict(self._studio_tasks[task_id])

    async def _click_dialog_option(self, page: Any, text_value: str | None) -> bool:
        """Klika opcję/pigułkę/przycisk o podanej etykiecie wewnątrz otwartego modalu Studio NLM."""
        val = str(text_value or "").strip()
        if not val:
            return False
        dlg = page.locator('mat-dialog-container, [role="dialog"]').last
        if await dlg.count() == 0:
            return False
        pat = re.compile(rf"^\s*{re.escape(val)}\s*$", re.I)
        for loc in (
            dlg.get_by_role("button", name=pat).first,
            dlg.get_by_role("radio", name=pat).first,
            dlg.get_by_role("option", name=pat).first,
            dlg.locator(f'button:has-text("{val}"), [role="button"]:has-text("{val}"), mat-chip:has-text("{val}"), label:has-text("{val}")').first,
        ):
            try:
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.click()
                    await page.wait_for_timeout(250)
                    return True
            except Exception:
                continue
        return False

    @staticmethod
    async def _get_or_open_notebook_page(context: Any, nb_url: str) -> Any:
        """Zwraca istniejącą kartę Playwright z tym samym notatnikiem (bez przeładowywania), albo otwiera nową."""
        nb_id = notebook_id_from_url(nb_url)
        for existing in list(getattr(context, "pages", []) or []):
            try:
                cur_url = str(existing.url or "")
                if nb_id and nb_id in cur_url:
                    await existing.bring_to_front()
                    return existing
            except Exception:
                continue
        page = await context.new_page()
        await page.bring_to_front()
        await page.goto(nb_url, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(2500)
        return page

    async def _apply_studio_dialog_options(self, page: Any, artifact_type: str, clean_opts: dict[str, Any]) -> bool:
        """Wypełnia otwarte okno konfiguracji Studio w NotebookLM i niezawodnie klika `Generate now` (ZERO czatu i ZERO Escape)."""
        dlg = page.locator('[role="dialog"], mat-dialog-container, .cdk-overlay-pane:has(button)').last
        if await dlg.count() == 0 or not await dlg.is_visible():
            return False

        # 1. Wybór formatu / szablonu / poziomu trudności / długości / stylu
        for key in ("format", "report_format", "template", "visual_style", "num_questions", "difficulty", "include_images", "length"):
            val = clean_opts.get(key)
            if val:
                await self._click_dialog_option(page, str(val))

        for qt in clean_opts.get("question_types") or []:
            await self._click_dialog_option(page, str(qt))

        # 2. Język (bez zamykania modala)
        lang = str(clean_opts.get("language") or "").strip()
        if lang:
            lang_sel = dlg.locator('mat-select, select, [role="combobox"]').first
            try:
                if await lang_sel.count() > 0 and await lang_sel.is_visible():
                    await lang_sel.click()
                    await page.wait_for_timeout(300)
                    opt = page.locator(f'mat-option:has-text("{lang}"), [role="option"]:has-text("{lang}")').first
                    if await opt.count() > 0 and await opt.is_visible():
                        await opt.click()
                        await page.wait_for_timeout(250)
                    else:
                        backdrop = page.locator('.cdk-overlay-backdrop').last
                        if await backdrop.count() > 0 and await backdrop.is_visible():
                            await backdrop.click()
                            await page.wait_for_timeout(200)
            except Exception:
                pass

        # 3. Pole opisu / tematu (fill + zdarzenia input/change dla Angular, aby odblokować Generate now)
        focus_txt = str(clean_opts.get("focus_prompt") or "").strip()
        if focus_txt:
            dlg_area = dlg.locator("textarea, input[type='text']").last
            try:
                if await dlg_area.count() > 0 and await dlg_area.is_visible():
                    await dlg_area.fill(focus_txt)
                    await dlg_area.evaluate(
                        """(el) => {
                            el.dispatchEvent(new Event('input', { bubbles: true }));
                            el.dispatchEvent(new Event('change', { bubbles: true }));
                        }"""
                    )
                    await page.wait_for_timeout(250)
            except Exception:
                pass

        # 4. 3-poziomowa lokalizacja i niezawodne kliknięcie przycisku Generate now (bez X / Generate later)
        candidates = [
            dlg.get_by_role("button", name=re.compile(r"^(?!.*later).*(Generate now|Generuj teraz|Generate)", re.I)).last,
            dlg.locator("button:has-text('Generate now'), button:has-text('Generuj teraz')").last,
            dlg.locator("mat-dialog-actions button:not([disabled]), [role='dialog'] footer button:not([disabled])").last,
        ]
        for gen_btn in candidates:
            try:
                if await gen_btn.count() == 0:
                    continue
                await gen_btn.wait_for(state="visible", timeout=3000)
                btn_txt = (await gen_btn.inner_text() or "").strip().lower()
                if btn_txt in ("x", "×", "close", "zamknij") or "later" in btn_txt or "później" in btn_txt:
                    continue
                for _ in range(10):
                    if not await gen_btn.is_disabled():
                        break
                    await page.wait_for_timeout(200)
                if await gen_btn.is_disabled():
                    continue
                try:
                    await gen_btn.click(timeout=3000)
                except Exception:
                    try:
                        await gen_btn.dispatch_event("click")
                    except Exception:
                        await gen_btn.evaluate("el => el.click()")
                try:
                    await dlg.wait_for(state="hidden", timeout=8000)
                except Exception:
                    await page.wait_for_timeout(1200)
                return True
            except Exception:
                continue
        return False

    async def _wait_for_studio_artifact_ready(
        self,
        page: Any,
        task: dict[str, Any],
        before_titles: set[str],
        timeout_sec: float = 150.0,
    ) -> str | None:
        """Monitoruje panel Studio w NotebookLM aż pojawi się nowy/gotowy artefakt (bez dotykania czatu)."""
        elapsed = 0.0
        step = 2.5
        while elapsed < timeout_sec:
            status_info = await page.evaluate(
                """() => {
                    const busy = Boolean(document.querySelector('mat-spinner, [role="progressbar"], .loading-spinner, [class*="generating"]'));
                    const titles = [];
                    document.querySelectorAll('[class*="artifact"], [data-testid*="artifact"], .studio-card, .generated-item').forEach((el) => {
                        const clone = el.cloneNode(true);
                        clone.querySelectorAll('mat-icon, .google-symbols, .material-icons, .material-symbols-outlined, svg, button[aria-label*="more" i]').forEach(n => n.remove());
                        const lines = (clone.innerText || clone.textContent || '').split('\\n').map(s => s.trim()).filter(Boolean);
                        if (lines.length) titles.push(lines[0]);
                    });
                    return { busy, titles };
                }"""
            )
            valid_now = [t for t in (status_info.get("titles") or []) if is_valid_artifact_title(t)]
            new_titles = [t for t in valid_now if t not in before_titles]
            if new_titles and not status_info.get("busy"):
                return new_titles[0]
            if elapsed >= 8.0 and not status_info.get("busy") and valid_now:
                return new_titles[0] if new_titles else valid_now[0]

            pct = min(85, 50 + int((elapsed / timeout_sec) * 35))
            task["progress"] = pct
            task["message"] = "Generowanie w Studio NLM..."
            await page.wait_for_timeout(int(step * 1000))
            elapsed += step
        return None
