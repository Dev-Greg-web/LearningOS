"""Cel pliku:
    Katalog stylow wizualnych NotebookLM.

Format danych wejściowych:
    Dane sesji i konfiguracji NotebookLM.

Format danych wyjściowych:
    Wyniki operacji NotebookLM.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

VISUAL_STYLES = [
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
]
