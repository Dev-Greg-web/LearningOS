"""Cel pliku:
    Oczekiwanie na prezentację w Studio NotebookLM.

Format danych wejściowych:
    Strona Playwright i funkcja logowania.

Format danych wyjściowych:
    Zakończenie po wykryciu gotowej prezentacji.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import time
from typing import Any, Callable


async def wait_for_slide_deck(engine: Any, page: Any, log_cb: Callable[[str], None] | None = None) -> None:
    max_wait_sec = 900
    if log_cb:
        log_cb(f"[NotebookLM] Oczekiwanie na wygenerowanie prezentacji w panelu Studio (limit {max_wait_sec}s / 15 min)...")

    started_wait = time.monotonic()
    next_log_sec = 20

    while True:
        elapsed = int(time.monotonic() - started_wait)
        studio_state = await engine._inspect_studio_slide_state(page)
        is_generating = bool(studio_state.get("is_generating"))
        slide_cnt = int(studio_state.get("visible_slide_count", 0))
        ready_coords = studio_state.get("ready_artifact_coords")

        if not is_generating:
            if slide_cnt >= 2:
                if log_cb:
                    log_cb("[NotebookLM] Slide Deck gotowy — przechodzę do eksportu slajdów PNG...")
                break
            if elapsed >= 5 and ready_coords:
                opened = await engine._open_ready_artifact_and_verify(page, ready_coords, log_cb)
                if opened:
                    if log_cb:
                        log_cb("[NotebookLM] Slide Deck gotowy — przechodzę do eksportu slajdów PNG...")
                    break

        if elapsed >= max_wait_sec:
            raise TimeoutError(f"Przekroczono limit {max_wait_sec}s oczekiwania na wygenerowanie Slide Decku w NotebookLM.")

        if elapsed >= next_log_sec:
            if log_cb:
                log_cb(f"[NotebookLM] Generowanie Slide Decku w toku... ({elapsed}s / 900s)")
            next_log_sec += 20

        await page.wait_for_timeout(5000)
