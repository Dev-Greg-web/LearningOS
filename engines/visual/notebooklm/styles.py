"""
Cel pliku:
    Katalog 26 stylów wizualnych NotebookLM, promptów narracyjnych oraz helpera `compose_slide_deck_prompt()`.

Format danych wejściowych:
    Identyfikator stylu `style_id`, temat i opcjonalna esencja AI Brief.

Format danych wyjściowych:
    Pełny opis stylu wizualnego i skomponowany prompt dla Slide Deck.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from typing import Any

from engines.base import TTS_POLONIZATION_RULES


class NotebookLMStylesMixin:
    """Definicje 26 stylów wizualnych i promptów NotebookLM."""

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

    NLM_SLIDE_STYLES: list[dict[str, str]] = [
        {
            "id": "casino_emerald_gold",
            "name": "Kasyno / Emerald & Gold",
            "short_desc": "Ciemna zieleń #0D2B1D, złote akcenty #D4AF37, styl premium",
            "prompt_instruction": (
                "Styl wizualny: Kasyno / Emerald & Gold — luksusowe ciemnoszmaragdowe tło (#0D2B1D), "
                "złote akcenty i cienkie linie obramowań (#D4AF37), elegancka typografia szeryfowa nagłówków "
                "w połączeniu z czytelną bezszeryfową treścią, wysokokontrastowe karty KPI i złote ikony."
            ),
        },
        {
            "id": "cyber_tech_neon",
            "name": "Cyber Tech / Neon Dark",
            "short_desc": "Czerń #0A0E17, elektryczny cyjan i fiolet, diagramy HUD",
            "prompt_instruction": (
                "Styl wizualny: Cyber Tech / Neon Dark — głębokie ciemne tło (#0A0E17), "
                "świecące akcenty cyjanu (#22D3EE) i neonowego fioletu (#A855F7), "
                "futurystyczne diagramy HUD, siatki technologiczne i nowoczesna typografia geometryczna."
            ),
        },
        {
            "id": "minimalist_apple",
            "name": "Minimalist Apple / Clean White",
            "short_desc": "Jasne tło #F8FAFC, bezszeryfowa typografia, duże liczby",
            "prompt_instruction": (
                "Styl wizualny: Minimalist Apple / Clean White — bardzo czyste jasne tło (#F8FAFC), "
                "dużo oddechu (whitespace), precyzyjna bezszeryfowa typografia w ciemnym graficie (#0F172A), "
                "wielkie wyróżnione liczby statystyk i subtelne pastelowe karty porównawcze."
            ),
        },
        {
            "id": "financial_times",
            "name": "Financial Times / Editorial",
            "short_desc": "Kremowy papier #FFF1E5, granat i bordo, wykresy ekonomiczne",
            "prompt_instruction": (
                "Styl wizualny: Financial Times / Editorial — ciepłe tło kremowego papieru (#FFF1E5), "
                "szeryfowe redakcyjne nagłówki w głębokim granacie (#1E293B), akcenty bordo (#990F3D), "
                "przejrzyste wykresy liniowe i słupkowe jak w prasie ekonomicznej."
            ),
        },
        {
            "id": "blueprint_engineering",
            "name": "Blueprint / Engineering",
            "short_desc": "Techniczny granat #0F2942, białe linie siatki i schematy",
            "prompt_instruction": (
                "Styl wizualny: Blueprint / Engineering — tło inżynieryjnego granatu (#0F2942) z delikatną "
                "białą siatką milimetrową, białe i błękitne rysunki techniczne, schematy blokowe i architektury "
                "systemów z wyraźnymi strzałkami przepływu oraz techniczną typografią."
            ),
        },
        {
            "id": "executive_corporate",
            "name": "Executive Corporate / Navy",
            "short_desc": "Biznesowy granat, stalowy błękit, nowoczesne infografiki KPI",
            "prompt_instruction": (
                "Styl wizualny: Executive Corporate / Navy — elegancki ciemny granat (#0F172A / #1E3A5F), "
                "stalowy błękit (#38BDF8) i biel, nowoczesne infografiki zarządcze KPI, tabele porównawcze "
                "i uporządkowane układy dwukolumnowe dla prezentacji biznesowych."
            ),
        },
        {
            "id": "youtube_noir",
            "name": "YouTube Documentary / Noir",
            "short_desc": "Kinowy wysoki kontrast, czerwień i biel, mocne nagłówki",
            "prompt_instruction": (
                "Styl wizualny: YouTube Documentary / Noir — bardzo wysoki kontrast ciemnego tła (#09090B), "
                "kinowa kompozycja kadrów, mocne białe nagłówki bezszeryfowe i wyraziste czerwone akcenty (#EF4444) "
                "podkreślające kluczowe fakty, liczby i zwroty akcji."
            ),
        },
        {
            "id": "warm_academic",
            "name": "Warm Academic / Notion",
            "short_desc": "Ciepły beż, grafitowy tekst, ramki i porównania",
            "prompt_instruction": (
                "Styl wizualny: Warm Academic / Notion — ciepłe beżowo-piaskowe tło (#F7F5F0), "
                "czytelny grafitowy tekst (#2F2F2F), przejrzyste ramki callout, ikony edukacyjne "
                "oraz czytelne tabele i zestawienia ułatwiające zapamiętywanie."
            ),
        },
        {
            "id": "vibrant_startup",
            "name": "Vibrant Startup / SaaS",
            "short_desc": "Gradienty indygo-pomarańcz, karty bento i ikony",
            "prompt_instruction": (
                "Styl wizualny: Vibrant Startup / SaaS — nowoczesne miękkie gradienty indygo (#4F46E5) "
                "i energetycznego pomarańczu (#F97316), zaokrąglone karty w układzie bento grid, "
                "wyraziste ikony produktowe i dynamiczna typografia."
            ),
        },
        {
            "id": "dark_obsidian",
            "name": "Dark Obsidian / Monochrome",
            "short_desc": "Matowy antracyt #121212, srebro i biel, czytelne wykresy",
            "prompt_instruction": (
                "Styl wizualny: Dark Obsidian / Monochrome — matowe antracytowe tło (#121212), "
                "monochromatyczna paleta srebra (#CBD5E1), szarości i czystej bieli (#FFFFFF), "
                "ultra-czytelne minimalistyczne wykresy i duża hierarchia typografii."
            ),
        },
        {
            "id": "nlm_kawaii",
            "name": "Kawaii",
            "short_desc": "Urocze ilustracje chibi, gruby obrys i pastele",
            "prompt_instruction": (
                "Styl wizualny: Kawaii (NotebookLM) — czyste białe i kremowe tło (#FFFDF9), urocze ilustracje "
                "w stylu chibi z grubym ciemnym konturem, słodkie postacie z oczkami, miękkie pastele "
                "(mięta #A7F3D0, pastelowy róż #FBCFE8, lawenda #DDD6FE, żółte gwiazdki i chmurki), "
                "przyjazna zaokrąglona typografia i spójne naklejki ilustracyjne na każdym slajdzie."
            ),
        },
        {
            "id": "nlm_clay",
            "name": "Clay",
            "short_desc": "Plastelinowe modele 3D i ciepłe światło studyjne",
            "prompt_instruction": (
                "Styl wizualny: Clay / Claymation (NotebookLM) — ręcznie lepione trójwymiarowe obiekty z matowej "
                "gliny i plasteliny w nasyconych barwach (koralowa czerwień, kobalt, kremowa biel), ciepłe "
                "piaskowe tło studyjne (#C8B59B), miękkie boczne oświetlenie dające realistyczne miękkie cienie "
                "oraz gładka, dotykowa faktura modeli 3D w każdej scenie."
            ),
        },
        {
            "id": "nlm_sketch_note",
            "name": "Sketch Note",
            "short_desc": "Odręczne czarne szkice tuszem na białym papierze",
            "prompt_instruction": (
                "Styl wizualny: Sketch Note (NotebookLM) — śnieżnobiały papier (#FFFFFF), dynamiczne "
                "odręczne rysunki czarnym cienkopisem/tuszem (#111827), ekspresyjne strzałki przepływu, "
                "dymki, linie ruchu, ramki sketchnotingowe i czytelne odręczne etykiety pojęć."
            ),
        },
        {
            "id": "nlm_anime",
            "name": "Anime",
            "short_desc": "Dynamiczne kadry anime, speedlines i cel-shading",
            "prompt_instruction": (
                "Styl wizualny: Anime (NotebookLM) — wysokokontrastowy styl japońskiej animacji i mecha, "
                "dynamiczne linie prędkości (speedlines), wyrazisty cel-shading, nasycony błękit (#2563EB), "
                "pomarańcz (#F97316) i świetlisty cyjan (#38BDF8), dramatyczna perspektywa i kinowa energia."
            ),
        },
        {
            "id": "nlm_editorial",
            "name": "Editorial",
            "short_desc": "Ilustracja prasowa piórkiem i lekką akwarelą",
            "prompt_instruction": (
                "Styl wizualny: Editorial (NotebookLM) — wyrafinowana ilustracja publicystyczna jak z "
                "tygodnika opinii, delikatna kreska piórkiem na ciepłym papierze (#FAF6F0), lawowanie "
                "akwarelowym błękitem nieba i pastelową czerwienią/żółcią, elegancka szeryfowa typografia."
            ),
        },
        {
            "id": "nlm_instructional",
            "name": "Instructional",
            "short_desc": "Czytelne kadry krok po kroku w czarnych ramkach",
            "prompt_instruction": (
                "Styl wizualny: Instructional (NotebookLM) — klarowne panele porównawcze i sekwencje "
                "krok po kroku zamknięte w wyraźnych czarnych ramkach na neutralnym jasnym tle (#F1F5F9), "
                "czytelne ilustracje wektorowe z błękitnym niebem, ikonami procesu i prostymi strzałkami."
            ),
        },
        {
            "id": "nlm_bento_grid",
            "name": "Bento Grid",
            "short_desc": "Modułowe matowe kafelki 3D z niebieskimi ikonami",
            "prompt_instruction": (
                "Styl wizualny: Bento Grid (NotebookLM) — nowoczesna kompozycja modułowych zaokrąglonych "
                "kart bento na jasnoszarym tle (#E2E8F0), półprzezroczyste matowe kafelki z miękkim "
                "cieniem 3D, czyste ikony wektorowe w intensywnym błękicie (#2563EB) i geometryczna siatka."
            ),
        },
        {
            "id": "nlm_bricks",
            "name": "Bricks",
            "short_desc": "Konstrukcje z kolorowych klocków na białym tle",
            "prompt_instruction": (
                "Styl wizualny: Bricks (NotebookLM) — fotorealistyczne modele zbudowane z błyszczących "
                "klocków konstrukcyjnych (czerwony, żółty, niebieski, biały) na czystym studyjnym białym "
                "tle (#F8FAFC), wyraźne wypustki i modułowa budowa obiektów z miękkim cieniem."
            ),
        },
        {
            "id": "nlm_scientific",
            "name": "Scientific",
            "short_desc": "Precyzyjne schematy przekrojowe na czystej bieli",
            "prompt_instruction": (
                "Styl wizualny: Scientific (NotebookLM) — precyzyjna ilustracja naukowa i przekrój "
                "techniczny na sterylnym białym tle (#FFFFFF), cienkie czarne linie techniczne, "
                "oznaczone detale wewnętrzne w barwach stali, miedzi i błękitu oraz klarowne etykiety."
            ),
        },
        {
            "id": "nlm_professional",
            "name": "Professional",
            "short_desc": "Ciepły krem #F5F0E1 i eleganckie formy biznesowe",
            "prompt_instruction": (
                "Styl wizualny: Professional (NotebookLM) — spokojne tło w kolorze ciepłej kości słoniowej "
                "(#F5F0E1), stonowane półprzezroczyste figury w granacie (#334155) i koralu (#E07A5F), "
                "dużo czystej przestrzeni oraz nowoczesna, wyważona typografia prezentacji zarządczej."
            ),
        },
        {
            "id": "nlm_classic",
            "name": "Classic",
            "short_desc": "Klasyczna biel #FFFFFF, granat i typografia szeryfowa",
            "prompt_instruction": (
                "Styl wizualny: Classic (NotebookLM) — ponadczasowa elegancka prezentacja na czystym białym "
                "tle (#FFFFFF), głębokie akcenty granatu (#1E3A8A) i grafitu (#1F2937), klasyczne nagłówki "
                "szeryfowe, symetryczne wykresy słupkowe i uporządkowana hierarchia informacji."
            ),
        },
        {
            "id": "nlm_whiteboard",
            "name": "Whiteboard",
            "short_desc": "Tablica suchościeralna i rysunki kolorowymi markerami",
            "prompt_instruction": (
                "Styl wizualny: Whiteboard (NotebookLM) — powierzchnia gładkiej białej tablicy (#F8FAFC) "
                "z delikatnym obramowaniem, odręczne schematy i mapy myśli rysowane kolorowymi markerami "
                "(czarny, kobaltowy niebieski, czerwony, zielony), ręczne podkreślenia i chmurki pojęć."
            ),
        },
        {
            "id": "nlm_watercolor",
            "name": "Watercolor",
            "short_desc": "Miękkie akwarele i faktura bawełnianego papieru",
            "prompt_instruction": (
                "Styl wizualny: Watercolor (NotebookLM) — subtelne malarstwo akwarelowe na fakturowanym "
                "papierze bawełnianym (#FCF9F2), miękko przenikające się plamy błękitu pruskiego, szałwii "
                "i ciepłej ochry, organiczne przejścia tonalne i lekka artystyczna kompozycja scen."
            ),
        },
        {
            "id": "nlm_retro_print",
            "name": "Retro Print",
            "short_desc": "Druk risograph vintage, raster i ciepły pomarańcz",
            "prompt_instruction": (
                "Styl wizualny: Retro Print (NotebookLM) — plakatowy druk vintage i risograph lat 70. "
                "na postarzanym kremowym papierze (#F4ECD8), widoczna faktura rastra halftone, "
                "paleta palonego pomarańczu (#EA580C), morskiego turkusu (#0D9488) i grafitowej czerni."
            ),
        },
        {
            "id": "nlm_heritage",
            "name": "Heritage",
            "short_desc": "Archiwalny pergamin #EFE6D5, sepia i staloryt",
            "prompt_instruction": (
                "Styl wizualny: Heritage (NotebookLM) — styl historyczno-archiwalny na ciepłym pergaminie "
                "(#EFE6D5), klasyczne ilustracje w technice grawerunku/stalorytu w odcieniach sepii "
                "i ciemnego brązu (#4A3520), finezyjne ramki kartograficzne i szeryfowa typografia."
            ),
        },
        {
            "id": "nlm_paper_craft",
            "name": "Paper-craft",
            "short_desc": "Warstwowa wycinanka z papieru z cieniami głębi 3D",
            "prompt_instruction": (
                "Styl wizualny: Paper-craft (NotebookLM) — wielowarstwowa wycinanka z fakturowanego "
                "kartonu (papercut diorama), nakładające się warstwy w barwach terakoty (#E07A5F), "
                "szałwii (#81B29A), kremu (#F4F1DE) i złota, z wyraźnym realistycznym cieniem pod każdą warstwą."
            ),
        },
    ]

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
