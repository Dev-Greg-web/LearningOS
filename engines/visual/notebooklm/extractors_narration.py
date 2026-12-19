"""Cel pliku:
    Ekstrakcja i parsowanie narracji.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Callable
from engines.base import TTS_POLONIZATION_RULES


class ExtractorsNarrationMixin:
    async def _request_narration_json(
        self,
        page: Any,
        slide_count: int,
        slide_titles: list[str] | None = None,
        log_cb: Callable[[str], None] | None = None,
    ) -> list[dict[str, Any]]:
        """Wysyła prompt o N slajdów, czeka na NOWĄ odpowiedź (3s stabilności) i parsuje JSON bez cytowań."""
        chat_input = page.locator(
            "textarea[placeholder*='Ask a question or create something' i], "
            "textarea[placeholder*='Ask a question' i], "
            "textarea[placeholder*='Ask' i], "
            "textarea[placeholder*='Zapytaj' i], "
            "textarea"
        ).last
        if await chat_input.count() == 0:
            if log_cb:
                log_cb("[NotebookLM] Brak pola czatu w notatniku — używam tekstu wyciągniętego z PDF.")
            return []

        titles_list = slide_titles or [f"Slajd {i}" for i in range(1, slide_count + 1)]
        lista_tytulow = "; ".join(f"{i}. {t}" for i, t in enumerate(titles_list[:slide_count], start=1))
        prompt = (
            f"Na podstawie pobranej prezentacji (dokładnie {slide_count} slajdów: {lista_tytulow}) "
            "wygeneruj czysty JSON bez markdowna i bez przypisów: "
            '{"slides": [{"index": 1, "title": "...", '
            '"subtitle_text": "Oryginalna, poprawna pisownia do napisów na ekranie (2-3 zdania po polsku)", '
            '"tts_text": "Wersja fonetyczna pod polskiego lektora (wszystkie liczby, daty, skróty i obce nazwy zapisane słownie/fonetycznie)"}]}. '
            f"Tablica MUSI mieć dokładnie {slide_count} elementów.\n"
            f"{TTS_POLONIZATION_RULES}"
        )

        msg_locator = page.locator(".message-content, [data-testid*='response'], article")
        prev_count = await msg_locator.count()

        await chat_input.fill(prompt)
        await chat_input.press("Enter")

        # Czekaj do 60s na NOWĄ odpowiedź (count > prev_count) oraz 3s stabilnego tekstu (koniec streamingu)
        deadline = time.monotonic() + 60.0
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

        if not raw_reply:
            if log_cb:
                log_cb(
                    f"[NotebookLM] Czat nie wygenerował nowej odpowiedzi w ciągu 60s (prev_count={prev_count}) "
                    "— używam realnego tekstu stron z PDF."
                )
            return []

        start_idx = raw_reply.find("{")
        end_idx = raw_reply.rfind("}")
        candidate = raw_reply[start_idx : end_idx + 1] if (start_idx != -1 and end_idx > start_idx) else raw_reply
        parsed = self.parse_narration_json(candidate, slide_count)

        if log_cb:
            log_cb(f"[NotebookLM] Sparsowano narrację JSON dla {len(parsed)}/{slide_count} slajdów.")
            if len(parsed) != slide_count:
                snippet = re.sub(r"\s+", " ", raw_reply)[:220]
                log_cb(
                    f"[NotebookLM] Niepełny/błędny JSON z czatu ({len(parsed)}/{slide_count}) — "
                    f"fragment odpowiedzi: '{snippet}'. Brakujące slajdy uzupełniam tekstem z PDF."
                )
        return parsed

    @staticmethod
    def parse_narration_json(raw_text: str, expected_count: int) -> list[dict[str, Any]]:
        """Czyści odpowiedź NotebookLM z markdowna i przypisów cytowań, a następnie parsuje JSON narracji."""
        cleaned = re.sub(r"```(?:json)?|```", "", raw_text or "", flags=re.IGNORECASE).strip()
        # Usuń znaczniki cytowań w nawiasach [1], [1, 2] oraz luźne cyfry przypisów przed '"' lub po '"'/'}'
        cleaned = re.sub(r" ?\[\s*\d+(?:\s*,\s*\d+)*\s*\]", "", cleaned)
        cleaned = re.sub(r'(?<=[.!?])\s*\d+(?:\s*,\s*\d+)*(?=\s*")', "", cleaned)
        cleaned = re.sub(r'(?<=["}])\s*\d+(?:\s*,\s*\d+)*(?=\s*[,}\]])', "", cleaned)

        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            return []
        try:
            payload = json.loads(match.group(0))
            slides = payload.get("slides", [])
            if isinstance(slides, list):
                return slides[:expected_count]
        except Exception:
            return []
        return []
