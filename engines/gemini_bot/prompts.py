"""
Cel pliku:
    Szablon głównego promptu Gemini Web Bot (`MASTER_PROMPT_TEMPLATE`) i stałe ścieżek profilu.

Format danych wejściowych:
    Zasady polonizacji `TTS_POLONIZATION_RULES` z `engines.base`.

Format danych wyjściowych:
    Stała tekstowa `MASTER_PROMPT_TEMPLATE` dla generatora scenariuszy JSON.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from engines.base import TTS_POLONIZATION_RULES

class GeminiPromptsMixin:
    """Dostarcza szablon promptu scenariusza batch.json."""

    MASTER_PROMPT_TEMPLATE = (
        "Jesteś reżyserem i scenarzystą wideo. Wygeneruj wyłącznie czysty kod JSON "
        "(bez żadnego tekstu przed ani po) dla poniższej listy tematów.\n"
        "Dla KAŻDEGO tematu zwróć jeden obiekt scenariusza w tablicy `scenarios` o dokładnej strukturze:\n"
        "{\n"
        '  "scenarios": [\n'
        "    {\n"
        '      "project_title": "Tytuł filmu odpowiadający tematowi",\n'
        '      "language": "pl",\n'
        '      "slides": [\n'
        "        {\n"
        '          "id": "slide_01",\n'
        '          "template": "stat | bullets | quote",\n'
        '          "title": "Mocny nagłówek slajdu",\n'
        '          "stat_value": "np. 78%",\n'
        '          "stat_label": "Jedno zdanie wyjaśnienia dla stat",\n'
        '          "bullets": ["Punkt 1", "Punkt 2", "Punkt 3"],\n'
        '          "quote": "Krótki cytat dla template=quote",\n'
        '          "author": "Autor cytatu",\n'
        '          "accent_color": "#F59E0B",\n'
        '          "subtitle_text": "Oryginalna pisownia na ekran, np. W 1902 roku S. W. Erdnase opisał Riffle Shuffle.",\n'
        '          "tts_text": "Wersja fonetyczna pod lektora, np. W tysiąc dziewięćset drugim roku Es Wu Erdnejz opisał rifl szafl.",\n'
        '          "flux_prompt": "Detailed cinematic English image prompt for Flux"\n'
        "        }\n"
        "      ]\n"
        "    }\n"
        "  ]\n"
        "}\n"
        "Każdy scenariusz powinien mieć 3-5 slajdów (mieszaj szablony stat, bullets, quote).\n"
        f"{TTS_POLONIZATION_RULES}\n"
        "Oto lista tematów (1 obiekt na każdy temat):\n"
    )
