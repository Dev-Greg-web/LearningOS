# AI Video Factory — Architektura Techniczna

> Mapa projektu dla przyszłych rozszerzeń, utrzymania kontekstu i izolowanego dodawania nowych silników.

---

## 1. Struktura Katalogów

```
VideoFactory/
├── ARCHITECTURE.md                 # Niniejsza dokumentacja architektury
├── config.json                     # Centralna konfiguracja aplikacji i silników
├── config_loader.py                # Bezpieczne ładowanie i zapisywanie config.json
├── main.py                         # Serwer FastAPI, REST API, SSE i baner sieciowy LAN
├── pipeline.py                     # Orkiestrator potoku: Wizualizacje → Audio → SRT → FFmpeg
├── requirements.txt                # Zależności Pythona
├── engines/
│   ├── __init__.py
│   ├── base.py                     # Kontrakty abstrakcyjne (BaseVisualEngine, BaseAudioEngine) i modele Pydantic
│   ├── engine_registry.py          # Automatyczne wykrywanie i rejestracja silników (pkgutil)
│   ├── gemini_web_bot.py           # Automatyzacja gemini.google.com (JSON batch + @Gemini Notebook)
│   ├── audio/
│   │   ├── __init__.py
│   │   └── voicestudio_engine.py   # VoiceStudio (HTTP REST API / CLI / fallback mock WAV)
│   ├── visual/
│   │   ├── __init__.py
│   │   ├── tailwind_engine.py      # Renderowanie HTML + Tailwind CSS do PNG przez Playwright
│   │   ├── notebooklm_engine.py    # Automatyzacja NotebookLM Studio → Slide Deck + narracja JSON
│   │   └── comfyui_engine.py       # Klient lokalnego ComfyUI Desktop API (Flux workflow)
│   └── composer/
│       ├── __init__.py
│       └── ffmpeg_composer.py      # FFmpeg NVENC/libx264, Ken Burns, napisy SRT, podkład audio
├── templates_slides/
│   ├── stat.html                   # Szablon slajdu statystycznego (16:9 i 9:16)
│   ├── bullets.html                # Szablon slajdu z punktami (16:9 i 9:16)
│   └── quote.html                  # Szablon slajdu z cytatem (16:9 i 9:16)
├── workflows/
│   └── flux_workflow_api.json      # Graf API ComfyUI dla modelu Flux
├── sample_data/
│   └── sample_batch.json           # Przykładowy wsad 3 slajdów do szybkich testów
├── music/
│   └── ambient_studio.wav          # Przykładowy podkład muzyczny
├── static/
│   └── index.html                  # Responsywny interfejs webowy (Mobile-First, Dark Mode)
├── output/                         # Wyrenderowane pliki końcowe .mp4
├── temp/                           # Tymczasowe katalogi zadań i licznik limitu NLM
└── tests/
    └── test_factory.py             # Testy jednostkowe i integracyjne pytest
```

---

## 2. Schemat Danych `batch.json`

Plik `batch.json` stanowi standardowy kontrakt wejściowy dla silników opartych o wsad (`tailwind`, `comfyui`):

```json
{
  "project_title": "Nazwa projektu wideo",
  "language": "pl",
  "slides": [
    {
      "id": "slide_01",
      "template": "stat | bullets | quote",
      "title": "Nagłówek slajdu",
      "stat_value": "84%",
      "stat_label": "Krótki opis lub podtytuł statystyki",
      "bullets": ["Punkt 1", "Punkt 2", "Punkt 3"],
      "quote": "Treść cytatu dla szablonu quote",
      "author": "Autor cytatu",
      "accent_color": "#F59E0B",
      "narration": "Tekst czytany przez lektora VoiceStudio i wyświetlany w napisach SRT.",
      "flux_prompt": "Szczegółowy opis sceny w języku angielskim dla ComfyUI Flux"
    }
  ]
}
```

### Pola wymagane i opcjonalne:
- `project_title` (`str`): Nazwa projektu używana w nazwie pliku `.mp4`.
- `slides` (`list[SlideSpec]`): Minimum 1 slajd.
- `id` (`str`): Unikalny identyfikator slajdu (np. `slide_01`).
- `template` (`"stat" | "bullets" | "quote"`): Wybór szablonu HTML dla `tailwind_engine.py`.
- `narration` (`str`): Tekst lektora oraz źródło napisów `.srt`.
- `flux_prompt` (`str`): Prompt graficzny dla `comfyui_engine.py`.

---

## 3. Kontrakty Klas Bazowych (`engines/base.py`)

### `BaseVisualEngine`
Każdy silnik wizualny w `engines/visual/` dziedziczy po `BaseVisualEngine` i definiuje atrybuty klasy:
- `engine_id: str` — unikalny identyfikator (np. `"tailwind"`).
- `display_name: str` — nazwa widoczna w UI.
- `description: str` — zwięzły opis działania.
- `input_type: Literal["batch_json", "url"]` — typ formularza generowanego dynamicznie w UI.
- `supports_status_check: bool` — czy silnik udostępnia wskaźnik statusu online/limitu.
- `ui_fields: list[dict]` — metadane dodatkowych pól UI.

Wymagana metoda abstrakcyjna:
```python
async def render_slides(
    self,
    source: dict | str,
    output_dir: Path,
    aspect_ratio: str = "16:9",
    log_cb: Callable[[str], None] | None = None,
) -> list[VisualAsset]:
    ...
```

Opcjonalna metoda statusu:
```python
async def check_status(self) -> dict:
    # Zwraca np. {"online": True, "label": "Gotowy", "details": {...}}
```

### `BaseAudioEngine`
Każdy silnik audio w `engines/audio/` dziedziczy po `BaseAudioEngine` i definiuje:
- `engine_id: str`
- `display_name: str`
- `description: str`

Wymagana metoda abstrakcyjna:
```python
async def synthesize(
    self,
    text: str,
    output_path: Path,
    voice: str | None = None,
    speed: float = 1.0,
    log_cb: Callable[[str], None] | None = None,
) -> AudioAsset:
    ...
```

---

## 4. Automatyczna Rejestracja (`engines/engine_registry.py`)

`EngineRegistry.discover()` skanuje moduły w `engines/visual/` oraz `engines/audio/` za pomocą `pkgutil.iter_modules`. Każda konkretna podklasa `BaseVisualEngine` lub `BaseAudioEngine` zostaje automatycznie zarejestrowana pod swoim `engine_id`. Frontend pobiera listę silników z `GET /api/engines`, dzięki czemu **dodanie nowego silnika nie wymaga zmian w `main.py` ani w `static/index.html`**.

---

## 5. W pełni Automatyczny Przepływ Danych (`pipeline.py` + `POST /api/start`)

```
[Lista Tematów (1..50+ linii)]
        │
        ▼
[GeminiWebBot (./chrome_nlm_profile)]
   ├── Tryb tailwind / comfyui_flux ──► generate_batch_json(topics) ──► scenariusze JSON
   └── Tryb notebooklm              ──► create_notebook_with_sources(topic) ──► URL NLM
        │
        ▼
[Silnik Wizualny (BaseVisualEngine)] ──► lista VisualAsset (PNG + podgląd na żywo /temp/...)
        │
        ▼
[Silnik Audio (BaseAudioEngine)]     ──► lista AudioAsset (WAV + dokładny czas trwania)
        │
        ▼
[Generator Napisów (SRT)]            ──► plik subtitles.srt zsynchronizowany z AudioAsset
        │
        ▼
[FFmpeg Composer (NVENC / libx264)]  ──► Ken Burns + concat + muzyka z music/ + burn-in SRT
        │
        ▼
[output/<temat>_<job_id>.mp4] + postęp (X/Y tematów) i kolorowe logi SSE
```

---

## 6. Jak Dodać Nowy Silnik (W 1 Izolowanym Pliku)

1. Utwórz nowy plik w `engines/visual/moj_silnik.py` (lub `engines/audio/moj_lektor.py`).
2. Dodaj wymagany docstring modułowy na samej górze pliku (cel, wejście, wyjście, klucze `config.json`).
3. Utwórz klasę dziedziczącą po `BaseVisualEngine` (lub `BaseAudioEngine`), ustaw `engine_id`, `display_name`, `description`, `input_type` oraz zaimplementuj metodę `render_slides` (lub `synthesize`).
4. Opcjonalnie dodaj sekcję konfiguracji w `config.json`.
5. Zrestartuj `main.py` — `EngineRegistry` automatycznie wykryje nowy silnik i wystawi go w `/api/engines` oraz w interfejsie webowym.
