# Szczegóły architektury Learning OS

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
- **Workspace i Mapa Myśli v2**: obsługa błędów zapisu wyboru źródeł i przypinania notatek, podświetlanie cytowań bez renderowania czatu oraz delegacja kliknięć w drzewie mapy.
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
- **Notebook Manager (wielokontowość + Vercel)**: `routers/notebook_manager.py` i `routers/notebook_manager_artifacts.py` wymagają sesji i uprawnienia `notebook_manager` (`_nm_user`), przekazują rzeczywiste `user_id` do kolejki `remote_jobs` i izolują cache per użytkownik (`u{user_id}_{safe_id}.json` w `cache_store.py` z bezpiecznym fallbackiem do starych plików oraz `notebooks_cache_u{user_id}` w `CloudRepository`). Ciężkie paczki (`playwright`, `cv2`, `numpy`, `PIL`) są importowane leniwie; przy `VERCEL=1` endpointy `open-sources` i `comics/import` zwracają `503` bez zapisu na dysk, a lokalny `folder_path` w `open-sources` jest walidowany względem `PROJECT_ROOT`.
- **Book Reader 3D**: `routers/book_reader.py`, `routers/book_reader_stream.py`, `routers/book_reader_schemas.py`, `database/book_repository.py`, `database/book_schema.py`, `templates/partials/book_reader.html` i `static/js/reader/` obsługują PDF.js, zapis zakładki, notatki oraz Smart Workbook (`book_workbook.js`: dopasowanie tekstu, marker, zasłona, gumka, wycinek do fiszek i eksport PNG). Na Vercel endpoint uploadu serwerowego odmawia zapisu PDF; pliki trafiają bezpośrednio z przeglądarki do Blob.

- **Przechowywanie PDF na Vercel (Multi-Device Sync, aktualizacja 2026-12-17)**:
  - **Vercel Blob (`BLOB_READ_WRITE_TOKEN`)**: PDF do 250 MB są wysyłane bezpośrednio z przeglądarki do Blob po podpisany tokenie (`POST /api/books/blob-token` → `PUT https://blob.vercel-storage.com/...`). Funkcja serverless otrzymuje wyłącznie małe metadane (`register-local`), więc upload nie przechodzi przez limit około 4,5 MB funkcji Vercel. Na Vercel brak konfiguracji Blob blokuje trwały upload i pokazuje przyczynę; nie ma fallbacku do `/tmp`.
  - **Neon PostgreSQL** przechowuje `file_url`, `file_size`, `file_hash`, `user_id`, postęp, zakładki i notatki. Po sukcesie uploadu frontend wymaga HTTPS `file_url` i potwierdzenia zapisu metadanych. Nieudana rejestracja nie jest zgłaszana jako synchronizacja zakończona.
  - **IndexedDB** (`learning_os_books_v1/pdfs`) jest wyłącznie cache'em PDF. Klucz uwzględnia adres i sumę SHA-256 lub rozmiar pliku. Dla książki z adresem chmurowym aplikacja nie używa starego bufora zapisanego po nazwie ani po ID; nieprawidłowy cache jest usuwany, a PDF pobierany ponownie z Blob. Błąd odczytu cache i brak `file_url` są pokazywane oddzielnie. Tytuły nie są kluczem deduplikacji różnych książek.
  - W środowisku lokalnym endpoint `/api/books/upload` może zapisywać plik na trwałym dysku projektu. Na Vercel zwraca `503` z instrukcją bezpośredniego uploadu do Blob.

### Kontrakty i poprawki Book Reader 3D (ładowanie udostępnionych PDF)
- **Singleton + Timeout PDF.js (`static/js/reader/pdf_bridge.js`)**: `ensurePdfJs()` utrzymuje pojedynczą obietnicę `_loadingPromise` (brak równoległych `<script>` przy klikaniu w dropdown), ma jawny timeout `12 s` na próbę CDN, loguje powód błędu przez `console.error` oraz udostępnia przycisk `#br-retry-btn` („Spróbuj ponownie”) w `#br-empty-state`.
- **Pliki lokalne vs udostępnione & HTTP Range (`routers/book_reader.py`, `routers/book_reader_stream.py`)**:
  - `_public_book()` zwraca `has_server_file`, a dla plików na serwerze również `is_shared: true` i `file_url: "/api/books/{id}/file"`.
  - `GET`/`HEAD /api/books/{book_id}/file` obsługuje `Accept-Ranges: bytes` oraz `206 Partial Content` (strumieniowanie w porcjach 64 KB), a brak pliku zwraca `404`.
  - Frontend (`BookPdfBridge.openPdfDocument` + `cacheLoadedDoc`) ładuje udostępnione PDF progresywnie (`rangeChunkSize: 131072`, `onProgress` z `%` i `MB` na górnym pasku) i zapisuje pobrany plik w IndexedDB pod kluczem `shared:<file_id|hash>` (lub `book.id`) dla natychmiastowego kolejnego otwarcia. Dla plików udostępnionych z błędem serwera (403/404) wyświetla komunikat *„Plik udostępniony jest niedostępny (błąd XXX)”* zamiast fallbacku lokalnego.
- **Bezpieczne przełączanie książek (`static/js/reader/book_reader.js`)**: każde `openBook()` inkrementuje `_openSeq`, wywołuje `AbortController.abort()` i `loadingTask.destroy()` na poprzednim zadaniu, zapobiegając nadpisaniu stanu przez starsze żądanie.
- **Wykrywanie miejsca i typografia (`book_pdf_snap.js`, `workbook_pdf_geometry.js`, `workbook_line_fit.js`, `workbook_smart_fit.js`, `workbook_typography.js`)**: PDF.js `getTextContent()` dostarcza tekst i prostokąty w przestrzeni strony, z transformacją dla stron obróconych i sortowaniem wierszowym. System dopasowuje rozmiar przez wyszukiwanie binarne, mierzy polskie glify, uwzględnia odstęp liter, dzieli długie wyrazy po klastrach znaków i sygnalizuje overflow. Nowa odpowiedź może przyciągnąć się wyłącznie do pustego pola albo pewnej przerwy; kliknięcie w istniejący tekst jest odrzucane. Skan pikseli wykrywa lekko przekrzywione linie, a niepewne wyniki nie tworzą adnotacji.
- **OCR a skany**: `workbook_image_ocr.js` uruchamia lokalnie Tesseract.js dla stron ze skanami, obrazami lub zbyt małą ilością tekstu wektorowego. Modele polski i angielski oraz silnik są dostarczane z aplikacją. Analiza uwzględnia nierówne oświetlenie i cztery orientacje. Prostokąty słów chronią zajęte miejsca przed automatycznym umieszczeniem odpowiedzi. Wyniki są buforowane do zmiany dokumentu. Przy niskiej pewności lub błędzie OCR aplikacja proponuje zaznaczenie pola przeciągnięciem. Zdjęcie rzeczywistej karty pracy nadal wymaga osobnego testu po dostarczeniu pliku.

- **Zoom i przewijanie (`static/css/book_reader.css`, `static/js/reader/book_reader.js`)**: usunięto ograniczenie `max-width/max-height: 100%` z `.br-book-3d`, dodano natychmiastowe skalowanie CSS + 150 ms debounce do pełnego re-renderu PDF.js (`50%–300%`) oraz płynne przewijanie w osi X/Y.
- **Notatki ze stron i Wispr Flow (`static/js/reader/notes_panel.js`, `static/js/reader/workbook_render.js`)**:
  - Indeksowanie notatek w pamięci (`_notesByPage: Map<page, Note[]>`) — zmiana strony jest `O(1)` bez przebudowy całej listy.
  - Optymistyczne usuwanie (`Usuń` z natychmiastową aktualizacją licznika `Notatki (X)` oraz `DELETE /api/books/{book_id}/notes/{note_id}` w tle).
  - Jedno duże `<textarea id="br-note-input">` (auto-height, debounce szkicu 400 ms, bez podmiany elementu podczas wpisywania; zapis przez `Ctrl+Enter` lub przycisk) przyjazne dla Wispr Flow. Zmiana strony nie wczytuje szkicu, gdy pole ma fokus; resize odracza przebudowę widoku do utraty fokusu.
- **Edytor tekstu**: domyślny tryb `Auto` wykrywa puste pola albo pewne przerwy, a przeciągnięcie tworzy pole `Area`. `Fit Width` dopasowuje najdłuższy wiersz; `Fit Area` szuka największego rozmiaru mieszczącego treść lub sygnalizuje overflow przy minimalnej czcionce. Edytor `<textarea>` i canvas korzystają z tych samych metryk, szerokości, wyrównania, interlinii i odstępu znaków. Wpisywanie zapisuje adnotacje z debounce 450 ms bez renderowania strony PDF.
- **Warstwy i narzędzia**: pasek narzędzi działa poza `#br-book-3d`; pływający pasek formatowania jest `position: fixed` i także nie jest potomkiem transformowanego arkusza. Na mobile przycisk „Narzędzia” otwiera przewijany bottom sheet. Po zmianie rozmiaru strona PDF jest odmalowywana z unieważnionym cache, z ochroną przed wyścigami renderowania; podczas edycji resize czeka na utratę fokusu.
- **Weryfikacja**: `tests/workbook_text_fit.test.cjs` sprawdza krótkie, długie i wielowierszowe polskie teksty, ograniczenie pola, overflow, nieprawidłowe wymiary, obrót geometrii PDF, puste linie i ochronę tekstu. `tests/reader_ocr_browser.html` uruchamia rzeczywisty OCR syntetycznych skanów w przeglądarce. Testy mobilne obejmują 390×844.

### Szybka notatka (Quick Capture) do Second Brain (`.md`) & Kontrakt Knowledge Graph
- **Moduły**: `static/js/reader/second_brain_md.js`, `static/js/reader/book_quick_capture.js`, `templates/partials/book_quick_capture.html` oraz `routers/book_reader_export.py` (`GET /api/books/{book_id}/notes/export-md`).
- **Skrót i tryby**: przycisk `#br-quick-note-btn` i skrót `N` (nieaktywny w polach tekstowych) otwierają kompaktowy drawer z trybem `Do książki` (auto-źródło PDF + strona) oraz `Ciekawostka` (luźna notatka bez numeru strony). Kliknięcie notatki typu `ksiazka` na liście `Notatki` (`#br-all-notes-list`) przenosi od razu na zapisaną stronę PDF.
- **Schemat YAML frontmatter i kontrakt `links` (Obsidian / przyszły Knowledge Graph)**:
  ```yaml
  ---
  id: "<id>"
  type: ksiazka | ciekawostka
  source: "<nazwa PDF lub temat>"
  page: <numer_strony | null>
  tags:
    - "tag1"
  links:
    - "Docelowy Wikilink"   # wyciągane automatycznie z [[wikilinków]] w treści
  created: "<ISO-8601>"
  ---
  ```
