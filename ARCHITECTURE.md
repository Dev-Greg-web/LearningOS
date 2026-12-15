# Learning OS / AI Video Factory — Architektura Techniczna

> Mapa modularnej architektury projektu (wzorzec **Cienka Fasada + Podpakiet**, docelowy rozmiar plików **~150–350 linii**, uruchamianie jedną komendą `python main.py` bez bundlerów).

---

## 1. Zasady Architektury

1. **Jedna komenda startowa (`python main.py`)**: brak Vite/Webpack/npm — backend FastAPI + `Jinja2Templates` serwuje podzielone szablony HTML, CSS i klasyczne skrypty JS (`<script defer src="/static/js/...">` bez `type="module"`).
2. **Wzorzec „Cienka Fasada + Podpakiet”**: główne punkty wejścia (`main.py`, `pipeline.py`, `engines/gemini_web_bot.py`, `engines/visual/notebooklm_engine.py`, `engines/learning_os/notebook_manager_service.py`, `engines/learning_os/canva_bulk_service.py`, `engines/sources/source_loader.py`, `engines/canva/canva_client.py`) pozostają cienkimi fasadami re-eksportującymi klasy/funkcje z uporządkowanych podpakietów. Dzięki temu `EngineRegistry.discover()` (`pkgutil`), istniejące importy i testy zachowują 100% kompatybilności wstecznej.
3. **Izolacja domen i brak przerośniętych monolitów**: każdy moduł backendu i frontendu ma pojedynczą odpowiedzialność i mieści się w limicie ~150–350 linii (maks. ~400 linii).
4. **Uniwersalny standard MP4 (`ensure_universal_mp4`)**: wszystkie eksporty wideo (**AI Video Factory**, **Slide Deck**, **Audio/Video Overview**) kodowane są jako `libx264` (`yuv420p`, stałe CFR, `+faststart`) oraz `aac` (`aac_low`, `48000 Hz`, Stereo `2 ch`, `192k`) dla pełnej zgodności z DaVinci Resolve, Premiere Pro i VS Code.

---

## 2. Struktura Katalogów

```text
VideoFactory/
├── AGENTRULES.md                         # Twarde reguły projektu (limit ≤ 300 L, ścieżki, docstringi, FFmpeg)
├── ARCHITECTURE.md                       # Niniejsza dokumentacja architektury
├── config.json                           # Centralna konfiguracja aplikacji i silników
├── config_loader.py                      # Bezpieczne ładowanie i zapisywanie config.json
├── main.py                               # Cienki punkt wejścia FastAPI, statyki i baner LAN (110 L)
├── pipeline.py                           # Cienka fasada -> pipeline_pkg.VideoPipelineManager (19 L)
├── requirements.txt                      # Zależności Pythona
├── assets/voice_previews/                # Trwały cache próbek WAV lektorów (> 4096 B, raz na zawsze)
├── data/notebooks_cache.json             # Trwały cache listy notatników NotebookLM (auto-load 0 ms)
├── data/tts_cache/                       # Trwały cache MP3 wymowy angielskiej (SHA-256, edge-tts)
│
├── database/                             # Centralna trwała baza danych SQLite (data/learning_os.db, WAL)
│   ├── __init__.py                       # Cienka fasada pakietu database/ (34 L)
│   ├── connection.py                     # Połączenie WAL, init_db(), dzienny backup do data/backups/ (102 L)
│   ├── book_repository.py                # Repozytorium CRUD: książki PDF i notatki per strona (127 L)
│   ├── repositories.py                   # Repozytoria CRUD: Flashcard, DeskDash, CanvaQueue (156 L)
│   └── migrations.py                     # Idempotentny importer z JSON do SQLite przy starcie (72 L)
├── routers/                              # Modułowe routery FastAPI
│   ├── __init__.py                       # Eksport routerów domenowych
│   ├── auth.py                           # /login, /api/auth/login, /api/auth/logout, rate limiting i sesja HttpOnly (~135 L)
│   ├── dependencies.py                   # Współdzielone singletony, TEMPLATES, detect_lan_ip()
│   ├── system.py                         # /, /api/health, /api/config, /api/open-google-login, /api/reset-bot
│   ├── video_factory.py                  # /api/engines, /api/start, /api/jobs, SSE /api/jobs/{id}/events
│   ├── sources.py                        # /api/sources/* (pliki, folder Brain, linki YouTube/WWW)
│   ├── voices.py                         # /api/voices/* (katalog VoiceStudio, podglądy WAV, klonowanie)
│   ├── subtitles.py                      # /api/subtitles/* (fonty, presety, Pro Engine HTML5/CSS preview)
│   ├── canva.py                          # /api/canva/* (OAuth 2.0 PKCE, callback, szablony, autofill)
│   ├── canva_bulk.py                     # /api/canva-bulk/* (auto-unzip .zip, kolejka YouTube 18:00)
│   ├── desk_dash.py                      # /api/desk-dash/* (konfiguracja, zestawy, Ghost Run)
│   ├── fiszki.py                         # /api/fiszki/* (talie fiszek i postęp Spaced Repetition w SQLite) (89 L)
│   ├── google_oauth.py                   # /api/google/* (chmurowe OAuth 2.0 per user_id: GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET)
│   ├── book_reader.py                    # /api/books/* (upload PDF, zakładka postępu, notatki per strona) (155 L)
│   ├── learning_tts.py                   # /api/learning/tts (edge-tts + cache SHA-256 MP3) (57 L)
│   ├── notebook_manager.py               # /api/notebook-manager/* (notatniki, czat, Mapa Myśli v2)
│   └── notebook_manager_artifacts.py     # /api/notebook-manager/artifacts/* (Studio, kosz, MP4, Magic Layers)
│
├── pipeline_pkg/                         # Orkiestrator AI Video Factory
│   ├── __init__.py
│   ├── manager.py                        # VideoPipelineManager łączący mixiny
│   ├── job_launcher.py                   # create_auto_job, resume_job, create_job
│   ├── job_runner.py                     # Pętle zadań _run_auto_job i _run_single_job
│   ├── source_renderer.py                # _render_one_source (wizualizacje -> Canva -> TTS -> FFmpeg)
│   ├── comic_renderer.py                 # Kadry komiksowe i wielogłosowa synteza kwestii WAV
│   ├── canva_assets_helper.py            # Wykresy/tabele i miniatury Canva Autofill
│   ├── sse_broker.py                     # Subskrypcje SSE, anulowanie i historia zadań
│   └── helpers.py                        # Ścieżki robocze, slugi, URL /temp/, podmiana B-Roll
│
├── templates/                            # Szablony Jinja2 serwowane przez FastAPI (zero bundlera)
│   ├── index.html                        # Główny szkielet Learning OS + ładowanie skryptów defer (116 L)
│   ├── login.html                        # Ekran logowania Learning OS (Cyber-Glass, Ambient Glow, oczko hasła) (145 L)
│   └── partials/                         # Wydzielone widoki i modale
│       ├── sidebar.html                  # Pasek nawigacji modułów Learning OS + przycisk Wyloguj się (~171 L)
│       ├── home_dashboard.html           # Ekran startowy Home Dashboard + statystyki sesji (224 L)
│       ├── fiszki.html                   # Moduł Fiszki: menedżer CSV, akcent UK/US, EN↔PL (118 L)
│       ├── fiszki_standard.html          # Tryb Standardowy: karta 3D Flip + Podsumowanie/Pętla (149 L)
│       ├── fiszki_shock.html             # Tryb Shock Learning: 3-etapowy sprint + Cofnij + TTS (174 L)
│       ├── fiszki_prompt_modal.html      # Modal z promptem AI do CSV i szybkim wklejaniem (46 L)
│       ├── vf_studio.html                # AI Video Factory: Studio (5 zakładek: Projekt, Lektor, Napisy, Przejścia, Muzyka)
│       ├── vf_studio_local_sources.html  # Karta lokalnych źródeł (pliki, folder, URL)
│       ├── vf_studio_voices.html         # Zakładka 2: Selektor i kreator lektorów VoiceStudio
│       ├── vf_studio_subtitles.html      # Zakładka 3: Kontener konfiguratora napisów
│       ├── vf_studio_subtitles_preview.html       # Podgląd Live 1:1 napisów + presety
│       ├── vf_studio_subtitles_text_shading.html  # Typografia, gradienty, Glow, Active Word Pill
│       ├── vf_studio_subtitles_layout_anim.html   # Pozycjonowanie, 18 animacji i edytor Beziera
│       ├── vf_studio_transitions.html    # Zakładka 4. Przejścia: Smart Auto-Transitions, per-para i podgląd live
│       ├── vf_studio_music.html          # Zakładka 5. Muzyka & Audio: odsłuch, Audio Ducking i generator WAV
│       ├── vf_gallery_settings.html      # Galeria wyjściowych MP4 + ustawienia + integracja Canva
│       ├── vf_render_drawer.html         # Szuflada postępu, podglądu na żywo i logów SSE
│       ├── notebook_manager.html         # Widok główny Notebook Managera (Studio, Czat, Mapa Myśli v2)
│       ├── nm_modals.html                # Modale tworzenia notatnika, konfiguratory Studio i Magic Layers
│       ├── desk_dash.html                # Integracja i panel konfiguracyjny Desk Dash
│       ├── canva_bulk.html               # Moduł Canva Bulk Create + kolejka YouTube 18:00
│       ├── book_reader.html              # Moduł Book Reader 3D (PDF.js + przewracanie 3D + notatki)
│       └── soon_module.html              # Ekran modułów planowanych (Flashcards / VoiceStudio)
│
├── static/
│   ├── sw.js                             # Service Worker: cache Stale-While-Revalidate dla /static/*, Network-Only dla /api/*
│   ├── css/
│   │   ├── app.css                       # Style bazowe Learning OS, przejść i edytora napisów
│   │   ├── login.css                     # Style ekranu logowania (Ambient Mesh Glow, gradient border, shimmer) (130 L)
│   │   ├── theme_cosmic.css              # Motyw Luminous Neon Aurora + Obsidian Glass (260 L)
│   │   ├── theme_aurora_views.css        # Nadpisania Neon Aurora dla zakładek poza Desk Dash (114 L)
│   │   ├── fiszki.css                    # Style 3D Flip (backface-visibility), Shock Stepper (120 L)
│   │   ├── mobile_perf.css               # Optymalizacja GPU 60 FPS dla urządzeń mobilnych (<= 768px)
│   │   ├── tailwind.min.css              # Prekompilowany, zminifikowany CSS Tailwind (zero CDN runtime)
│   │   └── book_reader.css               # Style sceny 3D książki, animacji przewracania i panelu notatek
│   └── js/
│       ├── main.js                       # Punkt startowy inicjalizujący wszystkie moduły po DOMContentLoaded
│       ├── core/                         # Stan globalny, nawigacja, efekty dźwiękowe, SSE Drawer
│       │   ├── state.js
│       │   ├── lazy_loader.js            # Leniwe ładowanie skryptów modułów na żądanie z cache
│       │   ├── navigation.js             # Nawigacja modułów Learning OS i zakładek (182 L)
│       │   ├── sound_fx.js
│       │   └── sse_drawer.js
│       ├── vf/                           # Logika AI Video Factory
│       │   ├── styles_config.js          # Style wizualne i dynamiczne pola silników
│       │   ├── project_sources.js        # Źródła lokalne, B-Roll i start pipeline'u
│       │   ├── transitions.js            # Biblioteka 25 przejść + Auto, konfigurator per-para i podgląd
│       │   ├── music_audio.js            # Zakładka 5: odsłuch muzyki, Audio Ducking i generator presetów WAV
│       │   ├── voices.js                 # Lista, kategorie i podgląd próbek VoiceStudio
│       │   ├── voices_actions.js         # Klonowanie/projektowanie głosów i synchronizacja
│       │   ├── comic_cast.js             # Obsada ról komiksu, edytor kwestii i przycisk „Generuj film z komiksu”
│       │   ├── subtitles_init.js         # Inicjalizacja kontrolerów napisów i fontów własnych
│       │   ├── subtitles_presets.js      # Zapis, odczyt i usuwanie presetów napisów
│       │   ├── subtitles_controls.js     # Zbieranie stanu i wiązanie kontrolek napisów
│       │   ├── subtitles_preview.js      # Render Live Preview 1:1 HTML5/CSS w przeglądarce
│       │   ├── subtitles_spline.js       # Edytor krzywej Beziera i podgląd animacji
│       │   └── gallery_settings.js       # Galeria wideo, ustawienia i Canva OAuth
│       ├── modules/                      # Moduły Learning OS poza Notebook Managerem
│       │   ├── desk_dash.js
│       │   ├── canva_bulk.js
│       │   ├── fiszki_csv.js             # Parser CSV (,/;), prompt AI, talia C1, localStorage (247 L)
│       │   ├── fiszki_history.js         # Stos Cofnij (Standard/Triage/Sprint) + helpery (72 L)
│       │   ├── fiszki_engine.js          # Maszyna stanów Fiszek & pętli powtórek/Shock (285 L)
│       │   ├── fiszki_tts.js             # Kontroler TTS (edge-tts API + cache + speechSynthesis) (137 L)
│       │   ├── fiszki_decks_ui.js        # Lista talii, upload CSV i modal promptu AI (130 L)
│       │   ├── fiszki_shock_ui.js        # Renderer i zdarzenia Shock Learning + TTS + timer (164 L)
│       │   └── fiszki_ui.js              # Kontroler UI Fiszek, 3D Flip, Podsumowanie i skróty (283 L)
│       ├── reader/                       # Moduł Book Reader 3D (PDF.js + 3D Page Turn + notatki)
│       │   ├── pdf_bridge.js             # Leniwe ładowanie PDF.js + cache IndexedDB
│       │   ├── page_flip_3d.js           # Silnik przewracania 3D + wirtualizacja Canvas (3 strony)
│       │   ├── notes_panel.js            # Notatki per strona, spis stron i eksport do Fiszek
│       │   ├── workbook_store.js         # Stan adnotacji, historia Undo/Redo, schowek i sync
│       │   ├── workbook_typography.js    # Silnik typograficzny V3 (metryki, auto-fit, High-DPI text canvas)
│       │   ├── workbook_line_fit.js      # Wykrywanie linijek (geometria PDF + skan) i auto-fit tekstu
│       │   ├── workbook_notes_ui.js      # Zaawansowane notatki samoprzylepne (formatowanie, ukrywanie)
│       │   ├── workbook_flashcards.js    # Fiszki 3D z powtórkami interwałowymi (SM-2) i trybem nauki
│       │   ├── workbook_render.js        # Renderer SVG/HTML (pióro, kształty, marker, tekst, uchwyty)
│       │   ├── book_workbook.js          # Kontroler Smart Workbook Pro, pasek kontekstowy, skróty
│       │   └── book_reader.js            # Kontroler główny, zakładka i pasek postępu
│       └── nm/                           # Logika Notebook Managera v4–v7
│           ├── state.js
│           ├── workspace.js              # Lista notatników, źródeł, synchronizacja i czat NLM
│           ├── studio_config.js          # Konfiguratory Studio (Audio/Video/Infografika/Slide Deck)
│           ├── studio_events.js          # Kolejka zadań Studio, kosz trwały i filtry
│           ├── mindmap_v2.js             # Interaktywna Mapa Myśli v2 (statusy, wyszukiwanie, eksport)
│           ├── node_actions.js           # Akcje na węzłach Mapy Myśli v2 i TapNote
│           ├── artifact_viewers.js       # Router otwierania wygenerowanych artefaktów
│           ├── viewer_audio_video.js     # Odtwarzacz Audio/Video Overview + eksport do Video Factory
│           ├── viewer_timeline_quiz.js   # Oś Czasu, Przyczyna→Skutek i Quiz
│           ├── viewer_slide_deck.js      # Slide Deck v2.0 (Panel Prezentera, eksport MP4/Video Factory)
│           ├── viewer_comic.js           # Czytnik Komiksu + 1-Click eksport wielogłosowy do Video Factory
│           └── viewer_infographic_report.js # Raport v2.0 (Highlight Menu) i Magic Layers Infografik
│
└── engines/                              # Silniki i serwisy domenowe
    ├── __init__.py
    ├── base.py                           # Kontrakty BaseVisualEngine, BaseAudioEngine, VisualAsset, AudioAsset
    ├── engine_registry.py                # Automatyczne odkrywanie silników (pkgutil.iter_modules)
    ├── source_finder.py                  # Inteligentny dobór źródeł web/YouTube
    ├── transition_timing.py              # Obliczanie nakładek czasowych przejść xfade
    ├── gemini_web_bot.py                 # Cienka fasada -> engines.gemini_bot
    ├── gemini_bot/                       # Automatyzacja gemini.google.com + CDP Chrome Lock
    │   ├── __init__.py
    │   ├── bot.py                        # Klasa GeminiWebBot łącząca mixiny
    │   ├── browser_driver.py             # launch_visible_chrome, live_preview_stream, status sesji
    │   ├── chat_helpers.py               # Wysyłanie promptów, dobór modelu i obsługa Research
    │   ├── response_reader.py            # Oczekiwanie na pełną odpowiedź i detekcja odmów NLM
    │   ├── json_parser.py                # Ekstrakcja czystego JSON batch z odpowiedzi Gemini
    │   └── prompts.py                    # Szablony promptów scenariuszy i notatników
    ├── audio/
    │   ├── __init__.py
    │   ├── music_synth.py                # Syntezator 5 wielowarstwowych presetów WAV 48kHz (NumPy, bez AI)
    │   ├── voicestudio_engine.py         # VoiceStudioAudioEngine (CLI speak + fallback edge-tts)
    │   ├── voicestudio_parsers.py        # Parsery JSON/TSV CLI i rozwiązywanie ID lektora
    │   ├── voices_catalog.py             # Scalanie profili, cache próbek WAV, klonowanie
    │   └── voices_defaults.py            # Domyślne polskie profile katalogu VOICE_CATALOG
    ├── visual/
    │   ├── __init__.py
    │   ├── tailwind_engine.py            # Renderowanie szablonów HTML + Tailwind CSS do PNG
    │   ├── comfyui_engine.py             # Klient lokalnego ComfyUI Desktop API (Flux)
    │   ├── notebooklm_engine.py          # Cienka fasada -> engines.visual.notebooklm
    │   └── notebooklm/                   # Automatyzacja Google NotebookLM Studio
    │       ├── __init__.py
    │       ├── engine.py                 # NotebookLMVisualEngine + render_slides()
    │       ├── styles.py                 # 26 stylów wizualnych i kompozycja promptów Slide Deck
    │       ├── browser_session.py        # Zarządzanie kartami/profilem i limitem dziennym NLM
    │       ├── studio_automation.py      # Obsługa panelu Studio, pobieranie i generowanie
    │       ├── studio_modals.py          # Konfiguracja modala Slide Deck i weryfikacja startu
    │       ├── notebook_creator.py       # Tworzenie notatników Fast Research i z wklejonego tekstu
    │       └── extractors.py             # Konwersja PDF->PNG (PyMuPDF) i ekstrakcja narracji JSON
    ├── composer/
    │   ├── __init__.py
    │   ├── ffmpeg_composer.py            # FFmpegComposer (NVENC/libx264, Ken Burns, napisy, muzyka)
    │   ├── audio_mixer.py                # Wykrywanie FFmpeg/NVENC, Intro Swell, Fade-Out i audio ducking
    │   ├── smart_transitions.py          # Lokalny silnik heurystyczny Smart Auto-Transitions (bez AI, PIL)
    │   ├── srt_builder.py                # Generowanie .srt i walidacja segmentów wideo
    │   ├── transitions_renderer.py       # Składanie przejść xfade (biblioteka 25 przejść)
    │   ├── video_composer.py             # Główna logika compose()
    │   └── universal_media.py            # ensure_universal_mp4 (H.264 yuv420p + AAC-LC 48kHz Stereo)
    ├── subtitles/
    │   ├── __init__.py
    │   ├── ass_generator.py              # AssSubtitleGenerator (ASS UTF-8 + Karaoke)
    │   ├── models.py                     # SubtitleStyleConfig, kolory ASS, poprawa polskich sierotek
    │   ├── presets.py                    # 5 presetów wbudowanych + SubtitlePresetStore
    │   ├── pro_renderer.py               # ProSubtitleRenderer (Playwright RGBA overlay .mov)
    │   ├── pro_timeline.py               # Budowa klatek czasowych słów/fraz
    │   └── pro_html_template.py          # Dokument HTML5/CSS 1:1 (Live Preview == Overlay)
    ├── sources/
    │   ├── __init__.py
    │   ├── source_loader.py              # Cienka fasada -> engines.sources.loader_pkg
    │   └── loader_pkg/
    │       ├── __init__.py
    │       ├── models.py                 # Model SourceItem i stałe rozszerzeń
    │       ├── doc_parsers.py            # PDF, DOCX, TXT/MD/RTF, XLSX/CSV, PPTX
    │       ├── media_web_parsers.py      # Obrazy, audio (Whisper), YouTube i artykuły WWW
    │       └── loader.py                 # SourceLoader agregujący pliki, foldery Brain i linki
    ├── canva/
    │   ├── __init__.py
    │   ├── canva_client.py               # CanvaClient (zapytania REST API + status połączenia)
    │   ├── canva_oauth.py                # OAuth 2.0 PKCE, rotacja tokenów, CanvaApiError
    │   └── autofill_service.py           # CanvaAutofillService (Brand Templates + eksport PNG)
    └── learning_os/
        ├── __init__.py
        ├── desk_dash_service.py          # DeskDashService (zestawy quizowe, Ghost Run, config)
        ├── learning_tts.py               # Serwis neuronowego TTS (edge-tts + SHA-256 data/tts_cache/) (132 L)
        ├── canva_bulk_service.py         # Cienka fasada -> engines.learning_os.canva_bulk
        ├── canva_bulk/
        │   ├── __init__.py
        │   ├── constants.py              # Szablony Canva Bulk i kalkulator slotów 18:00
        │   ├── service.py                # CanvaBulkService (stan kolejki, konfiguracja folderów)
        │   ├── zip_watcher.py            # Skanowanie .zip, auto-unzip do stagingu, pending_move
        │   └── youtube_uploader.py       # Pętla publikacji YouTube Studio CDP
        ├── notebook_manager_service.py   # Cienka fasada -> engines.learning_os.notebook_manager
        └── notebook_manager/
            ├── __init__.py
            ├── service.py                # NotebookManagerService łączący mixiny
            ├── constants.py              # Typy Studio, style Explainer i sanityzacja tytułów/opcji
            ├── cache_store.py            # Trwały cache JSON per notatnik + kosz i przywracanie
            ├── workspace_scraper.py      # Lista notatników, źródeł i pobieranie artefaktów Studio
            ├── chat_bridge.py            # Bezpośredni czat z aktywnym notatnikiem NLM + szybkie akcje
            ├── custom_generators.py      # Lokalne generatory Wersja własna (timeline, cause_effect, MP4)
            ├── mindmap_v2.py             # Mapa Myśli v2, statusy opanowania i auto-podsumowania TapNote
            ├── studio_dialogs.py         # Konfiguracja dialogów Studio (Audio/Video/Infografika/Slajdy)
            ├── studio_runner.py          # Uruchamianie zadań Studio w tle + konwersja MP4
            ├── pipelines.py              # Mosty Desk Dash <-> Mapa Myśli v2, Video Factory i Fiszki
            ├── infographic_magic.py      # Ekstrakcja Magic Layers (OCR + inpaint) i eksport do PDF
            ├── comic_processor.py        # Cienka fasada -> engines.learning_os.notebook_manager.comic
            └── comic/                    # Wielogłosowy parser komiksów (Comic-to-Video)
                ├── __init__.py
                ├── panel_vision.py       # Detekcja kadrów OpenCV i klasyfikacja ról (narrator / M / K)
                ├── text_ocr.py           # Polski OCR (winocr -> easyocr -> RapidOCR) i normalizacja TTS
                └── processor.py          # ComicProcessor (PDF/PNG -> Strona -> Kadr -> Kwestia)
```

---

## 3. Schemat Danych `batch.json`

Plik `batch.json` stanowi standardowy kontrakt wejściowy dla silników opartych o wsad (`tailwind`, `comfyui_flux`):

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
      "narration": "Tekst czytany przez lektora VoiceStudio i wyświetlany w napisach.",
      "flux_prompt": "Szczegółowy opis sceny w języku angielskim dla ComfyUI Flux"
    }
  ]
}
```

---

## 4. Kontrakty Klas Bazowych i Automatyczna Rejestracja (`engines/base.py`, `engines/engine_registry.py`)

- **`BaseVisualEngine`**: definiuje `engine_id`, `display_name`, `description`, `input_type` (`"batch_json" | "url"`), `supports_status_check`, `ui_fields` oraz metodę `async def render_slides(self, source, output_dir, aspect_ratio="16:9", log_cb=None) -> list[VisualAsset]`.
- **`BaseAudioEngine`**: definiuje `engine_id`, `display_name`, `description` oraz metodę `async def synthesize(self, text, output_path, voice=None, speed=1.0, log_cb=None) -> AudioAsset`.
- **`EngineRegistry.discover()`**: skanuje moduły w `engines/visual/` i `engines/audio/` przez `pkgutil.iter_modules` i rejestruje każdą podklasę pod jej `engine_id` (frontend pobiera je dynamicznie z `GET /api/engines`).

---

## 5. Główne Przepływy Danych w Learning OS

### 5.1 AI Video Factory (`pipeline_pkg/` + `/api/start`)
```text
[Tematy / Moje źródła (PDF, DOCX, XLSX, YouTube, WWW)]
        │
        ▼
[GeminiWebBot (engines/gemini_bot/)]
   ├── tailwind / comfyui_flux ──► scenariusze JSON (slajdy + narracja TTS)
   └── notebooklm              ──► notatnik NLM + Studio Slide Deck + narracja JSON
        │
        ▼
[Silnik Wizualny + opcjonalnie Canva Autofill] ──► VisualAsset[] (PNG + /temp/ podgląd SSE)
        │
        ▼
[VoiceStudioAudioEngine + Ducking]             ──► AudioAsset[] (WAV + dokładne czasy)
        │
        ▼
[AssSubtitleGenerator / ProSubtitleRenderer]   ──► napisy .ass / RGBA overlay .mov
        │
        ▼
[FFmpegComposer + 25 przejść xfade]            ──► output/<temat>_<job_id>.mp4 (H.264 + AAC-LC 48kHz)
```

### 5.2 Notebook Manager ↔ Mapa Myśli v2 ↔ Desk Dash ↔ Video Factory
- **Studio NotebookLM + Kosz**: pobieranie rzeczywistych artefaktów z panelu Studio (`notebooklm`) oraz własnych generatorów lokalnych (`timeline`, `cause_effect` w trybie **Wersja własna**), trwałe usuwanie do kosza i przywracanie w cache JSON notatnika.
- **Raport v2.0 & Slide Deck v2.0**: *Highlight Menu* (wyjaśnienie na czacie, utworzenie fiszki, dodanie węzła na Mapę Myśli v2), Panel Prezentera z edycją tekstu/notatek oraz eksportem do AI Video Factory lub bezpośredniego `.mp4` z obsługą wybranych przejść i audio duckingu.
- **Auto-Sync Desk Dash**: błędy popełnione w biegu Desk Dash aktualizują status pojęć na Mapie Myśli v2 (`Do powtórki` / `Trudne`), a tryb **Ghost Run** zapisuje lokalnie przebieg najlepszego czasu przejścia.
- **Canva Bulk Create**: skanowanie paczek `.zip` z folderu pobierania, auto-unzip do `temp/canva_bulk_unzipped`, zatwierdzanie przenosin oraz automatyczne planowanie publikacji YouTube na kolejne wolne sloty o `18:00`.

### 5.3 Fiszki (Flashcards) & Shock Learning (`fiszki_*.js` + `partials/fiszki*.html`)
- **Kontrakt CSV (UTF-8, `,` lub `;`, pola w `"..."`, opcjonalny nagłówek)**: dokładne 7 kolumn `word,phonetic,translation_pl,usage_tip_pl,example_en,example_pl,hint_pl`.
- **Trwałość lokalna (`localStorage`)**: klucz `learning_os_flashcards_decks_v1` przechowuje tablicę talii użytkownika obok wbudowanej talii startowej `starter-c1-adjectives` (5 przymiotników C1).
- **Przełącznik kierunku (`EN -> PL` / `PL -> EN`)**: w trybie `EN -> PL` przód prezentuje słówko angielskie, fonetykę i przyciski wymowy (`1.0x` / `0.75x`); w trybie `PL -> EN` przód prezentuje tłumaczenie PL i wskazówkę „kiedy użyć”.
- **Neuronowa wymowa angielska (`POST /api/learning/tts` + `GET /api/learning/tts/cache/{filename}`)**:
  - Backend (`engines/learning_os/learning_tts.py`) korzysta z darmowych głosów Microsoft Neural (`en-GB-SoniaNeural` UK oraz `en-US-AndrewNeural` US) bez kluczy API.
  - Klucz cache: `SHA-256(f"{voice}:{speed:.2f}:{normalized_text}")` zapisywany w `data/tts_cache/<hash>.mp3` (ponowne odtworzenia serwowane natychmiast z dysku z `Cache-Control: immutable`).
  - **Fallback offline**: gdy `edge-tts` nie jest dostępny lub brak sieci, endpoint zwraca `{ ok: false, fallback: true }`, a `fiszki_tts.js` płynnie przełącza się na `window.speechSynthesis` (dobór głosu `en-GB` / `en-US`), zatrzymując poprzednie audio przed startem kolejnego.
- **Cofnij fiszkę (`fiszki_history.js`)**: stosy historii (`stdHistory`, `triageHistory`, `sprintHistory`) pozwalają cofnąć ostatnią ocenę (`← Cofnij` / `Backspace` / `Z` / `ArrowUp`) w Trybie Standardowym, Etapie 1 i Etapie 3 Shock Learning z przywróceniem liczników, statusu karty i nieodwróconej karty.
- **Iteracyjna pętla podsumowania sesji (`stdStatuses` + `restartStandardNeedsReview`)**: po przejściu całej kolejki (`stdIndex >= stdQueue.length`) ekran podsumowania wyświetla pasek opanowania, listę słówek `needs_review` oraz akcje: *Powtórz tylko zaznaczone do powtórki (X)* (filtruje `stdQueue` wyłącznie do `needs_review` w kolejnych rundach aż do `0`), *Powtórz całość od nowa* (z opcją *Shuffle*) oraz *Odwróć kierunek i powtórz*.
- **Przepływ 3 etapów Shock Learning (`shockStage: 1 -> 2 -> 3 -> 'done'`)**:
  1. **Etap 1 — Szybki Skan (Triage)**: podział talii na *Pewniaki (Znam)* oraz *Czarna magia (Do nauki)*.
  2. **Etap 2 — Shock Context / Story Builder**: zbiorczy widok trudnych słówek, edytor własnej scenki oraz generator mini-promptu na 4-zdaniową absurdalną historyjkę.
  3. **Etap 3 — Odwrócony Sprint (`PL -> EN` Boss Fight)**: wymuszony kierunek `PL -> EN` wyłącznie na trudnych słówkach; błędne odpowiedzi wracają na koniec `sprintQueue`, aż licznik spadnie do `0`.

---

## 6. Aktualny Etap Budowy i Roadmapa

- **Ukończone**: AI Video Factory (Studio, Galeria, Ustawienia, Pro Subtitles, Canva Autofill), Notebook Manager v4–v7 (Mapa Myśli v2, Komiksy, Slide Deck v2.0), Desk Dash, Canva Bulk Create, motyw **Luminous Neon Aurora + Obsidian Glass** oraz moduł **Fiszki (CSV + Prompt AI + EN↔PL + 3-etapowy Shock Learning)**.
- **Kolejne kroki**: opcjonalna synchronizacja talii Fiszek z backendem JSON/SQLite oraz bezpośredni eksport węzłów Mapy Myśli v2 do nowej talii Fiszek.

---

## 7. Jak Dodać Nowy Silnik lub Router

1. **Nowy silnik wizualny/audio**: utwórz plik w `engines/visual/` lub `engines/audio/` z wymaganym 4-sekcyjnym docstringiem modułowym (`Cel pliku`, `Format danych wejściowych`, `Format danych wyjściowych`, `Klucze używane z config.json`) i klasą dziedziczącą po `BaseVisualEngine` lub `BaseAudioEngine`. `EngineRegistry` zarejestruje go automatycznie.
2. **Nowy endpoint**: dodaj trasę we właściwym pliku w `routers/` (lub utwórz nowy mały router i podepnij go w `routers/__init__.py` oraz `main.py`).
3. **Nowy widok UI**: utwórz partial w `templates/partials/`, włącz go w `templates/index.html` przez `{% include %}` oraz dodaj skrypt JS w `static/js/modules/` podpięty w `templates/index.html` jako `<script defer src="..."></script>`.


---

## 8. Konfiguracja Vercel i Optymalizacje Wydajności

- **`vercel.json` (23 L)**: region `fra1` (Frankfurt, EU) dla minimalnego TTFB oraz nagłówki `Cache-Control: public, max-age=31536000, immutable` dla `/static/(.*)` i zasobów `.woff2`, `.webp`, `.avif`, `.svg`.
- **Optymalizacja GPU (`static/css/login.css`, 139 L)**: zastąpienie ciężkiego `filter: blur(110px)` na animowanych kulach tła (`.orb`) miękkimi gradientami `radial-gradient(...)` oraz dodanie `will-change: transform; transform: translateZ(0)`.
- **Redukcja blokowania renderowania (`templates/index.html`, 118 L; `templates/login.html`, 157 L)**: atrybut `defer` na skrypcie `lucide@latest` oraz `preconnect` + `display=swap` dla Google Fonts.

### Hybrydowa Baza Danych (Neon.tech PostgreSQL + SQLite) & Tryb Cloud (`IS_VERCEL`)
- **`database/pg_adapter.py`**: lekki adapter `psycopg` (`PgConnection`, `is_postgres_enabled()`) tłumaczący zapytania `?` / `INSERT OR IGNORE` na składnię PostgreSQL z `sslmode=require`.
- **`database/connection.py`**: automatyczny wybór **Neon.tech PostgreSQL** (gdy ustawiono `DATABASE_URL`) lub lokalnego SQLite (`data/learning_os.db`, a na Vercel awaryjnie `/tmp/learning_os.db`).
- **`routers/system.py`**: flaga `IS_VERCEL` oraz lekki endpoint `GET /api/system/status` zwracający natychmiastowy status chmurowy (`cloud_disabled`, `neon_connected` / `sqlite_tmp`) bez odpytywania lokalnych portów.
- **`static/js/main.js`**: nieblokujące wywołanie `fetch('/api/system/status', { signal: AbortSignal.timeout(2500) })` przy starcie UI.

### Dedykowany Panel Super Administratora (`/admin`)
- **`routers/admin.py`**: chroniony serwerowo widok `GET /admin` oraz API `/api/admin/overview`, `/api/admin/users`, `/api/admin/users/{id}/reset-password`, `/api/admin/logs` z ochroną konta `id=1`.
- **`database/audit_log.py`**: repozytorium `AuditLogRepository` (`admin_audit_logs`) rejestrujące operacje na kontach i logowania.
- **`templates/admin.html` + `static/css/admin.css` + `static/js/admin_console.js`**: pełnoekranowe centrum dowodzenia (KPI, kreator kont z generatorem haseł i kafelkami modułów, wyszukiwarka/filtry kont, dziennik bezpieczeństwa).
- **Moduły uprawnień**: `ai_video_factory`, `fiszki`, `desk_dash`, `canva_bulk`, `notebook_manager` oraz `book_reader` (Book Reader 3D); administrator przydziela je przy tworzeniu i edycji konta. API czytnika wymaga sesji i uprawnienia, a książki oraz notatki są filtrowane po `user_id`.
- **Book Reader 3D**: `routers/book_reader.py`, `database/book_repository.py`, `database/book_schema.py`, `templates/partials/book_reader.html` i `static/js/reader/` obsługują PDF.js, zapis zakładki, notatki oraz interaktywny Smart Workbook (`book_workbook.js`: czyste wpisy tekstowe na papierze, rozmiary S/M/L, paleta kolorów, marker, zasłona, gumka, wycinek do fiszek i eksport PNG). Tymczasowe pliki PDF na Vercel trafiają do `/tmp/books/`.
