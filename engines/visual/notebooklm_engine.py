"""
Cel pliku:
    Silnik wizualny automatyzujący Google NotebookLM przez Playwright z trwałym
    profilem przeglądarki (`./chrome_nlm_profile`), generujący prezentację
    (Studio -> Slide Deck -> eksport PNG), pobierający czysty JSON z narracją
    z czatu notatnika oraz pilnujący dziennych limitów użycia NLM.

Format danych wejściowych:
    - `source` (`str`): adres URL otwartego notatnika NotebookLM (np. `https://notebooklm.google.com/notebook/...`).
    - `output_dir` (`Path`): katalog roboczy dla wyeksportowanych slajdów PNG.
    - `aspect_ratio` (`"16:9" | "9:16"`): docelowe proporcje klatek.

Format danych wyjściowych:
    - `list[VisualAsset]`: obrazy PNG slajdów z dopasowaną narracją z odpowiedzi JSON.

Klucze używane z `config.json`:
    - `visual.notebooklm.profile_dir`
    - `visual.notebooklm.daily_limit`
    - `visual.notebooklm.usage_file`
    - `visual.notebooklm.headless`
    - `visual.notebooklm.timeout_ms`
"""

from __future__ import annotations

import json
import re
import time
from datetime import date
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlsplit

from playwright.async_api import async_playwright

from engines.base import BaseVisualEngine, TTS_POLONIZATION_RULES, VisualAsset, resolve_dimensions
from engines.gemini_web_bot import CHROME_PROFILE_LOCK, launch_visible_chrome, live_preview_stream


async def close_open_dropdowns(page: Any, log_cb: Callable[[str], None] | None = None) -> None:
    """Zamyka otwarte listy Angular CDK (`mat-select` / `.cdk-overlay-transparent-backdrop`), zanim zostaną kliknięte kolejne przyciski."""
    backdrop = page.locator(".cdk-overlay-transparent-backdrop.cdk-overlay-backdrop-showing")
    try:
        if await backdrop.count() == 0 or not await backdrop.first.is_visible():
            return
    except Exception:
        return

    try:
        await page.keyboard.press("Escape")
        await backdrop.first.wait_for(state="hidden", timeout=1500)
        return
    except Exception:
        pass

    try:
        header = page.locator(
            "mat-dialog-container h1, mat-dialog-container h2, [role='dialog'] h1, [role='dialog'] h2"
        ).last
        if await header.count() > 0 and await header.is_visible():
            await header.click(force=True)
        else:
            dialog_box = await page.locator("mat-dialog-container, [role='dialog']").last.bounding_box()
            if dialog_box:
                await page.mouse.click(dialog_box["x"] + 24, dialog_box["y"] + 20)
        await backdrop.first.wait_for(state="hidden", timeout=1500)
    except Exception:
        if log_cb:
            log_cb("[NotebookLM] Ostrzeżenie: nakładka `.cdk-overlay-transparent-backdrop` nadal widoczna po próbie zamknięcia.")


class NotebookLMVisualEngine(BaseVisualEngine):
    """Automatyzuje NotebookLM (Studio -> Slide Deck + narracja JSON) przez Playwright."""

    engine_id = "notebooklm"
    display_name = "NotebookLM (@Gemini Notebook Auto)"
    description = "Otwiera URL notatnika w trwałym profilu Chrome, generuje Slide Deck w Studio i pobiera narrację JSON."
    input_type = "url"
    supports_status_check = True
    ui_fields = [
        {
            "name": "notebook_url",
            "label": "Adres URL notatnika NotebookLM",
            "type": "url",
            "placeholder": "https://notebooklm.google.com/notebook/...",
        }
    ]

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

    def _nlm_cfg(self) -> dict[str, Any]:
        return self.config.get("visual", {}).get("notebooklm", {})

    def _usage_file_path(self) -> Path:
        raw = self._nlm_cfg().get("usage_file", "temp/nlm_usage.json")
        path = Path(raw)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[2] / path
        return path

    def _profile_dir_path(self) -> Path:
        raw = self._nlm_cfg().get("profile_dir", "./chrome_nlm_profile")
        path = Path(raw)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[2] / path
        return path

    def _read_daily_usage(self) -> tuple[int, int]:
        limit = int(self._nlm_cfg().get("daily_limit", 20))
        usage_path = self._usage_file_path()
        today_str = date.today().isoformat()
        if not usage_path.exists():
            return 0, limit
        try:
            data = json.loads(usage_path.read_text(encoding="utf-8"))
            if data.get("date") != today_str:
                return 0, limit
            return int(data.get("count", 0)), limit
        except Exception:
            return 0, limit

    def _increment_daily_usage(self) -> tuple[int, int]:
        used, limit = self._read_daily_usage()
        new_count = used + 1
        usage_path = self._usage_file_path()
        usage_path.parent.mkdir(parents=True, exist_ok=True)
        usage_path.write_text(
            json.dumps({"date": date.today().isoformat(), "count": new_count}, indent=2),
            encoding="utf-8",
        )
        return new_count, limit

    async def check_status(self) -> dict[str, Any]:
        """Sprawdza dzienny limit zapytań NotebookLM."""
        used, limit = self._read_daily_usage()
        remaining = max(0, limit - used)
        if remaining <= 0:
            return {
                "online": False,
                "label": f"Limit dzienny wyczerpany ({used}/{limit})",
                "details": {"used": used, "limit": limit},
            }
        return {
            "online": True,
            "label": f"Limit dzienny: {used}/{limit}",
            "details": {"used": used, "limit": limit, "remaining": remaining},
        }

    async def list_user_notebooks(self) -> list[dict[str, str]]:
        """Otwiera NotebookLM w Edge na profilu bota i pobiera listę istniejących notatników użytkownika."""
        profile_dir = self._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    await page.goto("https://notebooklm.google.com/", wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(3000)
                    if "accounts.google.com" in page.url.lower():
                        raise RuntimeError(
                            "Brak aktywnej sesji Google w NotebookLM. Kliknij 'Otwórz okno logowania Google' i zaloguj się."
                        )

                    # Przełącz na zakładkę "My notebooks" / "Moje notatniki", aby odfiltrować Featured/publiczne
                    my_notebooks_tab = page.locator(
                        'button:has-text("My notebooks"), '
                        '[role="tab"]:has-text("My notebooks"), '
                        'button:has-text("Moje notatniki"), '
                        '[role="tab"]:has-text("Moje notatniki")'
                    ).first
                    try:
                        if await my_notebooks_tab.count() > 0 and await my_notebooks_tab.is_visible():
                            await my_notebooks_tab.click()
                            await page.wait_for_timeout(1500)
                    except Exception:
                        pass

                    try:
                        await page.wait_for_selector(
                            'a[href*="/notebook/"], mat-card, .project-button, [role="listitem"]',
                            timeout=12000,
                        )
                    except Exception:
                        pass
                    await page.wait_for_timeout(1500)

                    raw_items: list[dict[str, str]] = await page.evaluate(
                        """() => {
                            const skip = [
                                'create new', 'utwórz nowy', 'new notebook', 'nowy notatnik',
                                'welcome', 'settings', 'ustawienia', 'help', 'pomoc',
                                'my notebooks', 'moje notatniki', 'featured', 'all', 'wszystkie',
                                'share', 'udostępnij', 'more_vert', 'delete', 'edit', 'public', 'lock', 'star'
                            ];
                            const zeroSourcesRe = /\\b0\\s+(source|sources|źródeł|źródła)\\b/i;
                            const sourceRe = /^\\d+\\s+(source|sources|źródł|źródeł|źródło)/i;
                            const dateRe = /^(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|sty|lut|mar|kwi|maj|cze|lip|sie|wrz|paź|lis|gru)\\b|\\d{1,2}\\s+(sty|lut|mar|kwi|maj|cze|lip|sie|wrz|paź|lis|gru|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)|\\d{4}-\\d{2}-\\d{2}|\\d{1,2}[./]\\d{1,2}[./]\\d{2,4}/i;
                            const urlRe = /^https?:\\/\\//i;
                            const hasLetterOrDigit = /[\\p{L}\\p{N}]/u;

                            function cleanLines(rawText) {
                                if (!rawText) return [];
                                return rawText
                                    .split('\\n')
                                    .map(s => s.trim())
                                    .filter(line => {
                                        if (!line || line.length > 160) return false;
                                        if (!hasLetterOrDigit.test(line)) return false;
                                        if (urlRe.test(line)) return false;
                                        if (sourceRe.test(line)) return false;
                                        if (dateRe.test(line)) return false;
                                        const lower = line.toLowerCase();
                                        if (skip.some(k => lower === k || lower.startsWith(k + ' '))) return false;
                                        return true;
                                    });
                            }

                            const out = [];
                            const seenUrls = new Set();

                            const anchors = Array.from(document.querySelectorAll('a[href*="/notebook/"]'));
                            for (const link of anchors) {
                                const href = (link.href || '').trim();
                                if (!href || seenUrls.has(href)) continue;
                                seenUrls.add(href);

                                const card = link.closest('project-button, mat-card, [role="listitem"], [class*="project"], [class*="notebook"], [class*="card"]') || link.parentElement;
                                const cardText = card ? (card.innerText || '') : (link.innerText || '');
                                if (zeroSourcesRe.test(cardText)) continue;

                                let title = '';
                                // a) Sprawdź aria-label lub title na linku
                                const attrTitle = (link.getAttribute('aria-label') || link.getAttribute('title') || '').trim();
                                if (attrTitle && !urlRe.test(attrTitle)) {
                                    title = cleanLines(attrTitle)[0] || '';
                                }

                                // b) Wyciągnij nagłówek / pierwszą linię tekstu z kontenera karty
                                if (!title && card) {
                                    const titleEl = card.querySelector('h1, h2, h3, [class*="title"], [class*="name"]');
                                    if (titleEl) {
                                        title = cleanLines(titleEl.innerText || titleEl.textContent || '')[0] || '';
                                    }
                                    if (!title) {
                                        title = cleanLines(card.innerText || '')[0] || '';
                                    }
                                }

                                // c) Ostatecznie tekst bezpośrednio z linku (o ile nie jest URL-em)
                                if (!title) {
                                    title = cleanLines(link.innerText || '')[0] || '';
                                }

                                out.push({ title, url: href });
                            }

                            // Jeśli brak linków <a>, zbierz same kafelki kart
                            if (out.length === 0) {
                                const cards = Array.from(
                                    document.querySelectorAll('project-button, mat-card, .project-button, .notebook-card, [role="listitem"], [role="button"]')
                                );
                                const seenTitles = new Set();
                                for (const card of cards) {
                                    const cardText = (card.innerText || '');
                                    if (zeroSourcesRe.test(cardText)) continue;
                                    const titleEl = card.querySelector('h1, h2, h3, [class*="title"], [class*="name"]');
                                    const title = cleanLines(titleEl ? (titleEl.innerText || titleEl.textContent || '') : cardText)[0] || '';
                                    if (!title || seenTitles.has(title)) continue;
                                    seenTitles.add(title);
                                    out.push({ title, url: '' });
                                }
                            }
                            return out;
                        }"""
                    )

                    # Fallback przez page.locator dla kart z brakującym tytułem (z pominięciem 0 sources)
                    card_loc = page.locator(
                        'project-button, mat-card, [role="listitem"], .project-button, .notebook-card'
                    )
                    fallback_titles: list[str] = []
                    try:
                        card_count = await card_loc.count()
                        skip_prefixes = (
                            "create new", "utwórz nowy", "new notebook", "nowy notatnik",
                            "welcome", "settings", "ustawienia", "help", "pomoc",
                        )
                        for idx in range(card_count):
                            card_item = card_loc.nth(idx)
                            try:
                                full_card_text = (await card_item.inner_text()).strip()
                            except Exception:
                                full_card_text = ""
                            if re.search(r"\b0\s+(?:source|sources|źródeł|źródła)\b", full_card_text, re.I):
                                continue

                            heading = card_item.locator('h1, h2, h3, [class*="title"], [class*="name"]').first
                            raw_txt = ""
                            try:
                                if await heading.count() > 0:
                                    raw_txt = (await heading.inner_text()).strip()
                            except Exception:
                                raw_txt = ""
                            if not raw_txt:
                                raw_txt = full_card_text
                            first_line = next(
                                (
                                    ln.strip()
                                    for ln in raw_txt.splitlines()
                                    if ln.strip()
                                    and not ln.strip().lower().startswith("http")
                                    and not ln.strip().lower().startswith(skip_prefixes)
                                    and not re.match(r"^\d+\s+(source|sources|źródł)", ln.strip(), re.I)
                                    and ln.strip().lower() not in {"more_vert", "share", "delete", "edit"}
                                ),
                                "",
                            )
                            if first_line:
                                fallback_titles.append(first_line)
                    except Exception:
                        fallback_titles = []

                    notebooks: list[dict[str, str]] = []
                    for idx, item in enumerate(raw_items or []):
                        full_url = str(item.get("url") or "").strip()
                        clean_title = str(item.get("title") or "").strip()
                        if (not clean_title or clean_title.lower().startswith("http")) and idx < len(fallback_titles):
                            clean_title = fallback_titles[idx]
                        if not clean_title and full_url:
                            clean_title = f"Notatnik ({full_url.rstrip('/').split('/')[-1][:8]})"
                        if clean_title or full_url:
                            notebooks.append({"title": clean_title, "url": full_url})
                    return notebooks
                finally:
                    try:
                        await page.close()
                    except Exception:
                        pass
                    await context.close()

    async def _send_chat_and_read_clean_reply(
        self,
        page: Any,
        prompt_text: str,
        wait_sec: float = 60.0,
        log_cb: Callable[[str], None] | None = None,
    ) -> str:
        """Wysyła prompt do czatu NotebookLM, czeka na NOWĄ stabilną odpowiedź (3s) i usuwa przypisy cytowań."""
        chat_input = page.locator(
            "textarea[placeholder*='Ask a question or create something' i], "
            "textarea[placeholder*='Ask a question' i], "
            "textarea[placeholder*='Ask' i], "
            "textarea[placeholder*='Zapytaj' i], "
            "textarea"
        ).last
        if await chat_input.count() == 0:
            if log_cb:
                log_cb("[NotebookLM] Brak pola czatu w notatniku.")
            return ""

        msg_locator = page.locator(".message-content, [data-testid*='response'], article")
        prev_count = await msg_locator.count()

        await chat_input.fill(prompt_text)
        await chat_input.press("Enter")

        deadline = time.monotonic() + wait_sec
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

        cleaned = re.sub(r" ?\[\s*\d+(?:\s*,\s*\d+)*\s*\]", "", raw_reply).strip()
        cleaned = re.sub(r"(?<=[.!?])\s*\d+(?:\s*,\s*\d+)*(?=\s*(?:\n|$))", "", cleaned).strip()
        return cleaned

    async def _extract_brief_on_page(
        self,
        page: Any,
        log_cb: Callable[[str], None] | None = None,
    ) -> str:
        """Wysyła w czacie otwartego notatnika prompt wyciągający esencję pod prezentację i zwraca czysty brief."""
        if log_cb:
            log_cb("[NotebookLM] Wyciąganie esencji z notatnika pod prezentację (AI Brief)...")
        brief = await self._send_chat_and_read_clean_reply(page, self.BRIEF_EXTRACT_PROMPT, wait_sec=75.0, log_cb=log_cb)
        if log_cb:
            log_cb(f"[NotebookLM] Pobrano esencję pod prezentację ({len(brief)} znaków).")
        return brief

    async def extract_brief(
        self,
        notebook_url: str = "",
        notebook_title: str = "",
        topic: str = "",
        log_cb: Callable[[str], None] | None = None,
    ) -> str:
        """Otwiera wskazany notatnik (lub tworzy nowy przez Fast Research) i wyciąga esencję pod prezentację."""
        clean_url = (notebook_url or "").strip()
        clean_title = (notebook_title or "").strip()
        clean_topic = (topic or "").strip()
        if not clean_url.startswith("http") and not clean_title and not clean_topic:
            raise ValueError("Podaj URL/tytuł gotowego notatnika albo temat do utworzenia nowego.")

        profile_dir = self._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir, log_cb=log_cb)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    target_url = clean_url if clean_url.startswith("http") else "https://notebooklm.google.com/"
                    await page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(2500)
                    if "accounts.google.com" in page.url.lower():
                        raise RuntimeError("Brak aktywnej sesji Google w NotebookLM. Zaloguj się w profilu Edge.")

                    if not clean_url.startswith("http") and clean_title:
                        card = page.get_by_text(clean_title, exact=True).first
                        if await card.count() == 0:
                            card = page.get_by_text(clean_title, exact=False).first
                        await card.wait_for(state="visible", timeout=20000)
                        await card.scroll_into_view_if_needed()
                        await card.click()
                        await page.wait_for_timeout(3000)
                    elif not clean_url.startswith("http") and clean_topic:
                        await self._create_notebook_and_fast_research(page, topic=clean_topic, log_cb=log_cb)
                        await self._rename_notebook(page, clean_topic, log_cb)

                    return await self._extract_brief_on_page(page, log_cb=log_cb)
                finally:
                    try:
                        await page.close()
                    except Exception:
                        pass
                    await context.close()

    async def render_slides(
        self,
        source: dict[str, Any] | str,
        output_dir: Path,
        aspect_ratio: str = "16:9",
        log_cb: Callable[[str], None] | None = None,
        preview_cb: Callable[[str], None] | None = None,
    ) -> list[VisualAsset]:
        """Automatyzuje NotebookLM (tworzy notatnik lub otwiera gotowy notatnik) i eksportuje slajdy."""
        topic = ""
        notebook_url = ""
        notebook_title = ""
        nlm_style = "casino_emerald_gold"
        nlm_brief = ""
        nlm_format = "Presenter Slides"
        nlm_length = "Default"
        nlm_language = "polski"
        source_mode = "auto_research"
        local_context = ""

        if isinstance(source, dict):
            topic = str(source.get("topic") or source.get("project_title") or "").strip()
            notebook_url = str(source.get("notebook_url") or source.get("url") or "").strip()
            notebook_title = str(source.get("notebook_title") or "").strip()
            nlm_style = str(source.get("nlm_style") or nlm_style).strip()
            nlm_brief = str(source.get("nlm_brief") or "").strip()
            nlm_format = str(source.get("nlm_format") or nlm_format).strip()
            nlm_length = str(source.get("nlm_length") or nlm_length).strip()
            nlm_language = str(source.get("nlm_language") or nlm_language).strip()
            source_mode = str(source.get("source_mode") or source_mode).strip()
            local_context = str(source.get("local_context") or "").strip()
            if not topic and notebook_title:
                topic = notebook_title
        else:
            raw_source = str(source).strip()
            if raw_source.startswith("http"):
                notebook_url = raw_source
            else:
                topic = raw_source

        use_local_sources = source_mode == "local_sources" and bool(local_context)
        use_existing_notebook = bool(notebook_url.startswith("http") or notebook_title) and not use_local_sources
        has_topic_to_research = bool(topic and not use_existing_notebook and not use_local_sources)
        if not has_topic_to_research and not use_existing_notebook and not use_local_sources:
            raise ValueError("Podaj temat do wyszukania w NotebookLM albo wybierz istniejący notatnik.")

        used, limit = self._read_daily_usage()
        if used >= limit:
            raise RuntimeError(
                f"Osiągnięto dzienny limit NotebookLM ({used}/{limit}). "
                "Spróbuj ponownie jutro lub zwiększ `visual.notebooklm.daily_limit` w config.json."
            )

        cfg = self._nlm_cfg()
        profile_dir = self._profile_dir_path()
        output_dir.mkdir(parents=True, exist_ok=True)
        timeout_ms = int(cfg.get("timeout_ms", 180000))
        width, height = resolve_dimensions(aspect_ratio)

        if log_cb:
            log_cb(f"[NotebookLM] Otwieranie Microsoft Edge ({profile_dir})...")

        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir, accept_downloads=True, log_cb=log_cb)
                page = await context.new_page()
                await page.bring_to_front()

                try:
                    async with live_preview_stream(page, preview_cb):
                        target_url = notebook_url if notebook_url.startswith("http") else "https://notebooklm.google.com/"
                        if log_cb:
                            log_cb(f"[NotebookLM] Ładowanie strony {target_url}...")
                        await page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
                        await page.bring_to_front()
                        await page.wait_for_timeout(2000)
                        try:
                            page_title = await page.title()
                        except Exception:
                            page_title = "(brak tytułu)"
                        if log_cb:
                            log_cb(f"[NotebookLM] Widzę stronę: URL={page.url} | Tytuł='{page_title}'")

                        # Jeśli wymagane jest pierwsze logowanie Google, poczekaj aż użytkownik się zaloguje
                        if "accounts.google.com" in page.url.lower():
                            if log_cb:
                                log_cb("[NotebookLM] Zaloguj się na konto Google w otwartym oknie Edge...")
                            for _ in range(90):
                                await page.wait_for_timeout(2000)
                                if "accounts.google.com" not in page.url.lower():
                                    break
                            else:
                                raise RuntimeError("Upłynął czas oczekiwania na logowanie Google w NotebookLM.")

                        # Wykrywanie komunikatu o przekroczeniu limitu po stronie Google NLM
                        body_text = (await page.locator("body").inner_text()).lower()
                        if "daily limit" in body_text or "limit reached" in body_text or "quota exceeded" in body_text:
                            raise RuntimeError("NotebookLM zgłosił przekroczenie dziennego limitu generowania po stronie konta.")

                        if use_existing_notebook:
                            if not notebook_url.startswith("http") and notebook_title:
                                if log_cb:
                                    log_cb(f"[NotebookLM] Otwieranie istniejącego notatnika: {notebook_title}...")
                                card = page.get_by_text(notebook_title, exact=True).first
                                if await card.count() == 0:
                                    card = page.get_by_text(notebook_title, exact=False).first
                                await card.wait_for(state="visible", timeout=20000)
                                await card.scroll_into_view_if_needed()
                                await card.click()
                                await page.wait_for_timeout(2500)
                            if log_cb:
                                log_cb("[NotebookLM] Oczekiwanie na załadowanie paneli Sources i Studio w gotowym notatniku...")
                            await page.wait_for_timeout(3000)
                            try:
                                await page.wait_for_function(
                                    "() => !document.querySelector('[role=\"progressbar\"], mat-spinner, .loading-spinner')",
                                    timeout=25000,
                                )
                            except Exception:
                                pass
                        elif use_local_sources:
                            await self._create_notebook_from_pasted_text(
                                page,
                                title=topic or "Lokalna Baza Wiedzy",
                                context_text=local_context,
                                log_cb=log_cb,
                            )
                            await self._rename_notebook(page, topic or "Lokalna Baza Wiedzy", log_cb)
                        elif has_topic_to_research:
                            await self._create_notebook_and_fast_research(
                                page,
                                topic=topic,
                                log_cb=log_cb,
                            )
                            await self._rename_notebook(page, topic, log_cb)

                        if log_cb:
                            log_cb("[NotebookLM] Sprawdzam panel Studio pod kątem gotowego Slide Decku...")

                        studio_btn = page.get_by_role("button", name=re.compile(r"studio", re.I)).first
                        if await studio_btn.count() > 0 and await studio_btn.is_visible():
                            await studio_btn.click()
                            await page.wait_for_timeout(1000)

                        await self._expand_studio_panel_if_collapsed(page, log_cb)

                        studio_state = await self._inspect_studio_slide_state(page)
                        skip_generation = False

                        if not studio_state.get("is_generating") and int(studio_state.get("visible_slide_count", 0)) >= 2:
                            if log_cb:
                                log_cb("[NotebookLM] Podgląd prezentacji otwarty — szukam przycisku Download PDF...")
                            skip_generation = True
                        elif not studio_state.get("is_generating") and studio_state.get("ready_artifact_coords"):
                            coords = studio_state["ready_artifact_coords"]
                            if log_cb:
                                log_cb(
                                    f"[NotebookLM] Wykryto gotowy Slide Deck na liście Studio ({coords.get('label', 'prezentacja')}) — otwieram bez ponownego generowania..."
                                )
                            opened = await self._open_ready_artifact_and_verify(page, coords, log_cb)
                            if opened:
                                skip_generation = True

                        if not skip_generation:
                            if not nlm_brief:
                                nlm_brief = await self._extract_brief_on_page(page, log_cb=log_cb)
                            combined_prompt = self.compose_slide_deck_prompt(nlm_style, nlm_brief)
                            if log_cb:
                                log_cb(
                                    f"[NotebookLM] Otwieranie Customize Slide Deck (styl={nlm_style}, format={nlm_format}, długość={nlm_length})..."
                                )
                            await self._click_slide_deck_and_verify_started(
                                page,
                                log_cb,
                                combined_prompt=combined_prompt,
                                nlm_format=nlm_format,
                                nlm_length=nlm_length,
                                nlm_language=nlm_language,
                            )

                            max_wait_sec = 900
                            if log_cb:
                                log_cb(f"[NotebookLM] Oczekiwanie na wygenerowanie prezentacji w panelu Studio (limit {max_wait_sec}s / 15 min)...")

                            started_wait = time.monotonic()
                            next_log_sec = 20

                            while True:
                                elapsed = int(time.monotonic() - started_wait)
                                studio_state = await self._inspect_studio_slide_state(page)
                                is_generating = bool(studio_state.get("is_generating"))
                                slide_cnt = int(studio_state.get("visible_slide_count", 0))
                                ready_coords = studio_state.get("ready_artifact_coords")

                                if not is_generating:
                                    if slide_cnt >= 2:
                                        if log_cb:
                                            log_cb("[NotebookLM] Slide Deck gotowy — przechodzę do eksportu slajdów PNG...")
                                        break
                                    if elapsed >= 5 and ready_coords:
                                        opened = await self._open_ready_artifact_and_verify(page, ready_coords, log_cb)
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

                        png_paths, slide_titles, slide_texts = await self._export_slides_to_png(page, output_dir, width, height, log_cb)
                        if not png_paths:
                            raise RuntimeError("Nie udało się pobrać PDF ani wyrenderować żadnego slajdu PNG z NotebookLM.")

                        if log_cb:
                            log_cb(f"[NotebookLM] Wysyłanie promptu o czysty JSON z narracją dla {len(png_paths)} slajdów...")

                        narrations = await self._request_narration_json(
                            page,
                            len(png_paths),
                            slide_titles=slide_titles,
                            log_cb=log_cb,
                        )
                        self._increment_daily_usage()

                        assets: list[VisualAsset] = []
                        for idx, png_path in enumerate(png_paths, start=1):
                            item = narrations[idx - 1] if idx - 1 < len(narrations) else {}
                            pdf_text_fallback = (slide_texts[idx - 1] if idx - 1 < len(slide_texts) else "").strip()
                            default_title = (slide_titles[idx - 1] if idx - 1 < len(slide_titles) else "").strip()
                            subtitle_text = (
                                (item.get("subtitle_text") or item.get("narration") or "").strip()
                                or pdf_text_fallback
                                or default_title
                            )
                            tts_text = (item.get("tts_text") or "").strip() or subtitle_text
                            title_text = (item.get("title") or "").strip() or default_title or f"Klatka {idx}"
                            assets.append(
                                VisualAsset(
                                    slide_id=f"nlm_{idx:03d}",
                                    index=idx,
                                    image_path=str(png_path),
                                    narration=subtitle_text,
                                    subtitle_text=subtitle_text,
                                    tts_text=tts_text,
                                    title=title_text,
                                    width=width,
                                    height=height,
                                )
                            )
                        return assets
                finally:
                    try:
                        await page.close()
                    except Exception:
                        pass
                    await context.close()

    @staticmethod
    def clean_source_url(raw_url: str) -> str:
        """Odcina prefiksy przekierowań Google (`google.com/search?q=`, `url?q=`) i zwraca czysty URL."""
        url = (raw_url or "").strip()
        if not url:
            return ""

        lower = url.lower()
        if "google.com/search?" in lower or "google.com/url?" in lower:
            parsed = urlsplit(url)
            q_vals = parse_qs(parsed.query).get("q")
            if q_vals and q_vals[0]:
                candidate = unquote(q_vals[0]).strip()
            elif "?q=" in url:
                candidate = unquote(url.split("?q=", 1)[-1]).split("&", 1)[0].strip()
            else:
                candidate = url
            if candidate.startswith("http"):
                return candidate
        return url

    async def _dismiss_studio_promo_banner(self, page: Any) -> None:
        """Zamyka ewentualny baner promocyjny w panelu Studio (przycisk x obok 'Try it')."""
        try:
            promo_btn = page.locator(
                ':has-text("Try it") button[aria-label*="Close" i], '
                ':has-text("Try it") button[aria-label*="Dismiss" i], '
                ':has-text("Try it") button:has(mat-icon:has-text("close")), '
                ':has-text("Try it") button:has-text("×"), '
                'button[aria-label*="Close" i]:near(:text("Try it"))'
            ).first
            if await promo_btn.count() > 0 and await promo_btn.is_visible():
                await promo_btn.click()
                await page.wait_for_timeout(400)
        except Exception:
            pass

    async def _inspect_studio_slide_state(self, page: Any) -> dict[str, Any]:
        """Sprawdza w prawej części ekranu (Studio), czy trwa generowanie, widać kafelki, slajdy lub gotowy wpis."""
        return await page.evaluate(
            """() => {
                const rightThreshold = window.innerWidth * 0.45;
                const genRe = /Generating Slide Deck|Looking through sources|Generowanie/i;
                const tileExact = new Set([
                    'audio overview', 'video overview', 'mind map', 'reports',
                    'flashcards', 'quiz', 'infographic', 'slide deck', 'data table',
                    'prezentacja', 'tabela danych', 'mapa myśli', 'raporty', 'fiszki',
                    'add note', 'dodaj notatkę'
                ]);
                const ignoreLabels = [
                    'studio output will be saved here',
                    'generating', 'looking through sources', 'generowanie',
                    'try it', 'close', 'studio', 'customize'
                ];

                let isGenerating = false;
                let creationTilesVisible = false;
                let gridBottom = 0;

                const allEls = Array.from(document.querySelectorAll('*'));
                for (const el of allEls) {
                    if (el.closest('[role="tooltip"]')) continue;
                    const rect = el.getBoundingClientRect();
                    if (rect.width <= 0 || rect.height <= 0 || rect.x < rightThreshold) continue;
                    const style = window.getComputedStyle(el);
                    if (style.visibility === 'hidden' || style.display === 'none') continue;

                    const txt = (el.innerText || el.textContent || '').trim();
                    const lower = txt.toLowerCase();
                    if (txt && txt.length <= 160 && genRe.test(txt)) {
                        isGenerating = true;
                    }
                    if ((lower === 'audio overview' || lower === 'slide deck' || lower === 'prezentacja') && rect.bottom < window.innerHeight * 0.75) {
                        creationTilesVisible = true;
                    }
                    if (tileExact.has(lower) && rect.bottom > gridBottom && rect.bottom < window.innerHeight * 0.75) {
                        gridBottom = rect.bottom;
                    }
                }

                let slideCount = 0;
                const mediaEls = Array.from(document.querySelectorAll('img, canvas'));
                for (const m of mediaEls) {
                    const rect = m.getBoundingClientRect();
                    if (rect.x < rightThreshold || rect.width < 180 || rect.height < 90) continue;
                    const style = window.getComputedStyle(m);
                    if (style.visibility === 'hidden' || style.display === 'none') continue;
                    slideCount += 1;
                }

                let readyCoords = null;
                if (!isGenerating) {
                    const candidates = Array.from(
                        document.querySelectorAll(
                            '[data-testid*="artifact" i], [class*="artifact" i], [class*="studio-output" i], mat-card, [role="listitem"], [role="button"], div'
                        )
                    );
                    for (const el of candidates) {
                        if (el.closest('[role="tooltip"]')) continue;
                        const rect = el.getBoundingClientRect();
                        if (rect.x < rightThreshold || rect.width < 120 || rect.height < 36 || rect.height > 220) continue;
                        const isExplicitArtifact = el.matches('[data-testid*="artifact" i], [class*="artifact" i]');
                        if (!isExplicitArtifact && gridBottom > 0 && rect.top < gridBottom + 8) continue;

                        const style = window.getComputedStyle(el);
                        if (style.visibility === 'hidden' || style.display === 'none' || style.cursor === 'auto' && !isExplicitArtifact && !el.closest('button, [role="button"]')) {
                            if (!isExplicitArtifact && el.tagName === 'DIV' && !el.querySelector('mat-icon')) continue;
                        }

                        const rawText = (el.innerText || '').trim();
                        if (!rawText || rawText.length < 3 || rawText.length > 260) continue;
                        const lower = rawText.toLowerCase();
                        if (tileExact.has(lower)) continue;
                        if (ignoreLabels.some(ig => lower.includes(ig))) continue;
                        if (genRe.test(rawText)) continue;

                        const hasPresentationCue =
                            lower.includes('sources ·') ||
                            lower.includes('źród') ||
                            lower.includes('slide') ||
                            lower.includes('deck') ||
                            lower.includes('prezentacj') ||
                            Boolean(el.querySelector('mat-icon')) ||
                            isExplicitArtifact;
                        if (!hasPresentationCue) continue;

                        readyCoords = {
                            x: Math.round(rect.left + rect.width * 0.40),
                            y: Math.round(rect.top + rect.height / 2),
                            label: rawText.split('\\n')[0].trim().slice(0, 80)
                        };
                        break;
                    }
                }

                return {
                    is_generating: isGenerating,
                    creation_tiles_visible: creationTilesVisible,
                    visible_slide_count: slideCount,
                    ready_artifact_coords: readyCoords
                };
            }"""
        )

    async def _find_right_half_download_button(self, page: Any) -> Any | None:
        """Znajduje widoczny przycisk Download / Pobierz w prawej połowie ekranu (rect.x > window.innerWidth * 0.5)."""
        candidates = page.locator(
            'button[aria-label*="Download" i], '
            'button[aria-label*="Pobierz" i], '
            'button[mattooltip*="Download" i], '
            'button[mattooltip*="Pobierz" i], '
            'button:has(mat-icon:has-text("download")), '
            'button:has(mat-icon:has-text("file_download"))'
        )
        vp = page.viewport_size or {"width": 1440}
        half_w = (await page.evaluate("() => window.innerWidth")) * 0.5 if hasattr(page, "evaluate") else vp["width"] * 0.5
        count = await candidates.count()
        for i in range(count):
            btn = candidates.nth(i)
            try:
                if not await btn.is_visible():
                    continue
                box = await btn.bounding_box()
                if box and box["x"] > half_w:
                    return btn
            except Exception:
                continue
        return None

    async def _open_ready_artifact_and_verify(
        self,
        page: Any,
        ready_coords: dict[str, Any],
        log_cb: Callable[[str], None] | None = None,
    ) -> bool:
        """Klika w tytuł gotowej prezentacji (40% szerokości, omijając ⋮) i weryfikuje otwarcie podglądu do 8s."""
        x = int(ready_coords["x"])
        y = int(ready_coords["y"])
        label = str(ready_coords.get("label") or "").strip()

        await page.mouse.click(x, y)

        for sec in range(1, 9):
            await page.wait_for_timeout(1000)
            state = await self._inspect_studio_slide_state(page)
            dl_btn = await self._find_right_half_download_button(page)
            viewer_open = (
                not state.get("creation_tiles_visible", True)
                or int(state.get("visible_slide_count", 0)) >= 2
                or dl_btn is not None
            )
            if viewer_open:
                if log_cb:
                    log_cb("[NotebookLM] Podgląd prezentacji otwarty — szukam przycisku Download PDF...")
                return True

            if sec == 4 and state.get("creation_tiles_visible", True):
                if log_cb:
                    log_cb(f"[NotebookLM] Kafelki Studio nadal widoczne po 4s — ponawiam kliknięcie tytułu '{label}'...")
                clicked_title = False
                if label:
                    try:
                        title_loc = page.get_by_text(label, exact=False).last
                        if await title_loc.count() > 0 and await title_loc.is_visible():
                            box = await title_loc.bounding_box()
                            if box and box["x"] > 0:
                                await page.mouse.click(box["x"] + box["width"] * 0.40, box["y"] + box["height"] / 2)
                                clicked_title = True
                    except Exception:
                        clicked_title = False
                if not clicked_title:
                    try:
                        await page.evaluate(
                            """([cx, cy]) => {
                                const el = document.elementFromPoint(cx, cy);
                                const row = el ? (el.closest('mat-card, [role="button"], [role="listitem"], div') || el) : null;
                                if (row && typeof row.click === 'function') row.click();
                            }""",
                            [x, y],
                        )
                    except Exception:
                        pass

        return False

    async def _expand_studio_panel_if_collapsed(
        self,
        page: Any,
        log_cb: Callable[[str], None] | None = None,
    ) -> None:
        """Sprawdza, czy panel Studio jest zwinięty, i klika przycisk rozwijania panelu Studio."""
        expand_btn = page.locator(
            'button[aria-label*="Expand studio" i], '
            'button[mattooltip*="Expand studio" i], '
            'button[aria-label*="Rozwiń" i][aria-label*="Studio" i]'
        ).first
        try:
            if await expand_btn.count() > 0 and await expand_btn.is_visible():
                await expand_btn.click()
                if log_cb:
                    log_cb("[NotebookLM] Rozwinięto panel Studio.")
                await page.wait_for_timeout(1500)
        except Exception:
            pass

    async def _find_visible_slide_deck_coords(self, page: Any) -> dict[str, Any] | None:
        """Znajduje widoczny kafelek Slide Deck/Prezentacja w prawej połowie ekranu, ignorując ukryte tooltipy."""
        return await page.evaluate(
            """() => {
                const targets = ['slide deck', 'prezentacja'];
                const all = Array.from(document.querySelectorAll('*'));
                const matches = [];
                for (const el of all) {
                    if (el.closest('[role="tooltip"]')) continue;
                    const txt = (el.innerText || el.textContent || '').trim().toLowerCase();
                    if (!targets.includes(txt)) continue;
                    const rect = el.getBoundingClientRect();
                    if (!(rect.width > 0 && rect.height > 0 && rect.x > window.innerWidth * 0.5)) continue;
                    const style = window.getComputedStyle(el);
                    if (style.visibility === 'hidden' || style.display === 'none' || style.opacity === '0') continue;
                    const hasSmallerMatch = Array.from(el.querySelectorAll('*')).some(child => {
                        const ct = (child.innerText || child.textContent || '').trim().toLowerCase();
                        return targets.includes(ct);
                    });
                    if (hasSmallerMatch) continue;
                    matches.push({ el, rect });
                }
                const picked = matches[0];
                if (!picked) return null;
                picked.el.scrollIntoView({ block: 'center', inline: 'center' });
                const finalRect = picked.el.getBoundingClientRect();
                const container = picked.el.closest('mat-card, .studio-card, [class*="card"], [class*="tile"], [role="listitem"]') || picked.el.parentElement || picked.el;
                let editCoords = null;
                const explicitBtn = container.querySelector(
                    'button[aria-label*="Customize" i], ' +
                    'button[mattooltip*="Customize" i], ' +
                    'button[aria-label*="Edit" i], ' +
                    'button[mattooltip*="Edit" i], ' +
                    'button[aria-label*="Edytuj" i], ' +
                    'button[aria-label*="Dostosuj" i]'
                );
                let editBtn = explicitBtn;
                if (!editBtn) {
                    const iconButtons = Array.from(container.querySelectorAll('button, [role="button"]'));
                    editBtn = iconButtons.find(btn => {
                        if (btn === picked.el || btn.contains(picked.el)) return false;
                        const br = btn.getBoundingClientRect();
                        if (br.width <= 0 || br.height <= 0 || br.width > 56 || br.height > 56) return false;
                        const iconTxt = (btn.innerText || btn.textContent || '').trim().toLowerCase();
                        return iconTxt === 'edit' || iconTxt === 'tune' || iconTxt === 'create' || !!btn.querySelector('svg, mat-icon');
                    }) || null;
                }
                if (editBtn) {
                    const er = editBtn.getBoundingClientRect();
                    if (er.width > 0 && er.height > 0 && editBtn !== picked.el) {
                        editCoords = { x: Math.round(er.left + er.width / 2), y: Math.round(er.top + er.height / 2) };
                    }
                }
                return {
                    x: Math.round(finalRect.left + finalRect.width / 2),
                    y: Math.round(finalRect.top + finalRect.height / 2),
                    editCoords,
                    outerHTML: (container.outerHTML || '').slice(0, 300)
                };
            }"""
        )

    @staticmethod
    async def close_open_dropdowns(page: Any, log_cb: Callable[[str], None] | None = None) -> None:
        """Deleguje zamykanie otwartych nakładek CDK do modułowej funkcji pomocniczej."""
        await close_open_dropdowns(page, log_cb=log_cb)

    async def _fill_customize_slide_deck_dialog(
        self,
        page: Any,
        combined_prompt: str,
        nlm_format: str = "Presenter Slides",
        nlm_length: str = "Default",
        nlm_language: str = "polski",
        log_cb: Callable[[str], None] | None = None,
    ) -> bool:
        """Wypełnia okno Customize Slide Deck (format, długość, język, prompt) i bezpiecznie klika Generate."""
        dialog = page.locator("mat-dialog-container, [role='dialog']").last
        gen_btn = dialog.locator(
            'button:has-text("Generate now"), '
            'button:has-text("Generate"), '
            'button:has-text("Generuj"), '
            'button:has-text("Create")'
        ).last
        desc_box = dialog.locator(
            'textarea[placeholder*="Describe the slide deck" i], '
            'textarea[aria-label*="Describe the slide deck" i], '
            'textarea'
        ).last

        try:
            await gen_btn.wait_for(state="visible", timeout=5000)
        except Exception:
            if await desc_box.count() == 0 or not await desc_box.is_visible():
                return False

        dialog_scope = dialog if await dialog.count() > 0 else page.locator(".cdk-overlay-pane").last
        for option_label in (nlm_format, nlm_length):
            if not option_label:
                continue
            try:
                opt = dialog_scope.get_by_text(option_label, exact=False).first
                if await opt.count() > 0 and await opt.is_visible():
                    await opt.click()
                    await page.wait_for_timeout(200)
            except Exception:
                pass
        await close_open_dropdowns(page, log_cb=log_cb)

        if nlm_language:
            try:
                lang_trigger = dialog_scope.locator('mat-select, select, [role="combobox"]').first
                if await lang_trigger.count() > 0 and await lang_trigger.is_visible():
                    cur_lang = (await lang_trigger.inner_text()).lower()
                    if nlm_language.lower() not in cur_lang:
                        await lang_trigger.click()
                        await page.wait_for_timeout(300)
                        lang_opt = page.locator(
                            f'mat-option:has-text("{nlm_language}"), [role="option"]:has-text("{nlm_language}")'
                        ).first
                        if await lang_opt.count() > 0 and await lang_opt.is_visible():
                            await lang_opt.click()
                            await page.wait_for_timeout(200)
                        else:
                            await page.keyboard.press("Escape")
                            await page.wait_for_timeout(150)
            except Exception:
                pass
            await close_open_dropdowns(page, log_cb=log_cb)

        if combined_prompt:
            try:
                if await desc_box.count() > 0 and await desc_box.is_visible():
                    await desc_box.click()
                    await desc_box.fill(combined_prompt)
                    if log_cb:
                        log_cb(f"[NotebookLM] Wpisano połączony styl + brief ({len(combined_prompt)} znaków) do Customize Slide Deck.")
                    await page.wait_for_timeout(300)
            except Exception:
                pass

        await close_open_dropdowns(page, log_cb=log_cb)

        if await gen_btn.count() == 0 or not await gen_btn.is_visible():
            return False

        for _ in range(15):
            try:
                if await gen_btn.is_enabled():
                    break
            except Exception:
                break
            await page.wait_for_timeout(200)

        try:
            await gen_btn.click(timeout=5000)
            if log_cb:
                log_cb("[NotebookLM] Kliknięto Generate now / Generate w oknie Customize Slide Deck.")
            return True
        except Exception as click_exc:
            if log_cb:
                log_cb(
                    f"[NotebookLM] Pierwsze kliknięcie Generate zablokowane ({click_exc}) — "
                    "wysyłam Escape i ponawiam z force=True..."
                )
            try:
                await page.keyboard.press("Escape")
            except Exception:
                pass
            await page.wait_for_timeout(300)
            try:
                await gen_btn.click(force=True, timeout=5000)
                if log_cb:
                    log_cb("[NotebookLM] Kliknięto Generate (fallback force=True).")
                return True
            except Exception as force_exc:
                if log_cb:
                    log_cb(
                        f"[NotebookLM] Fallback force=True nie powiódł się ({force_exc}) — "
                        "wywołuję kliknięcie bezpośrednio w DOM (el.click())..."
                    )
                await gen_btn.evaluate("el => el.click()")
                if log_cb:
                    log_cb("[NotebookLM] Kliknięto Generate przez DOM evaluate (el.click()).")
                return True

    async def _click_slide_deck_and_verify_started(
        self,
        page: Any,
        log_cb: Callable[[str], None] | None = None,
        combined_prompt: str = "",
        nlm_format: str = "Presenter Slides",
        nlm_length: str = "Default",
        nlm_language: str = "polski",
    ) -> None:
        """Rozwija Studio, otwiera Customize Slide Deck (lub klika kafelek) i weryfikuje start (max 3 próby)."""
        await self._expand_studio_panel_if_collapsed(page, log_cb)
        await self._dismiss_studio_promo_banner(page)

        # Upewnij się, że w panelu Sources jest co najmniej 1 aktywne źródło
        try:
            source_count = await page.evaluate(
                """() => {
                    const checkboxes = document.querySelectorAll('input[type="checkbox"]:checked, mat-checkbox.mat-mdc-checkbox-checked');
                    if (checkboxes.length > 0) return checkboxes.length;
                    const items = document.querySelectorAll('[data-testid*="source" i], .source-item, .source-card');
                    return items.length;
                }"""
            )
            if log_cb:
                if source_count and source_count > 0:
                    log_cb(f"[NotebookLM] Wykryto aktywne źródła w panelu Sources ({source_count}).")
                else:
                    log_cb("[NotebookLM] Ostrzeżenie: nie wykryto jawnie zaznaczonych źródeł w Sources — próbuję uruchomić Slide Deck...")
        except Exception:
            pass

        last_dom_info = "(brak danych DOM)"
        for attempt in range(1, 4):
            coords: dict[str, Any] | None = None
            for _ in range(15):
                coords = await self._find_visible_slide_deck_coords(page)
                if coords:
                    break
                await self._expand_studio_panel_if_collapsed(page, log_cb)
                await page.wait_for_timeout(1000)

            used_customize_click = False
            if coords:
                x = int(coords["x"])
                y = int(coords["y"])
                edit_coords = coords.get("editCoords")
                last_dom_info = str(coords.get("outerHTML") or "(brak outerHTML)")

                if attempt == 1 and combined_prompt:
                    await page.mouse.move(x, y)
                    await page.wait_for_timeout(400)
                    if not edit_coords:
                        refreshed = await self._find_visible_slide_deck_coords(page)
                        if refreshed:
                            edit_coords = refreshed.get("editCoords")

                if attempt == 1 and combined_prompt and edit_coords:
                    ex, ey = int(edit_coords["x"]), int(edit_coords["y"])
                    if log_cb:
                        log_cb(f"[NotebookLM] Otwieram Customize Slide Deck ikoną edycji na (x={ex}, y={ey})...")
                    await page.mouse.click(ex, ey)
                    used_customize_click = True
                elif attempt == 1:
                    if log_cb:
                        if combined_prompt:
                            log_cb(
                                "[NotebookLM] Nie znaleziono ikony ołówka Customize na kafelku — "
                                f"klikam kafelek 'Slide Deck' na (x={x}, y={y})..."
                            )
                        else:
                            log_cb(f"[NotebookLM] Znaleziono 'Slide Deck' na (x={x}, y={y}) — klikam myszką...")
                    await page.mouse.click(x, y)
                else:
                    retry_x = max(1, x - 20)
                    if log_cb:
                        log_cb(f"[NotebookLM] Ponowne kliknięcie 'Slide Deck' na (x={retry_x}, y={y}) + JS click rodzica ({attempt}/3)...")
                    await page.mouse.click(retry_x, y)
                    try:
                        await page.evaluate(
                            """([cx, cy]) => {
                                const el = document.elementFromPoint(cx, cy);
                                const parent = el ? (el.parentElement || el) : null;
                                if (parent && typeof parent.click === 'function') parent.click();
                            }""",
                            [x, y],
                        )
                    except Exception:
                        pass
            else:
                # Jeśli panel Studio mimo wszystko pozostał zwinięty, kliknij ikonę prezentacji na prawym pasku bocznym
                sidebar_icon = page.locator(
                    'button[aria-label*="Slide Deck" i], '
                    'button[mattooltip*="Slide Deck" i], '
                    'button[aria-label*="Prezentacj" i], '
                    'button:has(mat-icon:has-text("slideshow")), '
                    'button:has(mat-icon:has-text("present_to_all"))'
                ).first
                if await sidebar_icon.count() > 0 and await sidebar_icon.is_visible():
                    if log_cb:
                        log_cb("[NotebookLM] Panel Studio zwinięty — klikam ikonę prezentacji na prawym pasku bocznym...")
                    await sidebar_icon.click()
                else:
                    raise RuntimeError(
                        "Nie wykryto widocznego kafelka 'Slide Deck' / 'Prezentacja' (ani ikony w zwiniętym pasku Studio)."
                    )

            # Wypełnij okno Customize Slide Deck (format, długość, język, opis stylu + brief) i kliknij Generate now
            dialog_filled = await self._fill_customize_slide_deck_dialog(
                page,
                combined_prompt=combined_prompt,
                nlm_format=nlm_format,
                nlm_length=nlm_length,
                nlm_language=nlm_language,
                log_cb=log_cb,
            )
            if used_customize_click and not dialog_filled and coords:
                if log_cb:
                    log_cb("[NotebookLM] Okno Customize Slide Deck nie otworzyło się po kliknięciu ikony — klikam bezpośrednio kafelek Slide Deck...")
                await page.mouse.click(int(coords["x"]), int(coords["y"]))

            # Odczekaj 5s i zweryfikuj, czy zniknął napis "Studio output will be saved here"
            await page.wait_for_timeout(5000)

            placeholder_visible = False
            try:
                placeholder_loc = page.get_by_text("Studio output will be saved here", exact=False).first
                placeholder_visible = await placeholder_loc.count() > 0 and await placeholder_loc.is_visible()
            except Exception:
                placeholder_visible = False

            loader_visible = False
            try:
                loader_loc = page.locator('[role="progressbar"], mat-spinner, .loading-spinner').first
                loader_visible = await loader_loc.count() > 0 and await loader_loc.is_visible()
            except Exception:
                loader_visible = False

            if not placeholder_visible or loader_visible:
                if log_cb:
                    log_cb(f"[NotebookLM] Uruchomiono generowanie Slide Decku (próba {attempt}/3).")
                return

            if log_cb:
                log_cb(f"[NotebookLM] Kafelek Slide Deck nie uruchomił generowania — ponawiam kliknięcie ({attempt}/3)...")

        if log_cb:
            log_cb(f"[NotebookLM] Diagnostyka DOM Slide Deck: {last_dom_info}")

        raise RuntimeError(
            "Nie udało się uruchomić generowania Slide Deck w panelu Studio po 3 próbach "
            f"(komunikat 'Studio output will be saved here' nadal widoczny). Diagnostyka DOM Slide Deck: {last_dom_info}"
        )

    async def _rename_notebook(
        self,
        page: Any,
        topic: str,
        log_cb: Callable[[str], None] | None = None,
    ) -> None:
        """Zmienia tytuł `Untitled notebook` w lewym górnym rogu na temat filmu."""
        clean_title = (topic or "").strip()
        if not clean_title:
            return

        title_input = page.locator(
            'input[value="Untitled notebook"], '
            'input[value="Notatnik bez tytułu"], '
            'input[aria-label*="title" i], '
            'input[aria-label*="tytuł" i], '
            '[aria-label*="title" i][contenteditable="true"]'
        ).first
        try:
            await title_input.wait_for(state="visible", timeout=8000)
            await title_input.click()
            await title_input.fill(clean_title)
            await title_input.press("Enter")
            if log_cb:
                log_cb(f"[NotebookLM] Ustawiono tytuł notatnika: {clean_title}")
            await page.wait_for_timeout(600)
        except Exception:
            pass

    async def _create_notebook_and_fast_research(
        self,
        page: Any,
        topic: str,
        log_cb: Callable[[str], None] | None = None,
    ) -> None:
        """Tworzy nowy notatnik, uruchamia natywne `Search the web for new sources` (Fast Research) i klika `Import`."""
        if log_cb:
            log_cb(f"[NotebookLM] Tworzenie nowego notatnika dla: {topic}...")

        create_btn = page.get_by_role(
            "button",
            name=re.compile(r"utwórz\s*nowy|create\s*new|new\s*notebook|nowy\s*notatnik", re.I),
        ).first
        if await create_btn.count() == 0:
            create_btn = page.locator(
                'button:has-text("Utwórz nowy"), button:has-text("Create new"), button:has-text("New notebook")'
            ).first
        await create_btn.wait_for(state="visible", timeout=30000)
        await create_btn.click()
        await page.wait_for_timeout(2000)

        # Zamknij ewentualny dymek powitalny ("Meet the new notes!") lub automatyczne okno
        await page.keyboard.press("Escape")
        await page.wait_for_timeout(600)

        search_box = page.locator(
            'textarea[placeholder*="Search the web" i], '
            'input[placeholder*="Search the web" i], '
            '[aria-label*="Search the web" i], '
            'textarea[placeholder*="Wyszukaj w internecie" i], '
            'input[placeholder*="Wyszukaj w internecie" i]'
        ).first
        await search_box.wait_for(state="visible", timeout=20000)
        await search_box.click()
        await search_box.fill(topic)
        if log_cb:
            log_cb(f"[NotebookLM] Uruchamiam Fast Research dla: {topic}...")
        await search_box.press("Enter")
        await page.wait_for_timeout(700)
        try:
            arrow_btn = page.locator(
                'button:has(mat-icon:has-text("arrow_forward")), '
                'button[aria-label*="Submit" i], '
                'button[aria-label*="Search" i], '
                'button[aria-label*="Wyślij" i]'
            ).first
            if await arrow_btn.count() > 0 and await arrow_btn.is_visible() and await arrow_btn.is_enabled():
                await arrow_btn.click()
        except Exception:
            pass

        import_btn = page.locator('button:has-text("Import"), button:has-text("Importuj")').first
        await import_btn.wait_for(state="visible", timeout=35000)
        await import_btn.click()
        if log_cb:
            log_cb("[NotebookLM] Kliknięto Import — dodawanie źródeł z Fast Research...")

        await page.wait_for_timeout(9000)
        try:
            await page.wait_for_function(
                "() => !document.querySelector('[role=\"progressbar\"], mat-spinner, .loading-spinner')",
                timeout=25000,
            )
        except Exception:
            pass
        if log_cb:
            log_cb("[NotebookLM] Źródła z Fast Research załadowane — przechodzę do zmiany tytułu i Studio.")

    async def _create_notebook_from_pasted_text(
        self,
        page: Any,
        title: str,
        context_text: str,
        log_cb: Callable[[str], None] | None = None,
    ) -> None:
        """Tworzy nowy notatnik w trybie `Moje źródła` i wkleja lokalną treść (bez wyszukiwania w sieci)."""
        if log_cb:
            log_cb(f"[NotebookLM] Tworzenie notatnika z lokalnych źródeł ({len(context_text)} znaków) — pomijam szukanie w sieci...")

        create_btn = page.get_by_role(
            "button",
            name=re.compile(r"utwórz\s*nowy|create\s*new|new\s*notebook|nowy\s*notatnik", re.I),
        ).first
        if await create_btn.count() == 0:
            create_btn = page.locator(
                'button:has-text("Utwórz nowy"), button:has-text("Create new"), button:has-text("New notebook")'
            ).first
        await create_btn.wait_for(state="visible", timeout=30000)
        await create_btn.click()
        await page.wait_for_timeout(2000)

        copied_btn = page.locator(
            'button:has-text("Copied text"), '
            'button:has-text("Wklejony tekst"), '
            '[role="button"]:has-text("Copied text"), '
            '[role="button"]:has-text("Wklejony tekst"), '
            'mat-chip:has-text("Copied text"), '
            'mat-chip:has-text("Wklejony tekst")'
        ).first
        if await copied_btn.count() == 0 or not await copied_btn.is_visible():
            add_src_btn = page.locator(
                'button:has-text("Add source"), button:has-text("Dodaj źródło"), button:has-text("Upload sources")'
            ).first
            if await add_src_btn.count() > 0 and await add_src_btn.is_visible():
                await add_src_btn.click()
                await page.wait_for_timeout(1000)

        await copied_btn.wait_for(state="visible", timeout=20000)
        await copied_btn.click()
        await page.wait_for_timeout(600)

        paste_area = page.locator(
            'textarea[placeholder*="Paste text" i], '
            'textarea[placeholder*="Wklej tekst" i], '
            '[role="dialog"] textarea, '
            '.cdk-overlay-pane textarea'
        ).last
        await paste_area.wait_for(state="visible", timeout=15000)
        await paste_area.click()
        await paste_area.fill(context_text[:95000])
        await page.wait_for_timeout(400)

        insert_btn = page.locator(
            'button:has-text("Insert"), button:has-text("Wstaw"), button:has-text("Import"), button:has-text("Dodaj")'
        ).last
        await insert_btn.wait_for(state="visible", timeout=15000)
        await insert_btn.click()
        await page.wait_for_timeout(5000)
        try:
            await page.wait_for_function(
                "() => !document.querySelector('[role=\"progressbar\"], mat-spinner, .loading-spinner')",
                timeout=20000,
            )
        except Exception:
            pass
        if log_cb:
            log_cb(f"[NotebookLM] Wklejono lokalną bazę wiedzy do notatnika '{title}'.")

    @staticmethod
    def render_pdf_to_pngs(
        pdf_path: Path,
        output_dir: Path,
        width: int = 1920,
        height: int = 1080,
    ) -> list[Path]:
        """Renderuje każdą stronę pobranego pliku PDF do `slide_01.png`, `slide_02.png` itd. w docelowej rozdzielczości."""
        import fitz

        output_dir.mkdir(parents=True, exist_ok=True)
        paths: list[Path] = []
        with fitz.open(str(pdf_path)) as doc:
            for idx, pdf_page in enumerate(doc, start=1):
                rect = pdf_page.rect
                scale_x = width / max(1.0, float(rect.width))
                scale_y = height / max(1.0, float(rect.height))
                scale = min(scale_x, scale_y)
                mat = fitz.Matrix(scale, scale)
                pix = pdf_page.get_pixmap(matrix=mat, alpha=False)
                out_path = output_dir / f"slide_{idx:02d}.png"
                pix.save(str(out_path))
                paths.append(out_path)
        return paths

    @staticmethod
    def extract_pdf_page_titles(pdf_path: Path) -> list[str]:
        """Wyciąga krótki nagłówek/tytuł z każdej strony pobranego PDF (`page.get_text()`)."""
        import fitz

        titles: list[str] = []
        with fitz.open(str(pdf_path)) as doc:
            for idx, pdf_page in enumerate(doc, start=1):
                raw = (pdf_page.get_text("text") or "").strip()
                first_line = next((ln.strip() for ln in raw.splitlines() if ln.strip()), "")
                clean_title = re.sub(r"\s+", " ", first_line)[:80].strip()
                titles.append(clean_title or f"Slajd {idx}")
        return titles

    @staticmethod
    def extract_pdf_page_texts(pdf_path: Path) -> list[str]:
        """Wyciąga pełny oczyszczony tekst z każdej strony PDF (`page.get_text()`) jako realny fallback narracji."""
        import fitz

        texts: list[str] = []
        with fitz.open(str(pdf_path)) as doc:
            for pdf_page in doc:
                raw = (pdf_page.get_text("text") or "").strip()
                cleaned = re.sub(r"\s+", " ", raw).strip()
                texts.append(cleaned)
        return texts

    async def _download_pdf_and_render(
        self,
        page: Any,
        click_target: Any,
        output_dir: Path,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[list[Path], list[str], list[str]]:
        """Klika element pobierania z `expect_download(timeout=30000)` i renderuje strony PDF do PNG 1920x1080."""
        await click_target.scroll_into_view_if_needed()
        async with page.expect_download(timeout=30000) as dl_info:
            await click_target.click()
        download = await dl_info.value
        pdf_path = output_dir / "slide_deck.pdf"
        await download.save_as(str(pdf_path))
        pdf_paths = self.render_pdf_to_pngs(pdf_path, output_dir, width=1920, height=1080)
        if not pdf_paths:
            raise RuntimeError("Pobrany plik PDF nie zawiera żadnych stron.")
        if log_cb:
            log_cb(f"[NotebookLM] Pobrano PDF ({len(pdf_paths)} stron) — renderuję slajdy PNG...")
        page_titles = self.extract_pdf_page_titles(pdf_path)
        page_texts = self.extract_pdf_page_texts(pdf_path)
        return pdf_paths, page_titles, page_texts

    async def _inspect_studio_header_buttons(self, page: Any) -> list[str]:
        """Zwraca etykiety przycisków widocznych w górnym pasku prawej połowy ekranu (Studio)."""
        try:
            return await page.evaluate(
                """() => {
                    const halfW = window.innerWidth * 0.5;
                    return Array.from(document.querySelectorAll('button, [role="button"]'))
                        .filter(el => {
                            const r = el.getBoundingClientRect();
                            return r.width > 0 && r.height > 0 && r.x > halfW && r.y < 240;
                        })
                        .map(el => (el.getAttribute('aria-label') || el.getAttribute('mattooltip') || el.innerText || '').trim())
                        .filter(Boolean)
                        .slice(0, 12);
                }"""
            )
        except Exception:
            return []

    async def _export_slides_to_png(
        self,
        page: Any,
        output_dir: Path,
        width: int,
        height: int,
        log_cb: Callable[[str], None] | None,
    ) -> tuple[list[Path], list[str], list[str]]:
        """Eksportuje slajdy do PNG: Metoda A (Download PDF lub menu ⋮ -> PDF + PyMuPDF) oraz Metoda B (screenshot Studio)."""
        # Metoda A1: przycisk Download / Pobierz bezpośrednio w górnym pasku prawej połowy ekranu (Studio)
        download_btn = await self._find_right_half_download_button(page)
        try:
            if download_btn is not None:
                if log_cb:
                    log_cb("[NotebookLM] Próba eksportu PDF przez przycisk Download/Pobierz w nagłówku Studio...")
                return await self._download_pdf_and_render(page, download_btn, output_dir, log_cb)

            # Metoda A2: menu trzech kropek ⋮ (more_vert) w prawej połowie ekranu -> Download / Pobierz
            half_w = await page.evaluate("() => window.innerWidth * 0.5")
            more_candidates = page.locator(
                'button:has(mat-icon:has-text("more_vert")), '
                'button[aria-label*="More" i], '
                'button[aria-label*="Więcej" i]'
            )
            more_btn = None
            m_count = await more_candidates.count()
            for i in range(m_count - 1, -1, -1):
                cand = more_candidates.nth(i)
                try:
                    if not await cand.is_visible():
                        continue
                    box = await cand.bounding_box()
                    if box and box["x"] > half_w:
                        more_btn = cand
                        break
                except Exception:
                    continue

            if more_btn is not None:
                if log_cb:
                    log_cb("[NotebookLM] Brak bezpośredniego przycisku Download — otwieram menu ⋮ (more_vert) w Studio...")
                await more_btn.click()
                await page.wait_for_timeout(600)
                menu_dl = page.locator(
                    '[role="menuitem"]:has-text("Download"), '
                    '[role="menuitem"]:has-text("Pobierz"), '
                    'button:has-text("Download"), '
                    'button:has-text("Pobierz")'
                ).first
                if await menu_dl.count() > 0 and await menu_dl.is_visible():
                    return await self._download_pdf_and_render(page, menu_dl, output_dir, log_cb)

            header_buttons = await self._inspect_studio_header_buttons(page)
            if log_cb:
                log_cb(
                    f"[NotebookLM] Nie znaleziono opcji Download PDF (przyciski w górnym pasku Studio: {header_buttons}) "
                    "— przechodzę do Metody B (screenshot slajdów Studio)..."
                )
        except Exception as exc:
            header_buttons = await self._inspect_studio_header_buttons(page)
            if log_cb:
                log_cb(
                    f"[NotebookLM] Eksport PDF nie powiódł się ({exc}). "
                    f"Przyciski wykryte w górnym pasku Studio: {header_buttons} — przechodzę do Metody B (screenshot slajdów Studio)..."
                )

        # Metoda B (fallback): oznacz wszystkie widoczne obrazy/canvas slajdów (>=180px) w prawej połowie Studio
        tagged_count: int = await page.evaluate(
            """() => {
                const rightThreshold = window.innerWidth * 0.45;
                document.querySelectorAll('[data-nlm-slide-idx]').forEach(el => el.removeAttribute('data-nlm-slide-idx'));
                const media = Array.from(document.querySelectorAll('img, canvas'));
                let idx = 0;
                for (const el of media) {
                    const rect = el.getBoundingClientRect();
                    if (rect.x < rightThreshold || rect.width < 180 || rect.height < 90) continue;
                    const style = window.getComputedStyle(el);
                    if (style.visibility === 'hidden' || style.display === 'none') continue;
                    idx += 1;
                    el.setAttribute('data-nlm-slide-idx', String(idx));
                }
                return idx;
            }"""
        )

        paths: list[Path] = []
        titles: list[str] = []
        texts: list[str] = []
        if tagged_count > 0:
            for idx in range(1, tagged_count + 1):
                slide_el = page.locator(f'[data-nlm-slide-idx="{idx}"]').first
                png_path = output_dir / f"slide_{idx:02d}.png"
                try:
                    await slide_el.scroll_into_view_if_needed()
                    await page.wait_for_timeout(300)
                    await slide_el.screenshot(path=str(png_path))
                    paths.append(png_path)
                    titles.append(f"Slajd {idx}")
                    texts.append("")
                    if log_cb:
                        log_cb(f"[NotebookLM] Zapisano slajd {png_path.name} (screenshot elementu Studio).")
                except Exception:
                    pass
            if paths:
                return paths, titles, texts

        raise RuntimeError(
            "Nie udało się pobrać pliku PDF ani wyrenderować rzeczywistych slajdów PNG z NotebookLM (brak cichego fallbacku)."
        )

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
