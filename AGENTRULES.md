# AGENTRULES.md — Twarde Reguły Pracy nad Kodem (Learning OS / AI Video Factory)

Każdy agent i deweloper pracujący w tym repozytorium MUSI przestrzegać poniższych zasad bez wyjątków:

1. **Twardy limit rozmiaru pliku: ≤ 300 linii**
   - Dotyczy wszystkich plików `.py`, `.js`, `.html` i `.css`.
   - Jeśli plik zbliża się do limitu, rozbij go na **podpakiet** (np. `comic/`, `notebooklm/`, `loader_pkg/`) oraz **cienką fasadę (≤ 30 linii)** re-eksportującą symbole publiczne dla zachowania 100% kompatybilności wstecznej.

2. **Uniwersalne ścieżki projektu (`config_loader.py`)**
   - **Zakaz** ręcznego wyliczania ścieżek typu `Path(__file__).resolve().parents[N]` lub hardkodowania bezwzględnych ścieżek.
   - Zawsze importuj `PROJECT_ROOT` lub `resolve_project_path` z `config_loader.py`.

3. **Obowiązkowy nagłówek 4-sekcyjny w każdym pliku `.py`**
   - Na samej górze każdego pliku `.py` musi znajdować się docstring modułowy z dokładnie 4 sekcjami:
     - `Cel pliku`
     - `Format danych wejściowych`
     - `Format danych wyjściowych`
     - `Klucze używane z \`config.json\``
   - Wymóg ten jest automatycznie weryfikowany przez `test_all_python_files_have_required_module_docstrings` w `tests/test_factory.py`.

4. **Zero bundlerów i pełna kompatybilność API/SSE**
   - Aplikacja uruchamia się jedną komendą: `python main.py` (FastAPI + `Jinja2Templates` + klasyczne `<script defer src="/static/js/...">` bez `type="module"`, bez Vite/Webpack/npm).
   - Zakaz łamania istniejących tras `/api/...`, kontraktów Pydantic oraz formatu zdarzeń SSE (`/api/jobs/{job_id}/events`).

5. **Standard wideo FFmpeg (`ensure_universal_mp4`)**
   - Wszystkie eksporty wideo muszą spełniać standard:
     - Wideo: `libx264`, `yuv420p`, stały FPS, `-movflags +faststart`
     - Audio: `aac` (`aac_low`), `48000 Hz`, `stereo` (`2 ch`), `192k`.
