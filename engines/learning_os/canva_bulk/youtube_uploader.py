"""
Cel pliku:
    Kolejka publikacji klipów Canva Bulk Create na YouTube (pętla publikacji, pauza/wznowienie i upload CDP Studio).

Format danych wejściowych:
    Ustawienia metadanych YouTube oraz lista klipów oczekujących w kolejce.

Format danych wyjściowych:
    Zaktualizowane statusy publikacji klipów i logi postępu kolejki.

Klucze używane z `config.json`:
    `gemini_web.cdp_url`.
"""

from __future__ import annotations

from engines.learning_os.canva_bulk.constants import DEFAULT_YOUTUBE_SETTINGS

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Any

from config_loader import load_config


class CanvaBulkPublisherMixin:
    """Automatyzuje kolejkę wysyłki klipów na YouTube Studio (18:00)."""

    def update_settings(self, settings_patch: dict[str, Any]) -> dict[str, Any]:
        """Aktualizuje prompt oraz ustawienia kolejki publikacji YouTube."""
        if "prompt" in settings_patch and str(settings_patch["prompt"] or "").strip():
            self._state["prompt"] = str(settings_patch["prompt"]).strip()

        current = dict(self._state.get("settings") or DEFAULT_YOUTUBE_SETTINGS)
        for key, value in settings_patch.items():
            if key in DEFAULT_YOUTUBE_SETTINGS and value is not None:
                current[key] = value
        current["interval_seconds"] = max(0, int(current.get("interval_seconds", 60)))
        current["daily_limit"] = max(1, min(100, int(current.get("daily_limit", 30))))
        privacy = str(current.get("privacy") or "unlisted").lower()
        current["privacy"] = privacy if privacy in {"unlisted", "private", "public"} else "unlisted"
        self._state["settings"] = current
        self._save_state()
        return self.get_state()

    @staticmethod
    def _format_metadata(clip: dict[str, Any], settings: dict[str, Any]) -> tuple[str, str]:
        mapping = {
            "index": clip.get("index", 1),
            "clip_id": clip.get("clip_id", ""),
            "filename": Path(str(clip.get("filename") or clip.get("clip_id") or "")).stem,
            "scheduled_at": clip.get("scheduled_at", ""),
        }
        try:
            title = str(settings.get("title_template") or DEFAULT_YOUTUBE_SETTINGS["title_template"]).format(**mapping)
        except Exception:
            title = f"Zagadka #{mapping['index']} #shorts"
        try:
            desc = str(settings.get("description_template") or DEFAULT_YOUTUBE_SETTINGS["description_template"]).format(**mapping)
        except Exception:
            desc = f"Zagadka #{mapping['index']} ({mapping['scheduled_at']})"
        return title[:100].strip() or str(clip.get("clip_id")), desc.strip()

    async def _upload_via_youtube_studio_cdp(
        self,
        video_path: Path,
        title: str,
        description: str,
        privacy: str,
    ) -> tuple[str, str]:
        """Wysyła pojedynczy klip do YouTube Studio używając sesji Chrome CDP."""
        cfg = load_config(self.config_path)
        cdp_url = str(cfg.get("gemini_web", {}).get("cdp_url") or "http://127.0.0.1:9222")
        from playwright.async_api import async_playwright

        async with async_playwright() as p:
            try:
                browser = await p.chromium.connect_over_cdp(cdp_url, timeout=8000)
            except Exception as exc:
                raise RuntimeError(
                    f"Brak połączenia z oknem Chrome CDP ({cdp_url}). Otwórz okno bota i zaloguj się na YouTube Studio: {exc}"
                ) from exc

            if not browser.contexts:
                raise RuntimeError("Przeglądarka Chrome CDP nie ma aktywnego kontekstu profilu.")
            ctx = browser.contexts[0]
            page = await ctx.new_page()
            try:
                await page.goto("https://studio.youtube.com", wait_until="domcontentloaded", timeout=35000)
                if "accounts.google.com" in page.url:
                    raise RuntimeError("Sesja Google/YouTube wymaga zalogowania w oknie Chrome.")

                create_btn = page.locator("#create-icon, ytcp-button#create-icon").first
                await create_btn.wait_for(state="visible", timeout=20000)
                await create_btn.click()

                upload_item = page.locator("tp-yt-paper-item#text-item-0").first
                await upload_item.wait_for(state="visible", timeout=10000)
                await upload_item.click()

                file_input = page.locator('input[type="file"]').first
                await file_input.set_input_files(str(video_path))

                title_box = page.locator('#title-textarea #textbox, [aria-label*="Dodaj tytuł"], [aria-label*="Add a title"]').first
                await title_box.wait_for(state="visible", timeout=25000)
                await title_box.fill(title)

                desc_box = page.locator('#description-textarea #textbox, [aria-label*="Opowiedz widzom"], [aria-label*="Tell viewers"]').first
                if await desc_box.count() > 0:
                    await desc_box.fill(description)

                not_made_for_kids = page.locator('tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]').first
                if await not_made_for_kids.count() > 0:
                    await not_made_for_kids.click()

                next_btn = page.locator("#next-button").first
                for _ in range(3):
                    await next_btn.click()
                    await asyncio.sleep(0.8)

                privacy_map = {
                    "public": "PUBLIC",
                    "unlisted": "UNLISTED",
                    "private": "PRIVATE",
                }
                radio_name = privacy_map.get(privacy, "UNLISTED")
                privacy_radio = page.locator(f'tp-yt-paper-radio-button[name="{radio_name}"]').first
                await privacy_radio.wait_for(state="visible", timeout=15000)
                await privacy_radio.click()

                done_btn = page.locator("#done-button").first
                await done_btn.wait_for(state="enabled", timeout=30000)
                await done_btn.click()
                await asyncio.sleep(2.0)

                video_link_el = page.locator('a[href*="youtu.be/"], a[href*="youtube.com/watch"]').first
                yt_url = await video_link_el.get_attribute("href") if await video_link_el.count() > 0 else "https://studio.youtube.com"
                video_id = yt_url.rsplit("/", 1)[-1].split("?")[0] if yt_url else ""
                return video_id or "uploaded", yt_url or "https://studio.youtube.com"
            finally:
                try:
                    await page.close()
                except Exception:
                    pass

    async def _publisher_loop(self) -> None:
        self._publisher_state = "running"
        settings = dict(self._state.get("settings") or DEFAULT_YOUTUBE_SETTINGS)
        daily_limit = int(settings.get("daily_limit", 30))
        interval = int(settings.get("interval_seconds", 60))
        mode = str(settings.get("upload_mode") or "youtube_studio_bot")
        privacy = str(settings.get("privacy") or "unlisted")
        ready_statuses = {"Gotowy plik", "Zaplanowano (Gotowy plik)"}

        self._append_log(f"Start kolejki publikacji YouTube (tryb={mode}, prywatność={privacy}, interwał={interval}s, limit={daily_limit}).")
        try:
            ready_clips = [c for c in self._state.get("clips", []) if c.get("status") in ready_statuses]
            for i, clip in enumerate(ready_clips):
                if self._stop_requested:
                    break
                if self._published_today >= daily_limit:
                    self._append_log(f"Osiągnięto limit dzienny publikacji ({daily_limit}). Kolejka zatrzymana.")
                    break

                await self._pause_event.wait()
                if self._stop_requested:
                    break

                clip_id = str(clip.get("clip_id"))
                self._current_clip_id = clip_id
                file_path = Path(str(clip.get("file_path") or ""))
                if not file_path.is_file():
                    clip["status"] = "Błąd"
                    clip["error"] = f"Brak pliku wideo na dysku: {file_path}"
                    self._save_state()
                    self._append_log(f"BŁĄD [{clip_id}]: {clip['error']}")
                    continue

                title, desc = self._format_metadata(clip, settings)
                self._append_log(f"Wysyłanie [{clip_id}] (termin {clip.get('scheduled_at', '-')}) -> '{title}'...")

                try:
                    if mode == "simulate":
                        await asyncio.sleep(0.05)
                        vid = f"sim_{clip_id}"
                        url = f"https://youtube.com/shorts/{vid}"
                    else:
                        vid, url = await self._upload_via_youtube_studio_cdp(file_path, title, desc, privacy)

                    clip["status"] = "Wysłano na YouTube"
                    clip["youtube_video_id"] = vid
                    clip["youtube_url"] = url
                    clip["error"] = ""
                    clip["updated_at"] = datetime.now().isoformat(timespec="seconds")
                    self._published_today += 1
                    self._save_state()
                    self._append_log(f"Wysłano [{clip_id}] ({clip.get('scheduled_at', '')}) -> {url}")
                except Exception as exc:
                    clip["status"] = "Błąd"
                    clip["error"] = str(exc)
                    clip["updated_at"] = datetime.now().isoformat(timespec="seconds")
                    self._save_state()
                    self._append_log(f"BŁĄD [{clip_id}]: {exc}")

                if i < len(ready_clips) - 1 and interval > 0 and not self._stop_requested:
                    self._append_log(f"Oczekiwanie {interval}s przed kolejnym klipem...")
                    for _ in range(interval):
                        if self._stop_requested:
                            break
                        await self._pause_event.wait()
                        await asyncio.sleep(1.0)

            self._publisher_state = "stopped" if self._stop_requested else "completed"
        except asyncio.CancelledError:
            self._publisher_state = "stopped"
        finally:
            self._current_clip_id = ""
            self._append_log(f"Zakończono cykl kolejki publikacji (status={self._publisher_state}).")

    def start_publish(self) -> dict[str, Any]:
        """Uruchamia asynchroniczną wysyłkę gotowych klipów jako osobne filmy na YouTube."""
        if self._publisher_task and not self._publisher_task.done():
            raise RuntimeError("Kolejka publikacji YouTube już działa.")
        ready_statuses = {"Gotowy plik", "Zaplanowano (Gotowy plik)"}
        ready = [c for c in self._state.get("clips", []) if c.get("status") in ready_statuses]
        if not ready:
            raise ValueError("Brak klipów gotowych do wysłania na YouTube.")
        self._stop_requested = False
        self._pause_event.set()
        self._publisher_task = asyncio.create_task(self._publisher_loop())
        self._publisher_state = "running"
        return self.get_state()

    def pause_publish(self) -> dict[str, Any]:
        """Wstrzymuje kolejkę po zakończeniu bieżącego kroku."""
        self._pause_event.clear()
        if self._publisher_state == "running":
            self._publisher_state = "paused"
            self._append_log("Wstrzymano kolejkę publikacji YouTube.")
        return self.get_state()

    def resume_publish(self) -> dict[str, Any]:
        """Wznawia wstrzymaną kolejkę publikacji YouTube."""
        self._pause_event.set()
        if self._publisher_state == "paused":
            self._publisher_state = "running"
            self._append_log("Wznowiono kolejkę publikacji YouTube.")
        return self.get_state()

    def stop_publish(self) -> dict[str, Any]:
        """Zatrzymuje kolejkę publikacji."""
        self._stop_requested = True
        self._pause_event.set()
        if self._publisher_task and not self._publisher_task.done():
            self._publisher_state = "stopped"
        self._append_log("Zlecono zatrzymanie kolejki publikacji.")
        return self.get_state()

    def retry_failed(self) -> dict[str, Any]:
        """Przywraca błędne klipy do kolejki (ze statusem `Zaplanowano (Gotowy plik)`)."""
        changed = 0
        for clip in self._state.get("clips", []):
            if clip.get("status") == "Błąd":
                fp = str(clip.get("file_path") or "")
                if fp and Path(fp).is_file():
                    clip["status"] = "Zaplanowano (Gotowy plik)"
                    clip["error"] = ""
                    changed += 1
        self._save_state()
        self._append_log(f"Przywrócono {changed} błędnych pozycji do ponownej publikacji.")
        return self.get_state()
