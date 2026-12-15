"""
Cel pliku:
    Skanowanie paczek `.zip` Canva Bulk Create, auto-unzip do stagingu, zatwierdzanie przenosin i slotowanie 18:00.

Format danych wejściowych:
    Konfiguracja folderów pobierania i docelowego katalogu klipów wideo.

Format danych wyjściowych:
    Rozpakowane klipy z przypisanymi datami publikacji o 18:00 i stan `pending_move`.

Klucze używane z `config.json`:
    `learning_os.canva_bulk.*`.
"""

from __future__ import annotations

import re
import shutil
import uuid
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

from engines.learning_os.canva_bulk.constants import (
    SUPPORTED_VIDEO_EXTS,
    _natural_sort_key,
    compute_next_18_00_slot,
)


class CanvaBulkZipMixin:
    """Obsługa skanowania `.zip`, rozpakowywania i przenoszenia klipów Canva."""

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
