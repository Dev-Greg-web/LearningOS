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
