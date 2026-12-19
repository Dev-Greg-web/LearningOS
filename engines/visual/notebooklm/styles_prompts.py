"""Cel pliku:
    Prompty i składanie opisów stylów NotebookLM.

Format danych wejściowych:
    Identyfikator stylu i brief.

Format danych wyjściowych:
    Tekst promptu.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from engines.base import TTS_POLONIZATION_RULES


class StylesPromptsMixin:
    NARRATION_PROMPT = (
        "Wygeneruj wyłącznie czysty JSON (bez żadnego tekstu przed ani po, bez markdownu) "
        'w formacie: {"slides": [{"index": 1, "title": "Tytuł", '
        '"subtitle_text": "W 1902 roku S. W. Erdnase opisał Riffle Shuffle.", '
        '"tts_text": "W tysiąc dziewięćset drugim roku Es Wu Erdnejz opisał rifl szafl."}]}. '
        "Przygotuj po jednym obiekcie na każdy slajd wygenerowanego Slide Deck.\n"
        f"{TTS_POLONIZATION_RULES}"
    )

    BRIEF_EXTRACT_PROMPT = (
        "Wyciągnij najważniejsze informacje, konkretne liczby, kluczowe zasady i wnioski z tych źródeł, "
        "układając je w gotowy plan prezentacji (6-10 slajdów). Dla każdego slajdu podaj: "
        "Tytuł slajdu, 2-3 zwięzłe punkty kluczowe oraz propozycję elementu wizualnego "
        "(wykres, schemat, porównanie). Pisz konkretnie po polsku, bez lania wody."
    )

    @classmethod
    def get_style_prompt(cls, style_id: str | None) -> str:
        """Zwraca opisową instrukcję wizualną dla wybranego stylu (lub domyślnego)."""
        clean_id = (style_id or "").strip()
        style = next((s for s in cls.NLM_SLIDE_STYLES if s["id"] == clean_id), cls.NLM_SLIDE_STYLES[0])
        return style["prompt_instruction"]

    @classmethod
    def compose_slide_deck_prompt(cls, style_id: str | None, brief_text: str = "") -> str:
        """Łączy instrukcję wizualną wybranego stylu z treścią briefu do pola Customize Slide Deck."""
        parts = [cls.get_style_prompt(style_id)]
        clean_brief = (brief_text or "").strip()
        if clean_brief:
            parts.append("Plan treści i kluczowe informacje do zawarcia na slajdach:\n" + clean_brief)
        parts.append("Język prezentacji: polski. Zachowaj spójność wizualną, czytelne wykresy i zwięzłe punkty na każdym slajdzie.")
        return "\n\n".join(parts)
