"""
Cel pliku:
    Kategorie i wbudowane polskie profile katalogowe głosów (`VOICE_CATALOG`, `_AVATAR_PALETTE`).

Format danych wejściowych:
    Brak.

Format danych wyjściowych:
    Stałe `VOICE_CATEGORIES`, `VOICE_CATALOG` oraz `_AVATAR_PALETTE`.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from typing import Any

VOICE_CATEGORIES: list[str] = [
    "Wszystkie",
    "Narracja",
    "Konwersacyjny",
    "Social Media",
    "Edukacja",
    "Dokument",
]

EDGE_NEURAL_VOICES: list[dict[str, Any]] = [
    {
        "id": "edge_marek",
        "edge_voice_id": "pl-PL-MarekNeural",
        "name": "Marek (Edge Neural — Naturalny)",
        "subtitle": "Studyjny, głęboki polski głos neuralny bez zacięć (Microsoft Edge TTS)",
        "category": "Narracja",
        "language": "pl",
        "avatar_color": "#f59e0b",
        "description": "Naturalny, czysty polski lektor neuralny idealny do dokumentów, fizyki i materiałów edukacyjnych.",
        "sample_text": "Cześć, jestem Marek. Mój głos działa całkowicie bez zacięć i idealnie nadaje się do profesjonalnych materiałów edukacyjnych.",
    },
    {
        "id": "edge_zofia",
        "edge_voice_id": "pl-PL-ZofiaNeural",
        "name": "Zofia (Edge Neural — Naturalny)",
        "subtitle": "Czysty, naturalny kobiecy głos neuralny (Microsoft Edge TTS)",
        "category": "Narracja",
        "language": "pl",
        "avatar_color": "#ec4899",
        "description": "Wyraźny, naturalny kobiecy głos neuralny o świetnej dykcji i płynnej intonacji.",
        "sample_text": "Cześć, jestem Zofia. Dzięki technologii neuralnej każde zdanie brzmi naturalnie, płynnie i wyraźnie.",
    },
]

VOICE_CATALOG: list[dict[str, Any]] = [
    {
        "id": "jacek",
        "name": "Jacek",
        "subtitle": "Głęboki głos lektorski",
        "category": "Narracja",
        "language": "pl",
        "avatar_color": "#F59E0B",
        "description": "Głęboki, spokojny, niski polski głos męski idealny do narracji i długich materiałów wideo.",
        "sample_text": "Cześć, jestem Jacek. Ten głos świetnie sprawdzi się w profesjonalnych narracjach i reportażach.",
    },
    {
        "id": "emil",
        "name": "Emil",
        "subtitle": "Spokojny narrator",
        "category": "Dokument",
        "language": "pl",
        "avatar_color": "#38BDF8",
        "description": "Wyważony, dokumentalny polski głos męski o wyraźnej dykcji i spokojnym tempie.",
        "sample_text": "Nazywam się Emil. Przygotuję dla Ciebie klarowną, spokojną narrację do filmów dokumentalnych.",
    },
    {
        "id": "daria",
        "name": "Daria",
        "subtitle": "Ciepły, zapraszający głos",
        "category": "Konwersacyjny",
        "language": "pl",
        "avatar_color": "#FB7185",
        "description": "Ciepły, naturalny polski głos żeński o przyjaznym i rozmownym brzmieniu.",
        "sample_text": "Cześć, tu Daria! Opowiem Twoją historię ciepłym i naturalnym głosem prosto do mikrofonu.",
    },
    {
        "id": "maja",
        "name": "Maja",
        "subtitle": "Dynamiczny styl Shorts",
        "category": "Social Media",
        "language": "pl",
        "avatar_color": "#A855F7",
        "description": "Energiczny, nowoczesny polski głos żeński stworzony pod Shorts, Reels i TikToka.",
        "sample_text": "Hej! Jestem Maja i nadam Twoim krótkim filmom tempo oraz energię, która przyciąga uwagę.",
    },
    {
        "id": "tomasz",
        "name": "Tomasz",
        "subtitle": "Klarowny lektor",
        "category": "Edukacja",
        "language": "pl",
        "avatar_color": "#10B981",
        "description": "Rzeczowy, bardzo wyraźny polski głos edukacyjny do kursów, prezentacji i poradników.",
        "sample_text": "Cześć, jestem Tomasz. Przeprowadzę Twoich widzów krok po kroku przez każdy slajd prezentacji.",
    },
    {
        "id": "karolina",
        "name": "Karolina",
        "subtitle": "Naturalny dialog",
        "category": "Konwersacyjny",
        "language": "pl",
        "avatar_color": "#F97316",
        "description": "Swobodny, naturalny polski głos konwersacyjny do podcastów, komentarzy i vlogów.",
        "sample_text": "Tu Karolina. Brzmię swobodnie i naturalnie, jakbyśmy rozmawiali przy jednej kawie.",
    },
    {
        "id": "piotr",
        "name": "Piotr",
        "subtitle": "Poważny lektor dokumentalny",
        "category": "Dokument",
        "language": "pl",
        "avatar_color": "#6366F1",
        "description": "Autorytatywny, poważny polski głos męski do analiz, historii i materiałów technicznych.",
        "sample_text": "Jestem Piotr. Mój głos doda Twoim analizom powagi, pewności siebie i studyjnej głębi.",
    },
    {
        "id": "anna",
        "name": "Anna",
        "subtitle": "Wyrazista narratorka",
        "category": "Narracja",
        "language": "pl",
        "avatar_color": "#14B8A6",
        "description": "Wyrazisty, czysty polski głos żeński do prezentacji biznesowych, szkoleń i esejów wideo.",
        "sample_text": "Nazywam się Anna. Zadbam o wyraźną intonację i profesjonalny charakter każdego slajdu.",
    },
]

_AVATAR_PALETTE = ["#F59E0B", "#38BDF8", "#FB7185", "#A855F7", "#10B981", "#F97316", "#6366F1", "#14B8A6"]
