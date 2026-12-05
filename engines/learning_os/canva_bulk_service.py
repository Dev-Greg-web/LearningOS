"""
Cel pliku:
    Serwis backendowy modułu **Canva Bulk Create** w Learning OS:
    przechowuje trwałą ścieżkę folderu pobierania i docelowego folderu klipów wideo
    w `config.json`, monitoruje/skanuje paczki `.zip` z eksportu Canvy i automatycznie
    je rozpakowuje do podfolderu roboczego (`temp/canva_bulk_unzipped`), oczekuje na
    wyraźną zgodę użytkownika przed przeniesieniem plików do folderu wideo, wyznacza
    wolne sloty publikacji na YouTube na godzinę **18:00** oraz realizuje kolejkę wysyłki.

Format danych wejściowych:
    - Konfiguracja folderów (`downloads_dir`, `target_video_dir`, `auto_watch`),
      paczki `.zip` wyeksportowane z Canva Bulk Create oraz ustawienia kolejki YouTube.

Format danych wyjściowych:
    - Stan kolejki (`folder_config`, `pending_move`, `clips`, `counts`, `settings`,
      `publisher`, `processed_zips`, `template_url`, `default_prompt`).

Klucze używane z `config.json`:
    - `learning_os.canva_bulk.downloads_dir`
    - `learning_os.canva_bulk.target_video_dir`
    - `learning_os.canva_bulk.auto_watch`
    - `gemini_web.cdp_url`
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import uuid
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from config_loader import load_config, save_config

CANVA_BULK_TEMPLATE_URL = "https://www.canva.com/design/DAHczVCpzf8/P_k8y6MlCldDpbbu_nGhJQ/edit"
DEFAULT_RIDDLES_PROMPT = (
    "Daj mi trzydzieści zagadek i odpowiedzi w tabeli. "
    "Dodaj zmieszaną albo pytającą emotkę na końcu pytań i dodawaj emotki do odpowiedzi, gdzie jest to możliwe."
)

SUPPORTED_VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv"}

DEFAULT_YOUTUBE_SETTINGS: dict[str, Any] = {
    "title_template": "Zagadka #{index} 🤔 Sprawdź czy zgadniesz! #shorts",
    "description_template": "Codzienna zagadka #{index} ({filename})!\n\nZaplanowano na: {scheduled_at}\n\n#zagadka #shorts #learningos",
    "tags": "zagadka,shorts,quiz,ciekawostki",
    "privacy": "unlisted",
    "interval_seconds": 60,
    "daily_limit": 30,
    "upload_mode": "youtube_studio_bot",
}


def _natural_sort_key(text: str) -> list[Any]:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]


def compute_next_18_00_slot(existing_dates: set[date], now: datetime | None = None) -> datetime:
    """
    Wyznacza najbliższy wolny termin publikacji na godzinę 18:00:
    - Jeśli dziś jest przed 18:00 i na dziś nie ma jeszcze zaplanowanego filmu -> dziś 18:00.
    - Jeśli dziś jest po 18:00 (lub o/po 18:00) albo dzisiejszy slot 18:00 jest już zajęty
      -> szuka najbliższego kolejnego dnia bez zaplanowanego filmu i zwraca 18:00 tego dnia.
    """
    ref = now or datetime.now()
    today = ref.date()
    if ref.hour < 18 and today not in existing_dates:
        return datetime(today.year, today.month, today.day, 18, 0, 0)

    candidate = today + timedelta(days=1)
    while candidate in existing_dates:
        candidate += timedelta(days=1)
    return datetime(candidate.year, candidate.month, candidate.day, 18, 0, 0)


class CanvaBulkService:
    """Zarządza ścieżkami folderów, auto-unzip `.zip`, zgodą na przeniesienie i kolejką YouTube 18:00."""

    def __init__(self, base_dir: Path, uploads_dir: Path | None = None) -> None:
        self.base_dir = Path(base_dir)
        self.config_path = self.base_dir / "config.json"
        self.queue_file = self.base_dir / "temp" / "canva_bulk_queue.json"
        self.queue_file.parent.mkdir(parents=True, exist_ok=True)
        self.staging_dir = self.base_dir / "temp" / "canva_bulk_unzipped"
        self.staging_dir.mkdir(parents=True, exist_ok=True)
        self.uploads_dir = Path(uploads_dir or (self.base_dir / "output" / "canva_bulk_clips"))
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

        self._pause_event = asyncio.Event()
        self._pause_event.set()
        self._stop_requested = False
        self._publisher_task: asyncio.Task[None] | None = None
        self._publisher_state = "idle"
        self._current_clip_id = ""
        self._published_today = 0
        self._logs: list[str] = []

        self._state = self._load_state()

    def _load_state(self) -> dict[str, Any]:
        default_state: dict[str, Any] = {
            "prompt": DEFAULT_RIDDLES_PROMPT,
            "processed_zips": {},
            "pending_move": [],
            "clips": [],
            "settings": dict(DEFAULT_YOUTUBE_SETTINGS),
        }
        if not self.queue_file.exists():
            return default_state
        try:
            loaded = json.loads(self.queue_file.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                settings = {**DEFAULT_YOUTUBE_SETTINGS, **(loaded.get("settings") or {})}
                return {
                    "prompt": str(loaded.get("prompt") or DEFAULT_RIDDLES_PROMPT),
                    "processed_zips": dict(loaded.get("processed_zips") or {}),
                    "pending_move": list(loaded.get("pending_move") or []),
                    "clips": list(loaded.get("clips") or []),
                    "settings": settings,
                }
        except Exception:
            pass
        return default_state

    def _save_state(self) -> None:
        self.queue_file.parent.mkdir(parents=True, exist_ok=True)
        self.queue_file.write_text(
            json.dumps(self._state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _append_log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._logs.append(f"[{ts}] {msg}")
        if len(self._logs) > 250:
            self._logs = self._logs[-250:]

    def get_folder_config(self) -> dict[str, Any]:
        """Zwraca zapisane ścieżki folderu pobierania i docelowego folderu klipów wideo."""
        cfg = load_config(self.config_path)
        cb_cfg = dict(cfg.get("learning_os", {}).get("canva_bulk", {}) or {})
        raw_dl = str(cb_cfg.get("downloads_dir") or "").strip()
        default_downloads = str(Path.home() / "Downloads")
        default_target = str(self.uploads_dir)
        downloads_dir = raw_dl or default_downloads
        target_video_dir = str(cb_cfg.get("target_video_dir") or default_target).strip() or default_target
        auto_watch = bool(cb_cfg.get("auto_watch", True))
        return {
            "downloads_dir": downloads_dir,
            "target_video_dir": target_video_dir,
            "auto_watch": auto_watch,
            "configured": bool(raw_dl),
        }

    def save_folder_config(
        self,
        downloads_dir: str,
        target_video_dir: str,
        auto_watch: bool | None = None,
    ) -> dict[str, Any]:
        """Zapisuje trwale ścieżkę pobierania i docelowy folder wideo w `config.json`."""
        cfg = load_config(self.config_path)
        learning_os = dict(cfg.get("learning_os") or {})
        current = self.get_folder_config()
        clean_dl = str(downloads_dir or "").strip() or current["downloads_dir"]
        clean_target = str(target_video_dir or "").strip() or current["target_video_dir"]
        watch_flag = current["auto_watch"] if auto_watch is None else bool(auto_watch)

        learning_os["canva_bulk"] = {
            "downloads_dir": clean_dl,
            "target_video_dir": clean_target,
            "auto_watch": watch_flag,
        }
        cfg["learning_os"] = learning_os
        save_config(cfg, self.config_path)
        self._append_log(f"Zapisano trwałe ścieżki: Pobieranie='{clean_dl}', Wideo='{clean_target}'.")
        return self.get_state()

    def _collect_occupied_dates(self) -> set[date]:
        occupied: set[date] = set()
        for clip in self._state.get("clips", []):
            raw_date = str(clip.get("scheduled_date") or "").strip()
            if not raw_date or clip.get("status") == "Anulowano":
                continue
            try:
                occupied.add(date.fromisoformat(raw_date))
            except ValueError:
                continue
        return occupied

    def get_state(self) -> dict[str, Any]:
        """Zwraca pełny stan modułu Canva Bulk Create dla UI i API."""
        clips = self._state.get("clips", [])
        pending_move = self._state.get("pending_move", [])
        folder_cfg = self.get_folder_config()
        ready_statuses = {"Gotowy plik", "Zaplanowano (Gotowy plik)"}
        counts = {
            "total": len(clips),
            "pending_move": len(pending_move),
            "ready": sum(1 for c in clips if c.get("status") in ready_statuses),
            "uploaded": sum(1 for c in clips if c.get("status") == "Wysłano na YouTube"),
            "error": sum(1 for c in clips if c.get("status") == "Błąd"),
        }
        return {
            "template_url": CANVA_BULK_TEMPLATE_URL,
            "default_prompt": DEFAULT_RIDDLES_PROMPT,
            "prompt": self._state.get("prompt", DEFAULT_RIDDLES_PROMPT),
            "folder_config": folder_cfg,
            "pending_move": pending_move,
            "clips": clips,
            "counts": counts,
            "processed_zips_count": len(self._state.get("processed_zips", {})),
            "settings": self._state.get("settings", dict(DEFAULT_YOUTUBE_SETTINGS)),
            "publisher": {
                "state": self._publisher_state,
                "current_clip_id": self._current_clip_id,
                "published_today": self._published_today,
                "logs": list(self._logs),
            },
        }

    def scan_and_auto_unzip(self) -> dict[str, Any]:
        """
        Skanuje trwały folder pobierania w poszukiwaniu nowych paczek `.zip` z Canvy,
        rozpakowuje z nich pliki wideo do podfolderu roboczego i umieszcza je na liście
        oczekujących na zgodę użytkownika (`pending_move`).
        """
        folder_cfg = self.get_folder_config()
        dl_dir = Path(folder_cfg["downloads_dir"])
        if not dl_dir.exists() or not dl_dir.is_dir():
            raise FileNotFoundError(f"Folder pobierania nie istnieje: {dl_dir}")

        processed = self._state.setdefault("processed_zips", {})
        pending = self._state.setdefault("pending_move", [])
        pending_staged_paths = {str(p.get("staged_path") or "") for p in pending}

        zip_files = sorted(
            [p for p in dl_dir.iterdir() if p.is_file() and p.suffix.lower() == ".zip"],
            key=lambda p: (p.stat().st_mtime, p.name.lower()),
        )

        newly_unzipped = 0
        for zp in zip_files:
            stat = zp.stat()
            sig = f"{zp.name}|{stat.st_size}|{stat.st_mtime_ns}"
            if sig in processed:
                continue

            extract_root: Path | None = None
            extracted_paths: list[Path] = []

            try:
                with zipfile.ZipFile(zp, "r") as zf:
                    members = sorted(zf.infolist(), key=lambda m: _natural_sort_key(m.filename))
                    video_members = [
                        info
                        for info in members
                        if not info.is_dir()
                        and Path(info.filename).name
                        and not info.filename.startswith("__MACOSX")
                        and Path(info.filename).suffix.lower() in SUPPORTED_VIDEO_EXTS
                    ]
                    if video_members:
                        extract_root = (self.staging_dir / f"{zp.stem}_{uuid.uuid4().hex[:6]}").resolve()
                        extract_root.mkdir(parents=True, exist_ok=True)
                    for info in video_members:
                        member_name = Path(info.filename).name
                        dest = (extract_root / member_name).resolve()
                        if dest.parent != extract_root:
                            continue
                        if dest.exists():
                            dest = (extract_root / f"{dest.stem}_{uuid.uuid4().hex[:4]}{dest.suffix}").resolve()

                        with zf.open(info, "r") as src_f, open(dest, "wb") as out_f:
                            shutil.copyfileobj(src_f, out_f)
                        extracted_paths.append(dest)
            except zipfile.BadZipFile:
                self._append_log(f"Pominięto uszkodzony plik ZIP: {zp.name}")
                continue

            processed[sig] = {
                "zip_name": zp.name,
                "extracted_count": len(extracted_paths),
                "processed_at": datetime.now().isoformat(timespec="seconds"),
            }

            if extracted_paths:
                for ep in extracted_paths:
                    sp = str(ep.resolve())
                    if sp in pending_staged_paths:
                        continue
                    pending.append(
                        {
                            "id": uuid.uuid4().hex[:10],
                            "filename": ep.name,
                            "staged_path": sp,
                            "source_zip": zp.name,
                            "size_bytes": ep.stat().st_size,
                        }
                    )
                    pending_staged_paths.add(sp)
                newly_unzipped += len(extracted_paths)
                self._append_log(
                    f"Rozpakowano {len(extracted_paths)} plików wideo z '{zp.name}' do folderu roboczego (oczekują na zgodę przeniesienia)."
                )
            else:
                self._append_log(f"Paczka '{zp.name}' nie zawiera plików wideo (.mp4/.mov/.webm).")

        self._save_state()
        state_out = self.get_state()
        state_out["newly_unzipped"] = newly_unzipped
        return state_out

    def approve_pending_move(self, now: datetime | None = None) -> dict[str, Any]:
        """
        Po wyraźnej zgodzie użytkownika przenosi rozpakowane klipy do docelowego folderu
        wideo i wyznacza dla nich najbliższe wolne terminy publikacji na YouTube na 18:00.
        """
        pending = list(self._state.get("pending_move") or [])
        if not pending:
            raise ValueError("Brak rozpakowanych klipów oczekujących na przeniesienie.")

        folder_cfg = self.get_folder_config()
        target_dir = Path(folder_cfg["target_video_dir"]).resolve()
        target_dir.mkdir(parents=True, exist_ok=True)

        clips = self._state.setdefault("clips", [])
        occupied_dates = self._collect_occupied_dates()
        moved_count = 0
        next_idx = len(clips) + 1

        for item in sorted(pending, key=lambda x: _natural_sort_key(str(x.get("filename") or ""))):
            src = Path(str(item.get("staged_path") or ""))
            if not src.is_file():
                continue

            dest = (target_dir / src.name).resolve()
            if dest.exists():
                dest = (target_dir / f"{src.stem}_{uuid.uuid4().hex[:4]}{src.suffix}").resolve()
            shutil.move(str(src), str(dest))

            # Usuń pusty podfolder roboczy po przeniesieniu plików
            try:
                if src.parent != self.staging_dir.resolve() and not any(src.parent.iterdir()):
                    src.parent.rmdir()
            except Exception:
                pass

            slot = compute_next_18_00_slot(occupied_dates, now=now)
            occupied_dates.add(slot.date())

            clips.append(
                {
                    "index": next_idx,
                    "clip_id": f"clip_{next_idx:02d}",
                    "filename": dest.name,
                    "file_path": str(dest),
                    "source_zip": str(item.get("source_zip") or ""),
                    "scheduled_date": slot.strftime("%Y-%m-%d"),
                    "scheduled_at": slot.strftime("%Y-%m-%d 18:00"),
                    "status": "Zaplanowano (Gotowy plik)",
                    "youtube_video_id": "",
                    "youtube_url": "",
                    "error": "",
                    "updated_at": datetime.now().isoformat(timespec="seconds"),
                }
            )
            next_idx += 1
            moved_count += 1

        self._state["pending_move"] = []
        self._save_state()
        self._append_log(
            f"Użytkownik udzielił zgody: przeniesiono {moved_count} klipów do '{target_dir}' i zaplanowano sloty na 18:00."
        )
        return self.get_state()

    def cancel_pending_move(self) -> dict[str, Any]:
        """Anuluje przeniesienie rozpakowanych plików bez dotykania docelowego folderu wideo."""
        pending = list(self._state.get("pending_move") or [])
        count = len(pending)
        self._state["pending_move"] = []
        self._save_state()
        self._append_log(f"Anulowano przenoszenie {count} plików (pliki pozostały poza docelowym folderem wideo).")
        return self.get_state()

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
