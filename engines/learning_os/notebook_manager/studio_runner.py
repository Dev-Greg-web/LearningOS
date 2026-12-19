"""
Cel pliku:
    Orkiestrator uruchomień generatorów Studio (tryb NotebookLM vs Wersja własna vs Przerobiony) i pobieranie artefaktów.

Format danych wejściowych:
    `task_id`, `notebook_url`, typ artefaktu, tryb i opcje.

Format danych wyjściowych:
    Pobrane/wyekstrahowane artefakty zapisane w cache notatnika.

Klucze używane z `config.json`:
    `visual.notebooklm.profile_dir`, `visual.notebooklm.timeout_ms`.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from engines.composer.universal_media import ensure_universal_mp4
from engines.visual.notebooklm_engine import close_open_dropdowns

import asyncio
import json
import uuid
from datetime import datetime
from typing import Any

try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None

from engines.gemini_web_bot import CHROME_PROFILE_LOCK, launch_visible_chrome
from engines.learning_os.notebook_manager.cache_store import (
    sanitize_studio_options,
    STUDIO_ARTIFACT_TYPES,
    _extract_json_block,
    flatten_mind_map_nodes,
    is_valid_artifact_title,
)


class NotebookStudioRunnerMixin:
    """Pobieranie gotowych artefaktów z Studio NLM i obsługa potoku generowania."""

    async def _download_or_extract_studio_artifact(
        self,
        page: Any,
        artifact_type: str,
        target_title: str | None,
    ) -> tuple[str | None, dict[str, Any]]:
        """Pobiera plik (.wav/.mp3/.mp4/.pdf/.png) lub strukturę DOM gotowego artefaktu z panelu Studio NLM."""
        media_url: str | None = None
        payload: dict[str, Any] = {}

        cards = page.locator('[class*="artifact"], [data-testid*="artifact"], .studio-card, .generated-item')
        target_card = cards.first
        if target_title:
            named = cards.filter(has_text=target_title).first
            if await named.count() > 0:
                target_card = named
            else:
                raise RuntimeError(f"Nie znaleziono karty artefaktu: {target_title}")

        # 1. Próba pobrania pliku (Audio, Video, Slide Deck, Infographic) przez menu more_vert -> Download
        if artifact_type in ("audio_overview", "video_overview", "slide_deck", "infographic") and await target_card.count() > 0:
            try:
                more_btn = target_card.locator('button[aria-label*="more" i], button:has-text("more_vert")').last
                if await more_btn.count() > 0 and await more_btn.is_visible():
                    await more_btn.click()
                    await page.wait_for_timeout(350)
                    dl_item = page.locator('[role="menuitem"]:has-text("Download"), [role="menuitem"]:has-text("Pobierz"), button:has-text("Download")').first
                    if await dl_item.count() > 0 and await dl_item.is_visible():
                        async with page.expect_download(timeout=12000) as dl_info:
                            await dl_item.click()
                        download = await dl_info.value
                        extensions = {"video_overview": ".mp4", "audio_overview": ".wav", "slide_deck": ".pdf", "infographic": ".png"}
                        ext = Path(download.suggested_filename or "").suffix or extensions[artifact_type]
                        dest = self.media_dir / f"nlm_{artifact_type}_{uuid.uuid4().hex[:6]}{ext}"
                        await download.save_as(str(dest))
                        if artifact_type == "video_overview" and dest.suffix.lower() == ".mp4":
                            try:
                                await asyncio.to_thread(ensure_universal_mp4, dest, dest)
                            except Exception:
                                pass
                        elif artifact_type == "audio_overview":
                            ffmpeg_bin = shutil.which("ffmpeg")
                            if ffmpeg_bin:
                                normalized = dest.with_name(f"{dest.stem}_48k_stereo.wav")
                                try:
                                    await asyncio.to_thread(subprocess.run, [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error", "-i", str(dest), "-vn", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(normalized)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60)
                                    dest.unlink(missing_ok=True)
                                    dest = normalized
                                except Exception:
                                    normalized.unlink(missing_ok=True)
                        media_url = f"/api/notebook-manager/media/{dest.name}"
                        return media_url, payload
                    backdrop = page.locator('.cdk-overlay-backdrop').last
                    if await backdrop.count() > 0 and await backdrop.is_visible():
                        await backdrop.click()
            except Exception as exc:
                raise RuntimeError(f"Nie udało się pobrać artefaktu ze Studio: {exc}") from exc

        # 2. Otwórz kartę artefaktu w NLM i odczytaj jego strukturę DOM (Report, Quiz, Flashcards, Mind Map)
        if await target_card.count() > 0:
            try:
                await target_card.click()
                await page.wait_for_timeout(1500)

                if artifact_type == "mind_map":
                    # Rozwiń wszystkie zwinięte gałęzie drzewa Mind Map w NLM (do 6 przejść bez ucinania)
                    for _ in range(6):
                        clicked_any = await page.evaluate(
                            """() => {
                                const viewer = document.querySelector('mat-dialog-container, [role="dialog"], .artifact-viewer, .studio-viewer, mind-map') || document.body;
                                let cnt = 0;
                                viewer.querySelectorAll('button[aria-label*="expand" i], button[aria-label*="rozwiń" i], button, [role="button"], svg g').forEach((el) => {
                                    const txt = (el.textContent || '').trim();
                                    const aria = (el.getAttribute('aria-label') || '').toLowerCase();
                                    if (txt === '+' || txt === '>' || aria.includes('expand') || aria.includes('rozwiń')) {
                                        try { el.click(); cnt++; } catch {}
                                    }
                                });
                                return cnt;
                            }"""
                        )
                        if not clicked_any:
                            break
                        await page.wait_for_timeout(550)

                extracted = await page.evaluate(
                    """(artType) => {
                        const viewer = document.querySelector('mat-dialog-container, [role="dialog"], .artifact-viewer, .studio-viewer, mind-map') || document.body;
                        const text = (viewer.innerText || '').trim();
                        if (artType === 'mind_map') {
                            const items = [];
                            viewer.querySelectorAll('svg text, [class*="node-label"], [class*="node"] span, [role="treeitem"]').forEach((el) => {
                                const lbl = (el.textContent || '').replace(/\\s+/g, ' ').trim();
                                if (!lbl || lbl.length < 2) return;
                                const r = el.getBoundingClientRect();
                                items.push({ label: lbl, x: r.left, y: r.top });
                            });
                            return { items: items.slice(0, 160), text: text.slice(0, 12000) };
                        }
                        return { text: text.slice(0, 8000) };
                    }""",
                    artifact_type,
                )
                raw_txt = str((extracted or {}).get("text") or "").strip()
                if artifact_type == "mind_map" and (extracted or {}).get("items"):
                    payload["mind_map_tree"] = self._build_mind_map_tree_from_coords(
                        extracted["items"], fallback_title=target_title or "Mind Map"
                    )
                elif raw_txt:
                    lines = [ln.strip() for ln in raw_txt.splitlines() if len(ln.strip()) > 3]
                    if artifact_type == "report":
                        payload = {"markdown": raw_txt, "sections": [{"heading": target_title or "Raport NotebookLM", "bullets": lines[:12]}]}
                    elif artifact_type == "flashcards":
                        payload = {"cards": [{"front": lines[i], "back": lines[i + 1] if i + 1 < len(lines) else lines[i]} for i in range(0, min(len(lines), 12), 2)]}
                    elif artifact_type == "quiz":
                        payload = {
                            "questions": [
                                {"id": f"nq_{i+1}", "type": "abc", "question": lines[i], "options": lines[i+1:i+4] or ["Opcja A", "Opcja B"], "correctIndex": 0, "explanation": ""}
                                for i in range(0, min(len(lines), 12), 4)
                            ]
                        }
                    else:
                        payload = {"markdown": raw_txt}
                close_btn = page.locator('mat-dialog-container button[aria-label*="close" i], [role="dialog"] button[aria-label*="close" i]').first
                if await close_btn.count() > 0 and await close_btn.is_visible():
                    await close_btn.click()
            except Exception as exc:
                raise RuntimeError(f"Nie udało się odczytać artefaktu ze Studio: {exc}") from exc

        return media_url, payload

    async def _run_studio_generation(
        self,
        task_id: str,
        nb_url: str,
        artifact_type: str,
        options: dict[str, Any] | None = None,
    ) -> None:
        """Klika kafelek Studio w NotebookLM, wypełnia dialog, czeka na ukończenie i pobiera artefakt (ZERO czatu)."""
        task = self._studio_tasks[task_id]
        clean_opts = sanitize_studio_options(artifact_type, options)
        meta = next((a for a in STUDIO_ARTIFACT_TYPES if a["id"] == artifact_type), None)
        selector_pattern = meta["nlm_selector_text"] if meta else artifact_type
        engine = self._nlm_engine()
        profile_dir = engine._profile_dir_path()
        try:
            async with CHROME_PROFILE_LOCK:
                async with async_playwright() as p:
                    context = await launch_visible_chrome(p, profile_dir)
                    try:
                        page = await self._get_or_open_notebook_page(context, nb_url)
                        await engine._expand_studio_panel_if_collapsed(page)
                        await close_open_dropdowns(page)

                        before_state = await self._scrape_notebook_workspace(page, nb_url)
                        before_titles = {a.get("title", "") for a in before_state.get("artifacts", [])}

                        task["progress"] = 30
                        task["message"] = f"Klikanie kafelka '{meta['label'] if meta else artifact_type}' w Studio NLM..."

                        pattern = re.compile(selector_pattern, re.I)
                        tile = page.get_by_role("button", name=pattern).first
                        if await tile.count() == 0:
                            tile = page.locator(f'button:has-text("{selector_pattern.split("|")[0]}")').first

                        # Jeśli przy kafelku jest ikona ołówka (Customize), kliknij ją w pierwszej kolejności
                        if await tile.count() > 0 and await tile.is_visible():
                            edit_btn = tile.locator('button[aria-label*="Customize" i], button[aria-label*="Dostosuj" i], button[aria-label*="edit" i]').first
                            if await edit_btn.count() > 0 and await edit_btn.is_visible():
                                await edit_btn.click()
                            else:
                                await tile.click()
                            await page.wait_for_timeout(1500)

                        # Wypełnij okno konfiguracji Studio NLM i kliknij Generate now (bez uciekania w czat)
                        dlg_open = await page.locator('[role="dialog"], mat-dialog-container').count() > 0
                        clicked_gen = await self._apply_studio_dialog_options(page, artifact_type, clean_opts)
                        if dlg_open and not clicked_gen:
                            raise RuntimeError(
                                f"Nie udało się kliknąć przycisku 'Generate now' w oknie {meta['label'] if meta else artifact_type} w Studio NotebookLM."
                            )

                        task["progress"] = 50
                        task["message"] = "Generowanie w Studio NLM..."
                        ready_title = await self._wait_for_studio_artifact_ready(page, task, before_titles, timeout_sec=150.0)
                        if not ready_title:
                            raise RuntimeError("Nie pojawił się nowy gotowy artefakt w Studio przed upływem czasu.")

                        task["progress"] = 90
                        task["message"] = "Pobieranie gotowego artefaktu ze Studio NLM..."
                        media_url, extracted_payload = await self._download_or_extract_studio_artifact(page, artifact_type, ready_title)

                        state = await self._scrape_notebook_workspace(page, nb_url)
                        if artifact_type == "mind_map" and extracted_payload.get("mind_map_tree"):
                            state["mind_map"] = extracted_payload["mind_map_tree"]

                        existing_nlm = next(
                            (
                                a for a in state.get("artifacts", [])
                                if a.get("title") == ready_title
                            ),
                            None,
                        )
                        if existing_nlm:
                            if media_url:
                                existing_nlm["media_url"] = media_url
                            if extracted_payload:
                                existing_nlm["payload"] = extracted_payload
                            existing_nlm["status"] = "Dostępny w NLM" if not media_url and not extracted_payload else "Gotowy"
                            existing_nlm["options"] = clean_opts
                        else:
                            state.setdefault("artifacts", []).insert(
                                0,
                                {
                                    "id": f"nlm_{artifact_type}_{uuid.uuid4().hex[:6]}",
                                    "title": ready_title or (meta["label"] if meta else artifact_type),
                                    "meta": f"{clean_opts.get('language', 'polski')}",
                                    "artifact_type": artifact_type,
                                    "source_origin": "NotebookLM",
                                    "status": "Dostępny w NLM" if not media_url and not extracted_payload else "Gotowy",
                                    "created_at": datetime.now().strftime("%H:%M"),
                                    "media_url": media_url,
                                    "options": clean_opts,
                                    "payload": extracted_payload,
                                },
                            )
                        self.save_cache(state)
                    finally:
                        await context.close()

            task["status"] = "completed"
            task["progress"] = 100
            task["message"] = f"Generowanie zakończone w Studio NLM: {meta['label'] if meta else artifact_type}"
            task["state"] = self.load_cache(nb_url)
        except Exception as exc:
            task["status"] = "failed"
            task["progress"] = 0
            task["message"] = f"Błąd Studio ({artifact_type}): {exc}"
