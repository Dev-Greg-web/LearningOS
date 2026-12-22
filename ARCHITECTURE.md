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
│   ├── book_reader.py                    # /api/books/* (upload PDF, zakładka postępu, notatki, eksport .md/.zip) (289 L)
│   ├── book_reader_export.py             # Eksport paczki .zip z notatkami Markdown (YAML + [[wikilinki]]) (83 L)
│   ├── book_reader_schemas.py            # Modele Pydantic żądań HTTP dla Book Reader 3D (55 L)
│   ├── book_reader_stream.py             # Strumieniowe serwowanie PDF z HTTP Range 206 / Accept-Ranges (108 L)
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
│       ├── book_reader.html              # Moduł Book Reader 3D (PDF.js + przewracanie 3D + notatki) (297 L)
│       ├── book_quick_capture.html       # Kompaktowy drawer Szybkiej notatki (.md) (35 L)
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
│   │   ├── book_reader.css               # Style sceny 3D książki, animacji przewracania i panelu notatek (232 L)
│   │   └── reader-mobile.css             # Responsywność mobile (<768px): 2-wierszowy header, Bottom Sheet (135 L)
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
│       │   ├── pdf_bridge.js             # Singleton PDF.js (timeout 12s), progresywne ładowanie i cache IDB (~250 L)
│       │   ├── page_flip_3d.js           # Silnik przewracania 3D + wirtualizacja Canvas (3 strony) + gesty (book_touch_gestures.js) (~272 L)
│       │   ├── book_reader_resize.js     # Debounced resize bez utraty fokusu edytora/notatek
│       │   ├── book_reader_progress.js   # Debounced postęp z migawką dla każdej książki
│       │   ├── second_brain_md.js        # Helper Second Brain: YAML frontmatter, [[wikilinki]], eksport .md/.zip (~155 L)
│       │   ├── book_quick_capture.js     # Kontroler Szybkiej notatki (skrót N, Do książki / Ciekawostka) (~135 L)
│       │   ├── notes_panel.js            # Notatki per strona, skok do strony z listy i eksport .md/.zip (~175 L)
│       │   ├── book_library.js           # Lista książek, upload, zmiana nazwy, usuwanie, localStorage (~132 L)
│       │   ├── workbook_store.js         # Stan adnotacji, historia Undo/Redo, schowek i sync (~177 L)
│       │   ├── workbook_pdf_geometry.js  # Współrzędne tekstu PDF.js z obsługą obrotu i kolejności czytania
│       │   ├── workbook_smart_fit.js    # Binarny dobór czcionki, zawijanie, interlinia i wykrywanie overflow
│       │   ├── workbook_text_editor.js  # Żywy układ textarea bez prze-renderowania strony PDF
│       │   ├── workbook_typography.js    # Silnik typograficzny V3 (metryki, auto-fit, High-DPI text canvas) (~152 L)
│       │   ├── workbook_line_fit.js      # Wykrywanie linijek (geometria PDF + skan) i auto-fit tekstu (~184 L)
│       │   ├── workbook_notes_ui.js      # Zaawansowane notatki samoprzylepne (formatowanie, ukrywanie) (~113 L)
│       │   ├── workbook_flashcards.js    # Fiszki 3D z powtórkami interwałowymi (SM-2) i trybem nauki (~201 L)
│       │   ├── workbook_render.js        # Renderer SVG/HTML (pióro, kształty, marker, tekst, uchwyty) (~295 L)
│       │   ├── book_workbook.js          # Kontroler Smart Workbook Pro, pasek kontekstowy, skróty (~300 L)
│       │   └── book_reader.js            # Kontroler główny, anulowanie przełączeń, zakładka i pasek postępu (~300 L)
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
    │       ├── engine.py                 # Fasada NotebookLMVisualEngine
    │       ├── notebooklm_engine_core.py # Orkiestracja renderowania slajdów
    │       ├── notebooklm_inputs.py     # Interpretacja danych wejściowych renderowania
    │       ├── notebooklm_assets.py     # Składanie wynikowych obiektów VisualAsset
    │       ├── styles.py                # Fasada stylów wizualnych
    │       ├── styles_visual_a.py        # Pierwsza część katalogu stylów
    │       ├── styles_visual_b.py        # Druga część katalogu stylów
    │       ├── styles_prompts.py         # Prompty i ich składanie
    │       ├── browser_session.py       # Fasada sesji przeglądarki
    │       ├── browser_usage.py         # Konfiguracja i limity dzienne
    │       ├── browser_notebooks.py     # Odczyt listy notatników
    │       ├── browser_brief.py         # Czat i ekstrakcja briefu
    │       ├── studio_automation.py     # Fasada obsługi Studio
    │       ├── studio_state.py         # Odczyt stanu i kafelków Studio
    │       ├── studio_controls.py      # Obsługa kontrolek i artefaktów
    │       ├── studio_modals.py         # Fasada modali Studio
    │       ├── studio_dialogs.py       # Konfiguracja dialogu i zmiana tytułu
    │       ├── studio_generation.py    # Uruchamianie generowania prezentacji
    │       ├── studio_wait.py          # Oczekiwanie na gotową prezentację
    │       ├── notebook_creator.py     # Tworzenie notatników Fast Research i z wklejonego tekstu
    │       ├── extractors.py           # Fasada ekstraktorów
    │       ├── extractors_pdf.py       # Odczyt i renderowanie PDF
    │       ├── extractors_export.py    # Eksport slajdów ze Studio
    │       └── extractors_narration.py # Ekstrakcja i parsowanie narracji JSON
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

Dalszy opis kontraktów i przepływów znajduje sie w [ARCHITECTURE_DETAILS.md](ARCHITECTURE_DETAILS.md).
## Przepływy Notebook Managera
Fasady `routers/notebook_manager.py` i `routers/notebook_manager_artifacts.py` rejestrują trasy z modułów notatników, Studio i mediów. Zadania workera można odpytywać przez `/api/notebook-manager/remote-tasks/{job_id}`.
Artefakty bez lokalnej kopii mają status dostępności w NotebookLM i odnośnik do notatnika. Odtwarzacze przekazują tytuł i czas do `/api/notebook-manager/chat`.
Skrypty są ładowane kolejno jako klasyczne skrypty przez `lazy_loader.js`. Wersję zasobów określa `NM_ASSET_VERSION` w `templates/index.html`.
