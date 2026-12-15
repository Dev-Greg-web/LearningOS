"""
Cel pliku:
    Zestaw testów jednostkowych i integracyjnych (`pytest`) weryfikujących
    modułową architekturę silników, obecność wymaganych docstringów, działanie
    trybu Mock VoiceStudio, kompozytora FFmpeg oraz endpointów FastAPI.

Format danych wejściowych:
    - Konfiguracja z `config_loader.py`, dane przykładowe z `sample_data/sample_batch.json`
      oraz instancja aplikacji `main.app` testowana przez `TestClient`.

Format danych wyjściowych:
    - Raport testów `pytest` potwierdzający poprawność wszystkich kontraktów i tras API.

Klucze używane z `config.json`:
    - `audio.voicestudio.*`, `visual.*`, `composer.*`, `paths.*`.
"""

from __future__ import annotations

import ast
import json
import sys
import wave
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def _read_ui_sources() -> str:
    """Łączy szablony HTML, CSS oraz modularne skrypty JS do testów inspekcji UI."""
    parts: list[str] = []
    for folder, pattern in (("templates", "*.html"), ("static/css", "*.css"), ("static/js", "*.js")):
        root = ROOT_DIR / folder
        if root.exists():
            for p in sorted(root.rglob(pattern)):
                parts.append(p.read_text(encoding="utf-8"))
    return "\n".join(parts)


def _read_pkg_sources(*rel_paths: str) -> str:
    """Łączy źródła Pythona z podanych plików lub katalogów modułów."""
    parts: list[str] = []
    for rel in rel_paths:
        target = ROOT_DIR / rel
        if target.is_dir():
            for p in sorted(target.rglob("*.py")):
                parts.append(p.read_text(encoding="utf-8"))
        elif target.is_file():
            parts.append(target.read_text(encoding="utf-8"))
    return "\n".join(parts)

from fastapi.testclient import TestClient

from config_loader import load_config
from engines.base import AudioAsset, VisualAsset
from engines.composer.ffmpeg_composer import FFmpegComposer
from engines.engine_registry import EngineRegistry
from engines.gemini_web_bot import GeminiWebBot
from engines.visual.notebooklm_engine import NotebookLMVisualEngine
from main import app


def test_all_python_files_have_required_module_docstrings() -> None:
    """Każdy plik .py w projekcie (poza .venv) musi mieć modułowy docstring."""
    py_files = [
        p
        for p in ROOT_DIR.rglob("*.py")
        if ".venv" not in p.parts and "__pycache__" not in p.parts
    ]
    assert py_files, "Brak plików .py do sprawdzenia."
    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        doc = ast.get_docstring(tree)
        assert doc, f"Brak docstringa modułowego w pliku {py_file}"
        for required_key in ("Cel pliku", "Format danych wejściowych", "Format danych wyjściowych", "Klucze używane z `config.json`"):
            assert required_key in doc, f"Brak sekcji '{required_key}' w docstringu {py_file}"


def test_engine_registry_auto_discovers_all_engines() -> None:
    """Sprawdza automatyczną rejestrację silników bez ręcznych list w main.py."""
    registry = EngineRegistry().discover()
    visual_ids = {m["engine_id"] for m in registry.list_visual_engines()}
    audio_ids = {m["engine_id"] for m in registry.list_audio_engines()}

    assert {"tailwind", "notebooklm", "comfyui_flux"}.issubset(visual_ids)
    assert "voicestudio" in audio_ids
    cfg = load_config(ROOT_DIR / "config.json")
    assert registry.get_visual_engine("comfyui", cfg).engine_id == "comfyui_flux"


def test_voicestudio_mock_generates_valid_wav(tmp_path: Path) -> None:
    """Weryfikuje integrację z CLI `voicestudio speak` / `voices list --json` oraz fallback Edge-TTS."""
    import asyncio
    from engines.audio.voicestudio_engine import VoiceStudioAudioEngine

    vs_src = _read_pkg_sources("engines/audio/voicestudio_engine.py", "engines/audio/voicestudio_parsers.py")
    assert "_generate_mock_wav" not in vs_src
    assert "/api/tts" not in vs_src
    assert "_synthesize_http" not in vs_src
    assert '"voices", "list", "--json"' in vs_src
    assert '"90"' in vs_src and "asyncio.sleep(3)" in vs_src
    assert '"speak"' in vs_src and '"--voice"' in vs_src
    assert '"--timeout"' in vs_src and '"120"' in vs_src
    assert '"--overwrite"' in vs_src and '"-o"' in vs_src
    assert "subprocess.run" in vs_src and 'encoding="utf-8"' in vs_src
    assert "pl-PL-MarekNeural" in vs_src
    assert "edge_tts" in vs_src

    assert VoiceStudioAudioEngine.parse_voices_json('[{"id": "v1", "name": "MarekPL"}]')[0]["name"] == "MarekPL"
    assert VoiceStudioAudioEngine.parse_voices_json('{"voices": [{"id": "v2"}]}')[0]["id"] == "v2"

    cfg = load_config(ROOT_DIR / "config.json")
    cfg["audio"]["voicestudio"]["mode"] = "auto"
    cfg["audio"]["voicestudio"]["cli_command"] = "voicestudio_offline_test_bin"
    registry = EngineRegistry().discover()
    engine = registry.get_audio_engine("voicestudio", cfg)

    logs: list[str] = []
    out_wav = tmp_path / "slide_01.wav"
    asset = asyncio.run(engine.synthesize("To jest testowa narracja do filmu.", out_wav, log_cb=logs.append))

    audio_file = Path(asset.audio_path)
    assert audio_file.exists()
    assert audio_file.stat().st_size > 2048
    assert asset.provider_mode in ("cli", "edge-tts")
    assert asset.duration_sec >= 1.5
    if asset.provider_mode == "edge-tts":
        assert any("[VoiceStudio] Błąd (" in line and "przełączam awaryjnie na edge-tts" in line for line in logs)
        assert any("Edge-TTS" in line and "pl-PL-MarekNeural" in line for line in logs)


def test_ffmpeg_composer_srt_and_codec_detection(tmp_path: Path) -> None:
    """Weryfikuje wykrywanie FFmpeg/NVENC, podział SRT po max 6-8 słów i styl napisów u dołu."""
    cfg = load_config(ROOT_DIR / "config.json")
    composer = FFmpegComposer(cfg)
    assert composer.find_ffmpeg()
    codec = composer.active_video_codec()
    assert codec in ("h264_nvenc", "libx264")

    long_narration = (
        "Ten testowy opis ma osiemnaście różnych słów aby sprawdzić czy napisy dzielą się "
        "automatycznie na krótkie czytelne segmenty."
    )
    srt_path = composer.build_srt(
        visuals=[VisualAsset(slide_id="s1", index=1, image_path="a.png", narration=long_narration)],
        audios=[AudioAsset(slide_id="s1", audio_path="a.wav", duration_sec=6.0)],
        srt_path=tmp_path / "subtitles.srt",
    )
    content = srt_path.read_text(encoding="utf-8")
    cues = [block.strip() for block in content.strip().split("\n\n") if block.strip()]
    assert len(cues) >= 3
    for cue in cues:
        cue_text = " ".join(cue.splitlines()[2:])
        assert len(cue_text.split()) <= 8

    comp_src = _read_pkg_sources("engines/composer")
    assert "AssSubtitleGenerator.generate_ass(" in comp_src
    assert "ass='{escaped_ass}'" in comp_src

    ass_src = _read_pkg_sources("engines/subtitles")
    assert "border_style = 1" in ass_src and "border_style = 3" in ass_src
    assert "Alignment" in ass_src and "MarginV" in ass_src


def test_notebooklm_json_narration_parser() -> None:
    """Sprawdza parsowanie odpowiedzi JSON z NotebookLM oraz czyszczenie znaczników cytowań."""
    raw = (
        '```json\n'
        '{"slides": [\n'
        '  {"index": 1, "title": "Start", "narration": "Witamy serdecznie. 1, 2"} 3,\n'
        '  {"index": 2, "title": "Cel", "narration": "Drugi slajd [1] z opisem. 4"}\n'
        ']}\n'
        '```'
    )
    parsed = NotebookLMVisualEngine.parse_narration_json(raw, 3)
    assert len(parsed) == 2
    assert parsed[0]["narration"] == "Witamy serdecznie."
    assert parsed[1]["narration"] == "Drugi slajd z opisem."

    nlm_src = _read_pkg_sources("engines/visual/notebooklm_engine.py", "engines/visual/notebooklm")
    assert 'sup, button, [class*="citation"], .citation-marker' in nlm_src
    assert "prev_count" in nlm_src and "stable_sec >= 3" in nlm_src
    assert "Sparsowano narrację JSON dla" in nlm_src
    assert "extract_pdf_page_texts" in nlm_src
    assert "Slajd numer {idx}" not in nlm_src
    assert "Na podstawie pobranej prezentacji (dokładnie {slide_count} slajdów:" in nlm_src
    assert "Tablica MUSI mieć dokładnie {slide_count} elementów." in nlm_src
    assert "brak cichego fallbacku" in nlm_src

    pipe_src = _read_pkg_sources("pipeline.py", "pipeline_pkg")
    assert "[VoiceStudio {idx}/{len(visuals)}] Generuję:" in pipe_src


def test_gemini_web_bot_parsers() -> None:
    """Weryfikuje parsowanie bloków JSON scenariuszy oraz linków NotebookLM."""
    raw_json = (
        '```json\n'
        '{"scenarios": [{"project_title": "Test", "language": "pl", '
        '"slides": [{"id": "s1", "template": "stat", "title": "Wzrost", "stat_value": "50%", "narration": "Test"}]}]}\n'
        '```'
    )
    scenarios = GeminiWebBot.parse_batch_json_response(raw_json)
    assert len(scenarios) == 1
    assert scenarios[0]["project_title"] == "Test"

    url_text = "Utworzono notatnik: https://notebooklm.google.com/notebook/abc123-XYZ_99 gotowy!"
    assert GeminiWebBot.extract_notebook_url(url_text) == "https://notebooklm.google.com/notebook/abc123-XYZ_99"
    alt_url_text = "Link: https://notebook.google.com/notebook/alt_987-xyz gotowy!"
    assert GeminiWebBot.extract_notebook_url(alt_url_text) == "https://notebook.google.com/notebook/alt_987-xyz"

    urls_text = (
        "1. https://gemini.google.com/app/ignored\n"
        "2. https://realpython.com/python-asyncio/,\n"
        "3. https://www.youtube.com/watch?v=dQw4w9WgXcQ\n"
        "4. https://realpython.com/python-asyncio/\n"
        "5. https://docs.python.org/3/library/asyncio.html\n"
        "6. https://fastapi.tiangolo.com/\n"
        "7. https://playwright.dev/python/\n"
        "8. https://example.com/sixth-should-be-trimmed\n"
    )
    extracted_urls = GeminiWebBot.extract_source_urls(urls_text, extra_hrefs=["https://youtu.be/abc123"], limit=5)
    assert len(extracted_urls) == 5
    assert extracted_urls[0] == "https://youtu.be/abc123"
    assert "https://realpython.com/python-asyncio/" in extracted_urls
    assert all("gemini.google.com" not in u for u in extracted_urls)

    research_raw = '```json\n{"queries": ["q1", "q2"], "article_text": "Pełna treść"}\n```'
    parsed_research = GeminiWebBot.parse_research_json(research_raw)
    assert parsed_research["queries"] == ["q1", "q2"]
    assert parsed_research["search_queries"] == ["q1", "q2"]
    assert parsed_research["article_text"] == "Pełna treść"
    assert parsed_research["summary_text"] == "Pełna treść"


def test_gemini_web_human_automation_and_session_checks(tmp_path: Path) -> None:
    """Weryfikuje przełączenie na Edge (msedge), Popen logowanie, 20s timeout i Resetuj bota."""
    bot_src = _read_pkg_sources("engines/gemini_web_bot.py", "engines/gemini_bot")
    assert 'channel="msedge"' in bot_src
    assert "subprocess.Popen" in bot_src
    assert ".poll() is None" in bot_src
    assert "timeout=20000" in bot_src and "timeout=20.0" in bot_src
    assert "temp_assets" in bot_src and "live_bot.png" in bot_src
    assert 'press_sequentially("@Gemini Notebook", delay=50)' in bot_src
    assert "Użyj tej wtyczki, żeby stworzyć notatnik o tytule „{topic}”" in bot_src
    assert "i dodaj tam pięć jakościowych źródeł, dzięki czemu będę mógł się go nauczyć." in bot_src
    assert "Masz aktywną wtyczkę @Gemini Notebook w tym oknie — wywołaj teraz narzędzie tworzenia notatnika dla tematu „{topic}” z 5 źródłami i zwróć link." in bot_src
    assert "timeout_ms=45000" in bot_src
    assert '.cdk-overlay-container mat-option:has-text("Gemini Notebook")' in bot_src
    assert 'li:has-text("Gemini Notebook")' not in bot_src
    assert ':not([aria-label*="Stop" i])' in bot_src
    assert "if \"stop\" in aria or \"zatrzymaj\" in aria:" in bot_src
    assert "Wykryto odmowę w trakcie myślenia" not in bot_src
    assert 'button:has-text("Answer now")' not in bot_src
    assert 'button[aria-label*="Copy" i]' in bot_src
    assert 'a[href*="notebook.google.com/notebook/"]' in bot_src
    assert 'a[href*="notebooklm.google.com/notebook/"]' in bot_src
    assert "Gemini odmówił użycia wtyczki — ponawiam próbę" in bot_src
    assert "max_attempts = 3" in bot_src
    assert "90000" in bot_src
    assert "_select_gemini_model" in bot_src
    assert "[GeminiWeb] Przełączono model na:" in bot_src
    assert "_enable_temporary_chat" in bot_src
    assert "temporary-chat=true" in bot_src
    assert "Control+Shift+O" in bot_src
    assert 'button[mattooltip*="Temporary" i]' in bot_src
    assert "header button:last-of-type" in bot_src
    assert "[GeminiWeb] Otwarto tryb Temporary Chat" in bot_src
    assert "async def get_source_urls" in bot_src
    assert "Wyszukaj materiały YouTube na temat:" in bot_src
    assert '"article_text"' in bot_src
    assert 'a[href*="youtube.com/watch"], a[href*="youtu.be/"]' in bot_src

    nlm_src = _read_pkg_sources("engines/visual/notebooklm_engine.py", "engines/visual/notebooklm")
    assert "_create_notebook_and_fast_research" in nlm_src
    assert 'press("Escape")' in nlm_src
    assert "Search the web" in nlm_src
    assert 'button:has-text("Import")' in nlm_src
    assert 'button:has-text("Importuj")' in nlm_src
    assert "timeout=35000" in nlm_src
    assert "_rename_notebook" in nlm_src
    assert 'input[value="Untitled notebook"]' in nlm_src
    assert "Slide Deck" in nlm_src
    assert "list_user_notebooks" in nlm_src
    assert "My notebooks" in nlm_src and "Moje notatniki" in nlm_src
    assert r"0\s+(?:source|sources|źródeł|źródła)" in nlm_src
    assert "Expand studio" in nlm_src
    assert "[NotebookLM] Rozwinięto panel Studio." in nlm_src
    assert "closest('[role=\"tooltip\"]')" in nlm_src
    assert "_inspect_studio_slide_state" in nlm_src
    assert "_open_ready_artifact_and_verify" in nlm_src
    assert "rect.width * 0.40" in nlm_src
    assert "Podgląd prezentacji otwarty — szukam przycisku Download PDF..." in nlm_src
    assert "more_vert" in nlm_src
    assert "timeout=30000" in nlm_src
    assert "Pobrano PDF (" in nlm_src
    assert "Generating Slide Deck" in nlm_src
    assert "Looking through sources" in nlm_src
    assert "Slide Deck gotowy — przechodzę do eksportu slajdów PNG..." in nlm_src
    assert "expect_download" in nlm_src
    assert "render_pdf_to_pngs" in nlm_src
    assert "scroll_into_view_if_needed()" in nlm_src
    assert "page.locator('text=/Slide Deck|Prezentacja/i').first.wait_for" not in nlm_src
    assert "closest('project-button, mat-card, [role=\"listitem\"], [class*=\"project\"], [class*=\"notebook\"], [class*=\"card\"]')" in nlm_src
    assert 'h1, h2, h3, [class*="title"], [class*="name"]' in nlm_src
    assert "window.innerWidth * 0.5" in nlm_src
    assert "Znaleziono 'Slide Deck' na (x=" in nlm_src
    assert "page.mouse.click(" in nlm_src
    assert "Generuj" in nlm_src
    assert "Diagnostyka DOM Slide Deck" in nlm_src
    assert "Studio output will be saved here" in nlm_src
    assert "Generowanie Slide Decku w toku..." in nlm_src
    assert "900" in nlm_src
    assert "Nie znaleziono kafla 'Slide Deck'" not in nlm_src
    assert 'button:has-text("Prezentacja")' not in nlm_src
    assert 'text="Slide Deck"' not in nlm_src
    assert "Ask a question or create something" in nlm_src
    assert "https://notebooklm.google.com/" in nlm_src
    assert 'button:has-text("Strona internetowa")' not in nlm_src

    assert NotebookLMVisualEngine.clean_source_url(
        "https://www.google.com/search?q=https%3A%2F%2Fwww.wikihow.com%2FRiffle-Shuffle-Cards"
    ) == "https://www.wikihow.com/Riffle-Shuffle-Cards"
    assert NotebookLMVisualEngine.clean_source_url(
        "https://www.google.com/search?q=https://www.wikihow.com/Riffle-Shuffle-Cards"
    ) == "https://www.wikihow.com/Riffle-Shuffle-Cards"

    pipe_src = _read_pkg_sources("pipeline.py", "pipeline_pkg")
    assert "SourceFinder" not in pipe_src
    assert "bot.get_source_urls" not in pipe_src
    assert "nlm_source: dict[str, Any] =" in pipe_src
    assert '"topic": topic' in pipe_src
    assert '"nlm_style": nlm_style' in pipe_src

    ui_src = _read_ui_sources()
    assert "existingNotebook" in ui_src
    assert "↻ Odśwież listę z Google" in ui_src
    assert "/api/notebooklm/notebooks" in ui_src

    assert GeminiWebBot.is_notebook_refusal("Thinking: I will answer without external plugins.") is True
    assert GeminiWebBot.is_notebook_refusal("Nie mam bezpośredniego dostępu do tej funkcji.") is True
    assert GeminiWebBot.is_notebook_refusal("Przepraszam, ale nie mam dostępu do wtyczki NotebookLM.") is True
    assert GeminiWebBot.is_notebook_refusal("Niestety nie mogę bezpośrednio utworzyć notatnika.") is True
    assert GeminiWebBot.is_notebook_refusal("Utworzono notatnik: https://notebook.google.com/notebook/123") is False

    for pkg_paths in (
        ("engines/gemini_web_bot.py", "engines/gemini_bot"),
        ("engines/visual/notebooklm_engine.py", "engines/visual/notebooklm"),
    ):
        src = _read_pkg_sources(*pkg_paths)
        assert "launch_visible_chrome" in src
        assert "live_preview_stream" in src
        assert "bring_to_front()" in src
        assert "await page.close()" in src

    main_src = _read_pkg_sources("main.py", "routers")
    assert '"/temp_assets"' in main_src
    assert '"/api/open-google-login"' in main_src
    assert '"/api/reset-bot"' in main_src

    html_src = _read_ui_sources()
    assert "Otwórz okno bota (Jednorazowe logowanie Google)" in html_src
    assert "Resetuj bota" in html_src
    assert '<select id="geminiModel"' in html_src
    for opt in ("Domyślny (bez zmiany)", "Hydrogen", "Neon", "Carbon(plan ultra)"):
        assert opt in html_src

    cfg = load_config(ROOT_DIR / "config.json")
    cfg["gemini_web"]["profile_dir"] = str(tmp_path / "chrome_nlm_profile")
    bot = GeminiWebBot(cfg)
    assert bot.check_session_status()["online"] is False
    assert bot.check_session_status()["label"] == "Wymaga logowania"

    (tmp_path / "chrome_nlm_profile" / "Default" / "Network").mkdir(parents=True)
    (tmp_path / "chrome_nlm_profile" / "Default" / "Network" / "Cookies").write_bytes(b"x" * (25 * 1024))
    assert bot.check_session_status()["online"] is True
    assert bot.check_session_status()["label"] == "Zalogowany"


def test_fastapi_endpoints(monkeypatch, tmp_path: Path) -> None:
    """Testuje główne endpointy API aplikacji AI Video Factory."""
    client = TestClient(app)

    assert client.get("/").status_code == 200

    health = client.get("/api/health")
    assert health.status_code == 200
    h_json = health.json()
    assert h_json["status"] == "ok"
    assert "google_session" in h_json
    assert "voicestudio_status" in h_json
    assert "comfyui_status" in h_json

    engines = client.get("/api/engines")
    assert engines.status_code == 200
    visual_ids = [e["engine_id"] for e in engines.json()["visual"]]
    assert "tailwind" in visual_ids
    assert "notebooklm" in visual_ids
    assert "comfyui_flux" in visual_ids

    music = client.get("/api/music")
    assert music.status_code == 200
    assert any(t["filename"] == "ambient_studio.wav" for t in music.json()["tracks"])

    sample = client.get("/api/sample-batch")
    assert sample.status_code == 200
    assert len(sample.json()["slides"]) == 3

    videos = client.get("/api/videos")
    assert videos.status_code == 200
    assert "videos" in videos.json()

    # Walidacja /api/start przy pustej liście tematów
    bad_start = client.post("/api/start", json={"topics": ["   "], "visual_engine": "tailwind"})
    assert bad_start.status_code == 400

    # Test /api/start z zamockowanym GeminiWebBot (bez otwierania zewnętrznego Chrome)
    async def fake_generate(self, topics, log_cb=None, preview_cb=None, gemini_model="Domyślny"):
        return [json.loads((ROOT_DIR / "sample_data" / "sample_batch.json").read_text(encoding="utf-8"))]

    monkeypatch.setattr(GeminiWebBot, "generate_batch_json", fake_generate)
    start_resp = client.post(
        "/api/start",
        json={
            "topics": ["Lokalna automatyzacja AI"],
            "visual_engine": "tailwind",
            "aspect_ratio": "16:9",
            "burn_subtitles": False,
            "gemini_model": "Neon",
            "voicestudio": {"mode": "mock"},
        },
    )
    assert start_resp.status_code == 200
    assert "job_id" in start_resp.json()

    list_calls = 0

    async def fake_list_notebooks(self):
        nonlocal list_calls
        list_calls += 1
        return [{"title": "Architektura NVENC", "url": "https://notebooklm.google.com/notebook/abc-123"}]

    async def fake_nlm_render(self, source, output_dir, aspect_ratio="16:9", log_cb=None, preview_cb=None):
        return []

    import main as main_mod
    nb_cache_file = tmp_path / "notebooks_cache.json"
    monkeypatch.setattr(main_mod, "NOTEBOOKS_CACHE_PATH", nb_cache_file)
    monkeypatch.setattr(NotebookLMVisualEngine, "list_user_notebooks", fake_list_notebooks)
    monkeypatch.setattr(NotebookLMVisualEngine, "render_slides", fake_nlm_render)

    nb_resp = client.get("/api/notebooklm/notebooks")
    assert nb_resp.status_code == 200
    assert nb_resp.json()["source"] == "live"
    assert nb_resp.json()["notebooks"] == [
        {"title": "Architektura NVENC", "url": "https://notebooklm.google.com/notebook/abc-123"}
    ]
    assert list_calls == 1

    # Drugie wywołanie bez force_refresh czyta natychmiast z dysku (bez Playwright)
    nb_cached_resp = client.get("/api/notebooklm/notebooks")
    assert nb_cached_resp.status_code == 200
    assert nb_cached_resp.json()["source"] == "cache"
    assert list_calls == 1

    # Wymuszenie odświeżenia z Google
    nb_refresh_resp = client.get("/api/notebooklm/notebooks?force_refresh=true")
    assert nb_refresh_resp.status_code == 200
    assert nb_refresh_resp.json()["source"] == "live"
    assert list_calls == 2

    nlm_start = client.post(
        "/api/start",
        json={
            "topics": [],
            "visual_engine": "notebooklm",
            "notebook_url": "https://notebooklm.google.com/notebook/abc-123",
            "notebook_title": "Architektura NVENC",
            "voicestudio": {"mode": "mock"},
        },
    )
    assert nlm_start.status_code == 200
    assert nlm_start.json()["job"]["topics"] == ["Architektura NVENC"]

    from engines.audio.voices_catalog import VoiceCatalogService

    async def fake_saved_voices(cls, cli_cmd="voicestudio", timeout_sec=60):
        return [{"id": "v_custom", "name": "MarekStudio", "language": "pl"}], None

    preview_wav = tmp_path / "jacek.wav"
    preview_wav.write_bytes(b"RIFF" + b"\x00" * 3000)

    async def fake_preview(cls, voice_id, previews_dir, cli_cmd="voicestudio"):
        return preview_wav

    monkeypatch.setattr(VoiceCatalogService, "list_saved_voices", classmethod(fake_saved_voices))
    monkeypatch.setattr(VoiceCatalogService, "get_or_generate_preview", classmethod(fake_preview))

    voices_resp = client.get("/api/voices")
    assert voices_resp.status_code == 200
    v_names = [v["name"] for v in voices_resp.json()["voices"]]
    assert "Jacek" in v_names
    assert "MarekStudio" in v_names

    prev_resp = client.get("/api/voices/preview/jacek")
    assert prev_resp.status_code == 200
    assert len(prev_resp.content) > 2048

    ui_src = _read_ui_sources()
    assert "Explore (Wszystkie)" in ui_src
    assert "Moje głosy (VoiceStudio)" in ui_src
    assert "Szukaj głosu..." in ui_src
    assert "voice-library-list" in ui_src
    assert "+ Dodaj głos (z opisu lub pliku audio)" in ui_src
    assert "fetch('/api/voices/preview/' + encodeURIComponent(" in ui_src
    assert "URL.createObjectURL(" in ui_src
    assert "nlmBriefText" in ui_src
    assert "nlm-styles-grid" in ui_src
    assert "Wyciągnij esencję z notatnika (AI Brief)" in ui_src
    assert "nlmFormat" in ui_src
    assert "nlmLength" in ui_src
    assert "nlmLanguage" in ui_src
    assert "Kasyno / Emerald & Gold" in ui_src
    assert "Dark Obsidian / Mono" in ui_src

    main_src = _read_pkg_sources("main.py", "routers")
    assert '"audio/mpeg"' in main_src and '"audio/wav"' in main_src

    async def fake_extract_brief(self, notebook_url="", notebook_title="", topic="", log_cb=None):
        return "Plan 1-6 slajdów"

    monkeypatch.setattr(NotebookLMVisualEngine, "extract_brief", fake_extract_brief)
    brief_resp = client.post(
        "/api/notebooklm/extract-brief",
        json={"notebook_url": "https://notebooklm.google.com/notebook/abc-123"},
    )
    assert brief_resp.status_code == 200
    assert brief_resp.json() == {"brief": "Plan 1-6 slajdów"}


def test_source_finder_filters_and_combines_articles_and_youtube() -> None:
    """Weryfikuje deterministyczne wyszukiwanie DDGS: filtr domen, czyszczenie URL i limit 3+2."""
    from engines.source_finder import SourceFinder

    class FakeDDGS:
        def text(self, query: str, max_results: int = 5):
            return [
                {"href": "https://www.facebook.com/page"},
                {"href": "https://www.instagram.com/reel/123"},
                {"href": "https://www.tiktok.com/@user/video/1"},
                {"href": "https://www.pinterest.com/pin/999"},
                {"href": "https://www.google.com/search?q=https%3A%2F%2Frealpython.com%2Farticle-1%2F"},
                {"href": "https://docs.python.org/3/tutorial/"},
                {"href": "https://developer.mozilla.org/en-US/"},
                {"href": "https://example.com/fourth-article"},
            ]

        def videos(self, query: str, max_results: int = 5):
            return [
                {"content": "https://vimeo.com/123456"},
                {"content": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"},
                {"href": "https://youtu.be/abc123XYZ"},
                {"content": "https://www.youtube.com/watch?v=thirdIgnored"},
            ]

    logs: list[str] = []
    finder = SourceFinder()
    result = finder.find_sources_sync("Python asyncio", log_cb=logs.append, ddgs_factory=FakeDDGS)

    assert result["article_urls"] == [
        "https://realpython.com/article-1/",
        "https://docs.python.org/3/tutorial/",
        "https://developer.mozilla.org/en-US/",
    ]
    assert result["youtube_urls"] == [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtu.be/abc123XYZ",
    ]
    assert len(result["urls"]) == 5
    assert any("[SourceFinder]" in line for line in logs)


def test_notebooklm_render_pdf_to_pngs(tmp_path: Path) -> None:
    """Weryfikuje konwersję pobranego PDF ze slajdami na pliki PNG 1920x1080 przez PyMuPDF."""
    import fitz

    pdf_path = tmp_path / "sample_deck.pdf"
    doc = fitz.open()
    for i in range(2):
        page = doc.new_page(width=960, height=540)
        page.insert_text((72, 120), f"Slajd testowy {i + 1}", fontsize=28)
    doc.save(str(pdf_path))
    doc.close()

    out_dir = tmp_path / "slides_out"
    paths = NotebookLMVisualEngine.render_pdf_to_pngs(pdf_path, out_dir, width=1920, height=1080)
    titles = NotebookLMVisualEngine.extract_pdf_page_titles(pdf_path)
    texts = NotebookLMVisualEngine.extract_pdf_page_texts(pdf_path)

    assert titles == ["Slajd testowy 1", "Slajd testowy 2"]
    assert texts == ["Slajd testowy 1", "Slajd testowy 2"]
    assert len(paths) == 2
    assert [p.name for p in paths] == ["slide_01.png", "slide_02.png"]
    for p in paths:
        assert p.exists()
        assert p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        pix = fitz.Pixmap(str(p))
        assert (pix.width, pix.height) == (1920, 1080)


def test_voices_catalog_merge_and_preview_cache(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje katalog polskich profili VoiceStudio (bez edge-tts) oraz cache próbek WAV."""
    import asyncio
    from engines.audio.voices_catalog import VOICE_CATALOG, VOICE_CATEGORIES, VoiceCatalogService

    cat_src = _read_pkg_sources("engines/audio/voices_catalog.py", "engines/audio/voices_defaults.py")
    assert "EDGE_NEURAL_VOICES" in cat_src
    assert '"--json", "--timeout", str(timeout_sec), "voices", "list"' in cat_src
    assert "Wszystkie" in VOICE_CATEGORIES and "Dokument" in VOICE_CATEGORIES
    assert len(VOICE_CATALOG) >= 6

    previews_dir = tmp_path / "voice_previews"
    previews_dir.mkdir()
    cached_wav = previews_dir / "emil.wav"
    cached_wav.write_bytes(b"RIFF" + b"\x00" * 5000)

    # Uszkodzony plik < 2048 B powinien zostać automatycznie usunięty
    tiny_bad = previews_dir / "daria.wav"
    tiny_bad.write_bytes(b"BAD")

    async def fake_saved(cls, cli_cmd="voicestudio", timeout_sec=5):
        return [{"id": "demo0001", "name": "Demo Voice", "language": "pl"}], None

    monkeypatch.setattr(VoiceCatalogService, "list_saved_voices", classmethod(fake_saved))
    merged = asyncio.run(VoiceCatalogService.get_merged_voices(previews_dir))
    assert merged["voices"][0]["id"] == "edge_marek"
    assert merged["voices"][1]["id"] == "edge_zofia"
    by_id = {v["id"]: v for v in merged["voices"]}
    assert by_id["emil"]["preview_cached"] is True
    assert by_id["daria"]["preview_cached"] is False
    assert not tiny_bad.exists()

    # Trafienie w cache zwraca natychmiast ścieżkę WAV nawet bez działającego CLI
    got_path = asyncio.run(VoiceCatalogService.get_or_generate_preview("emil", previews_dir, cli_cmd="missing_cli"))
    assert got_path == cached_wav

    # Fallback gdy `voices design` rzuci błąd (np. OmniVoice): wybiera pierwszy zapisany głos i wywołuje speak
    speak_calls: list[list[str]] = []

    async def fake_design_fail(cls, name, description, language="pl", cli_cmd="voicestudio"):
        raise RuntimeError("OmniVoice does not support voice design")

    class FakeProcResult:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_subprocess_run(cmd, **kwargs):
        speak_calls.append(cmd)
        out_idx = cmd.index("-o") + 1
        Path(cmd[out_idx]).write_bytes(b"RIFF" + b"\x00" * 5000)
        return FakeProcResult()

    monkeypatch.setattr(VoiceCatalogService, "create_voice_from_description", classmethod(fake_design_fail))
    monkeypatch.setattr(VoiceCatalogService, "_cli_bin", classmethod(lambda cls, cmd="voicestudio": cmd))
    monkeypatch.setattr("engines.audio.voices_catalog.subprocess.run", fake_subprocess_run)

    gen_path = asyncio.run(VoiceCatalogService.get_or_generate_preview("jacek", previews_dir))
    assert gen_path.exists() and gen_path.stat().st_size > 4096
    assert speak_calls and speak_calls[0][speak_calls[0].index("--voice") + 1] == "Demo Voice"


def test_nlm_styles_and_brief_prompt_composition():
    from engines.visual.notebooklm_engine import NotebookLMVisualEngine

    assert len(NotebookLMVisualEngine.NLM_SLIDE_STYLES) == 26
    style_ids = {s["id"] for s in NotebookLMVisualEngine.NLM_SLIDE_STYLES}
    assert {
        "casino_emerald_gold",
        "cyber_tech_neon",
        "nlm_kawaii",
        "nlm_clay",
        "nlm_sketch_note",
        "nlm_anime",
        "nlm_editorial",
        "nlm_instructional",
        "nlm_bento_grid",
        "nlm_bricks",
        "nlm_scientific",
        "nlm_professional",
        "nlm_classic",
        "nlm_whiteboard",
        "nlm_watercolor",
        "nlm_retro_print",
        "nlm_heritage",
        "nlm_paper_craft",
    }.issubset(style_ids)
    combined = NotebookLMVisualEngine.compose_slide_deck_prompt("cyber_tech_neon", "Kluczowe punkty...")
    assert "#0A0E17" in combined
    assert "Kluczowe punkty..." in combined
    assert "Styl wizualny:" in combined

    nlm_src = _read_pkg_sources("engines/visual/notebooklm_engine.py", "engines/visual/notebooklm")
    assert "Describe the slide deck" in nlm_src
    assert "Generate now" in nlm_src
    assert "await page.mouse.move(x, y)" in nlm_src
    assert "dialog_filled = await self._fill_customize_slide_deck_dialog(" in nlm_src
    assert 'button[aria-label*="Edytuj" i], button\')' not in nlm_src


def test_tts_polonization_separation_and_backward_compat(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje rozdzielenie `subtitle_text` (napisy) od `tts_text` (lektor) oraz zgodność wsteczną `narration`."""
    import asyncio
    from engines.audio.voicestudio_engine import VoiceStudioAudioEngine
    from engines.base import AudioAsset, SlideSpec, TTS_POLONIZATION_RULES, VisualAsset
    from engines.composer.ffmpeg_composer import FFmpegComposer
    from engines.gemini_web_bot import GeminiWebBot
    from engines.visual.notebooklm_engine import NotebookLMVisualEngine

    # 1. Prompty LLM zawierają pola subtitle_text / tts_text i zasady polonizacji
    assert "subtitle_text" in GeminiWebBot.MASTER_PROMPT_TEMPLATE
    assert "tts_text" in GeminiWebBot.MASTER_PROMPT_TEMPLATE
    assert TTS_POLONIZATION_RULES in GeminiWebBot.MASTER_PROMPT_TEMPLATE
    assert "subtitle_text" in NotebookLMVisualEngine.NARRATION_PROMPT
    assert "tts_text" in NotebookLMVisualEngine.NARRATION_PROMPT
    assert "tysiąc dziewięćset drugim roku" in TTS_POLONIZATION_RULES
    assert "rifl szafl" in TTS_POLONIZATION_RULES
    assert "ej aj" in TTS_POLONIZATION_RULES
    assert "na przykład" in TTS_POLONIZATION_RULES

    nlm_src = _read_pkg_sources("engines/visual/notebooklm_engine.py", "engines/visual/notebooklm")
    assert '"subtitle_text":' in nlm_src and '"tts_text":' in nlm_src

    # 2. Modele SlideSpec i VisualAsset obsługują nowe pola i stare `narration`
    slide_new = SlideSpec(
        id="s1",
        subtitle_text="W 1902 roku S. W. Erdnase opisał Riffle Shuffle.",
        tts_text="W tysiąc dziewięćset drugim roku Es Wu Erdnejz opisał rifl szafl.",
    )
    assert slide_new.resolved_subtitle_text == "W 1902 roku S. W. Erdnase opisał Riffle Shuffle."
    assert slide_new.resolved_tts_text == "W tysiąc dziewięćset drugim roku Es Wu Erdnejz opisał rifl szafl."

    slide_partial = SlideSpec(id="s2", subtitle_text="Tylko napisy.")
    assert slide_partial.resolved_subtitle_text == "Tylko napisy."
    assert slide_partial.resolved_tts_text == "Tylko napisy."

    slide_legacy = SlideSpec(id="s3", narration="Stary format scenariusza.")
    assert slide_legacy.resolved_subtitle_text == "Stary format scenariusza."
    assert slide_legacy.resolved_tts_text == "Stary format scenariusza."

    # 3. Parser NotebookLM JSON czyści cytowania w obu polach
    raw_nlm = (
        '{"slides": [{"index": 1, "title": "Historia", '
        '"subtitle_text": "W 1902 roku S. W. Erdnase opisał Riffle Shuffle. [1]", '
        '"tts_text": "W tysiąc dziewięćset drugim roku Es Wu Erdnejz opisał rifl szafl. 2"}]}'
    )
    parsed_nlm = NotebookLMVisualEngine.parse_narration_json(raw_nlm, 1)
    assert len(parsed_nlm) == 1
    assert parsed_nlm[0]["subtitle_text"] == "W 1902 roku S. W. Erdnase opisał Riffle Shuffle."
    assert parsed_nlm[0]["tts_text"] == "W tysiąc dziewięćset drugim roku Es Wu Erdnejz opisał rifl szafl."

    # 4. FFmpegComposer.build_srt używa wyłącznie subtitle_text (z fallbackiem na narration), nigdy tts_text
    visuals = [
        VisualAsset(
            slide_id="s1",
            index=1,
            image_path="a.png",
            subtitle_text="W 1902 roku S. W. Erdnase opisał Riffle Shuffle.",
            tts_text="W tysiąc dziewięćset drugim roku Es Wu Erdnejz opisał rifl szafl.",
        ),
        VisualAsset(
            slide_id="s2",
            index=2,
            image_path="b.png",
            narration="Stara scena bez subtitle_text.",
        ),
    ]
    audios = [
        AudioAsset(slide_id="s1", audio_path="s1.wav", duration_sec=4.0),
        AudioAsset(slide_id="s2", audio_path="s2.wav", duration_sec=3.0),
    ]
    srt_path = tmp_path / "subtitles.srt"
    FFmpegComposer({}).build_srt(visuals, audios, srt_path)
    srt_content = srt_path.read_text(encoding="utf-8")
    assert "Erdnase" in srt_content and "Riffle Shuffle" in srt_content
    assert "rifl szafl" not in srt_content
    assert "tysiąc dziewięćset drugim roku" not in srt_content
    assert "Stara scena bez subtitle_text." in srt_content

    # 5. VoiceStudioAudioEngine.synthesize przekazuje tts_text do `voicestudio speak`
    captured_cmds: list[list[str]] = []

    class FakeProc:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(cmd, **kwargs):
        captured_cmds.append(cmd)
        if "-o" in cmd:
            Path(cmd[cmd.index("-o") + 1]).write_bytes(b"RIFF" + b"\x00" * 3000)
        return FakeProc()

    monkeypatch.setattr("engines.audio.voicestudio_engine.shutil.which", lambda name: f"C:/bin/{name}.exe")
    monkeypatch.setattr("engines.audio.voicestudio_engine.subprocess.run", fake_run)

    vs_engine = VoiceStudioAudioEngine({"audio": {"voicestudio": {"mode": "cli", "voice": "Jacek"}}})
    wav_out = tmp_path / "out.wav"
    asyncio.run(
        vs_engine.synthesize(
            text=visuals[0].get_subtitle_text(),
            tts_text=visuals[0].get_tts_text(),
            output_path=wav_out,
        )
    )
    speak_cmds = [cmd for cmd in captured_cmds if len(cmd) > 1 and cmd[1] == "speak"]
    assert speak_cmds and speak_cmds[0][-1] == visuals[0].tts_text

    pipe_src = _read_pkg_sources("pipeline.py", "pipeline_pkg")
    assert "visual.get_tts_text()" in pipe_src


def test_auto_import_voices_script_and_delete_endpoint(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje `scripts/auto_import_voices.py` (yt-dlp + FFmpeg + VoiceStudio) oraz `DELETE /api/voices/{id}`."""
    from scripts import auto_import_voices

    # 1. Domyślne flagi CLI
    args = auto_import_voices.parse_args([])
    assert args.count == 10
    assert args.queries == ["polski podcast", "wywiad technologia", "recenzja", "komentarz"]
    assert args.section == "*00:02:15-00:02:23"
    assert args.min_duration == 300

    # 2. Wyszukiwanie ytsearch filtruje wyłącznie filmy > 5 min (300 s)
    recorded_cmds: list[list[str]] = []

    class FakeProc:
        def __init__(self, stdout: str = "") -> None:
            self.returncode = 0
            self.stdout = stdout
            self.stderr = ""

    yt_lines = "\n".join(
        [
            json.dumps({"id": "short1", "title": "Short", "duration": 180}),
            json.dumps({"id": "long1", "title": "Podcast PL", "duration": 950}),
        ]
    )

    def fake_auto_run(cmd, **kwargs):
        recorded_cmds.append(cmd)
        if "--dump-json" in cmd:
            return FakeProc(stdout=yt_lines)
        if "--download-sections" in cmd:
            vid = cmd[-1].split("v=")[-1]
            out_tpl = Path(cmd[cmd.index("-o") + 1])
            out_tpl.parent.mkdir(parents=True, exist_ok=True)
            (out_tpl.parent / f"raw_{vid}.m4a").write_bytes(b"RAW" * 1000)
            return FakeProc()
        if Path(cmd[0]).name.startswith("ffmpeg"):
            Path(cmd[-1]).write_bytes(b"RIFF" + b"\x00" * 3000)
            return FakeProc()
        return FakeProc()

    monkeypatch.setattr("scripts.auto_import_voices.subprocess.run", fake_auto_run)
    monkeypatch.setattr("scripts.auto_import_voices.shutil.which", lambda name: f"C:/bin/{name}.exe")

    candidates = auto_import_voices.search_youtube_candidates("polski podcast", max_results=5, min_duration=300)
    assert [c["id"] for c in candidates] == ["long1"]

    temp_voices = tmp_path / "temp_voices"
    raw_file = auto_import_voices.download_audio_section("long1", temp_voices, "*00:02:15-00:02:23")
    assert raw_file.exists()
    dl_cmd = next(c for c in recorded_cmds if "--download-sections" in c)
    assert dl_cmd[1:3] == ["-m", "yt_dlp"] and "*00:02:15-00:02:23" in dl_cmd

    wav_out = temp_voices / "AutoVoice_01.wav"
    auto_import_voices.convert_to_wav_24k_mono(raw_file, wav_out)
    ff_cmd = next(c for c in recorded_cmds if Path(c[0]).name.startswith("ffmpeg"))
    assert "-ac" in ff_cmd and ff_cmd[ff_cmd.index("-ac") + 1] == "1"
    assert "-ar" in ff_cmd and ff_cmd[ff_cmd.index("-ar") + 1] == "24000"
    assert "loudnorm" in ff_cmd

    auto_import_voices.clone_voice_in_voicestudio("voicestudio", "AutoVoice_01", "Polish", wav_out)
    clone_cmd = next(c for c in recorded_cmds if "clone" in c)
    assert "--name" in clone_cmd and "AutoVoice_01" in clone_cmd
    assert "--language" in clone_cmd and "Polish" in clone_cmd
    assert "--audio" in clone_cmd and str(wav_out) in clone_cmd

    # 3. Czyszczenie static/voice_previews/*
    previews_dir = tmp_path / "voice_previews"
    previews_dir.mkdir()
    (previews_dir / "voice-123.wav").write_bytes(b"RIFF" + b"\x00" * 3000)
    assert auto_import_voices.clear_voice_previews(previews_dir) == 1
    assert list(previews_dir.iterdir()) == []

    # 4. Endpoint DELETE /api/voices/{voice_id}
    import main as main_mod

    delete_cmds: list[list[str]] = []
    monkeypatch.setattr(main_mod, "VOICE_PREVIEWS_DIR", previews_dir)
    (previews_dir / "voice-123.wav").write_bytes(b"RIFF" + b"\x00" * 5000)
    monkeypatch.setattr("engines.audio.voices_catalog.shutil.which", lambda name: f"C:/bin/{name}.exe")

    def fake_delete_run(cmd, **kwargs):
        delete_cmds.append(cmd)
        return FakeProc()

    monkeypatch.setattr("engines.audio.voices_catalog.subprocess.run", fake_delete_run)

    client = TestClient(app)
    del_resp = client.delete("/api/voices/voice-123")
    assert del_resp.status_code == 200
    assert del_resp.json() == {"ok": True, "deleted_id": "voice-123"}
    assert delete_cmds and delete_cmds[0][:4] == ["voicestudio", "voices", "delete", "voice-123"]
    assert "--yes" in delete_cmds[0]
    assert not (previews_dir / "voice-123.wav").exists()

    ui_src = _read_ui_sources()
    assert "data-delete-id" in ui_src
    assert "method: 'DELETE'" in ui_src


def test_local_sources_loader_and_endpoints(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje `SourceLoader` (PDF, DOCX, TXT/MD/RTF, XLSX/CSV, PPTX, PNG, linki YT/WWW) i endpointy `/api/sources/*`."""
    import fitz
    import openpyxl
    from docx import Document
    from PIL import Image
    from pptx import Presentation
    from engines.sources.source_loader import SourceLoader

    brain_dir = tmp_path / "Brain"
    sub_dir = brain_dir / "nested"
    sub_dir.mkdir(parents=True)

    # TXT + wykrywanie linków YT/WWW
    (brain_dir / "notes.txt").write_text(
        "Raport roczny Q4: sprzedaż wzrosła o 42%.\nhttps://www.youtube.com/watch?v=dQw4w9WgXcQ\nhttps://example.com/artykul",
        encoding="utf-8",
    )
    (brain_dir / "summary.md").write_text("# Wnioski\n- Punkt pierwszy\n- Punkt drugi", encoding="utf-8")
    (brain_dir / "sample.rtf").write_text(r"{\rtf1\ansi {\b Ważna notatka RTF}\par Drugi akapit.}", encoding="utf-8")

    # CSV & XLSX -> Markdown
    (sub_dir / "metrics.csv").write_text("Rok,Przychód,Marża\n2024,120000,28%\n2025,185000,34%\n", encoding="utf-8")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Dane"
    ws.append(["Produkt", "Sprzedaż"])
    ws.append(["Alpha", 540])
    wb.save(str(sub_dir / "report.xlsx"))
    wb.close()

    # DOCX
    doc = Document()
    doc.add_paragraph("Kluczowa zasada projektu Word.")
    doc.save(str(sub_dir / "brief.docx"))

    # PPTX + notatki prelegenta
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Slajd testowy PPTX"
    slide.notes_slide.notes_text_frame.text = "Notatka prelegenta do slajdu."
    prs.save(str(sub_dir / "deck.pptx"))

    # PDF przez fitz
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Dokument PDF ze źródła lokalnego.")
    pdf.save(str(sub_dir / "paper.pdf"))
    pdf.close()

    # PNG
    Image.new("RGB", (320, 180), color=(20, 120, 90)).save(str(sub_dir / "chart.png"))

    # Uszkodzony PDF + nieobsługiwany format (nie mogą przerwać skanowania)
    (sub_dir / "broken.pdf").write_bytes(b"not-a-valid-pdf")
    (sub_dir / "archive.bin").write_bytes(b"\x00\x01\x02")

    # Mock pobierania linków YT i WWW
    monkeypatch.setattr(SourceLoader, "fetch_youtube_transcript", staticmethod(lambda url: "Transkrypcja YT testowa."))
    monkeypatch.setattr(SourceLoader, "fetch_web_article", staticmethod(lambda url: "Artykuł WWW oczyszczony."))

    items = SourceLoader.load_folder(brain_dir)
    by_name = {it.name: it for it in items}

    assert by_name["notes.txt"].status == "ok" and "42%" in by_name["notes.txt"].text
    assert by_name["summary.md"].status == "ok" and "Wnioski" in by_name["summary.md"].text
    assert by_name["sample.rtf"].status == "ok" and "Drugi akapit" in by_name["sample.rtf"].text
    assert by_name["metrics.csv"].status == "ok" and "| Rok | Przychód | Marża |" in by_name["metrics.csv"].text
    assert by_name["report.xlsx"].status == "ok" and "| Alpha | 540 |" in by_name["report.xlsx"].text
    assert by_name["brief.docx"].status == "ok" and "Kluczowa zasada projektu Word." in by_name["brief.docx"].text
    assert by_name["deck.pptx"].status == "ok" and "Notatka prelegenta" in by_name["deck.pptx"].text
    assert by_name["paper.pdf"].status == "ok" and "Dokument PDF" in by_name["paper.pdf"].text
    assert by_name["chart.png"].status == "ok" and by_name["chart.png"].is_image is True
    assert by_name["https://www.youtube.com/watch?v=dQw4w9WgXcQ"].status == "ok"
    assert by_name["https://example.com/artykul"].status == "ok"
    assert by_name["broken.pdf"].status == "error"
    assert by_name["archive.bin"].status == "skipped"

    context = SourceLoader.build_combined_context(items)
    assert "=== ŹRÓDŁO: notes.txt ===" in context
    assert "=== ŹRÓDŁO: report.xlsx ===" in context
    assert SourceLoader.collect_broll_images(items) == [str((sub_dir / "chart.png").resolve())]

    # Sprawdzenie endpointów FastAPI
    client = TestClient(app)
    styles_resp = client.get("/api/styles")
    assert styles_resp.status_code == 200
    assert len(styles_resp.json()["styles"]) == 26

    scan_resp = client.post("/api/sources/scan-folder", json={"folder_path": str(brain_dir)})
    assert scan_resp.status_code == 200
    scan_data = scan_resp.json()
    assert scan_data["session_id"] and len(scan_data["items"]) >= 11

    up_resp = client.post(
        "/api/sources/upload",
        files=[("files", ("quick.txt", b"Dane testowe uploadu", "text/plain"))],
        data={"links": ""},
    )
    assert up_resp.status_code == 200
    assert up_resp.json()["items"][0]["name"] == "quick.txt"

    ui_src = _read_ui_sources()
    for token in (
        "Moje źródła (Lokalna Baza Wiedzy)",
        "webkitdirectory",
        "use-user-images-broll",
        "Kawaii",
        "Bento Grid",
        "Bricks",
        "Scientific",
        "Paper-craft",
    ):
        assert token in ui_src


def test_ass_subtitle_generator_karaoke_and_presets(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje generator `.ass` (HEX->ASS, animacje, Karaoke kolor+skala), escapowanie ścieżek i presety."""
    from engines.subtitles.ass_generator import (
        AssSubtitleGenerator,
        SubtitleStyleConfig,
        hex_to_ass_bgr,
        hex_to_ass_color,
    )
    import main as main_mod

    # 1. Konwersja HEX -> ASS
    assert hex_to_ass_color("#FFE600", 100.0) == "&H0000E6FF"
    assert hex_to_ass_color("#000000", 0.0) == "&HFF000000"
    assert hex_to_ass_bgr("#22D3EE") == "&HEED322&"

    # 2. Generowanie .ass w trybie Karaoke z powiększeniem 118% i resetem nieaktywnych słów
    visuals = [
        VisualAsset(
            slide_id="s1",
            index=1,
            image_path="slide.png",
            subtitle_text="Zażółć gęślą jaźń teraz!",
        )
    ]
    audios = [AudioAsset(slide_id="s1", audio_path="s1.wav", duration_sec=4.0)]
    cfg = SubtitleStyleConfig(
        font_family="Montserrat",
        all_caps=True,
        text_color="#FFFFFF",
        active_word_color="#FFE600",
        active_word_scale=118,
        max_words_per_caption=4,
        animation="pop_bounce",
        karaoke_enabled=True,
    )
    ass_path = tmp_path / "subtitles.ass"
    AssSubtitleGenerator.generate_ass(visuals, audios, ass_path, style=cfg, width=1080, height=1920)
    ass_text = ass_path.read_text(encoding="utf-8")

    assert "PlayResX: 1080" in ass_text and "PlayResY: 1920" in ass_text
    assert "Style: Default,Montserrat," in ass_text
    assert "ZAŻÓŁĆ" in ass_text and "GĘŚLĄ" in ass_text and "JAŹŃ" in ass_text
    assert r"\1c&H00E6FF&" in ass_text
    assert r"\fscx118\fscy118" in ass_text
    assert r"\1c&HFFFFFF&\fscx100\fscy100" in ass_text
    assert r"\fscx75\fscy75\t(0,110,\fscx110\fscy110)" in ass_text

    # 3. Pozostałe animacje: fade, slide_up, blur_in
    for anim, expected_tag in (
        ("fade", r"\fad(180,150)"),
        ("slide_up", r"\move("),
        ("blur_in", r"\blur8\t(0,180,\blur0)"),
    ):
        anim_cfg = SubtitleStyleConfig(animation=anim, karaoke_enabled=False)
        anim_path = tmp_path / f"{anim}.ass"
        AssSubtitleGenerator.generate_ass(visuals, audios, anim_path, style=anim_cfg, width=1920, height=1080)
        assert expected_tag in anim_path.read_text(encoding="utf-8")

    # 4. Escapowanie ścieżek Windowsowych dla filtra `ass=` w FFmpegComposer
    win_escaped = FFmpegComposer.escape_ffmpeg_filter_path(Path(r"C:\Users\Test\work\subtitles.ass"))
    assert win_escaped.startswith("C\\:/") or win_escaped.startswith("D\\:/") or "\\:/" in win_escaped
    assert "\\" not in win_escaped.replace("\\:", "")

    # 5. API presetów napisów + `config/subtitle_presets.json`
    presets_file = tmp_path / "subtitle_presets.json"
    monkeypatch.setattr(main_mod, "SUBTITLE_PRESETS_PATH", presets_file)
    client = TestClient(app)

    list_resp = client.get("/api/subtitle-presets")
    assert list_resp.status_code == 200
    preset_names = {p["name"] for p in list_resp.json()["presets"]}
    assert {"Hormozi Viral", "Minimal Clean", "Documentary Classic", "Neon Glow", "Podcast Box"}.issubset(preset_names)

    save_resp = client.post(
        "/api/subtitle-presets",
        json={"name": "Mój Złoty Styl", "config": {"active_word_color": "#22D3EE", "active_word_scale": 124}},
    )
    assert save_resp.status_code == 200
    saved_id = save_resp.json()["preset"]["id"]
    assert presets_file.exists()

    del_resp = client.delete(f"/api/subtitle-presets/{saved_id}")
    assert del_resp.status_code == 200
    assert all(p["id"] != saved_id for p in del_resp.json()["presets"])

    # 6. Kontrolki w UI
    ui_src = _read_ui_sources()
    for token in (
        "Inspektor napisów (DaVinci Style &amp; Live Preview)",
        "W 2026 roku, 95% widzów ogląda filmy z napisami!",
        "Safe Zones (Shorts/TikTok)",
        "sub-active-color",
        "sub-active-scale",
        "data-karaoke-swatch",
        "scale(${activeScaleRatio})",
        "subtitle_style:",
    ):
        assert token in ui_src


def test_davinci_inspector_and_pro_subtitle_renderer(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje Inspektor DaVinci (4 zakładki, Drag&Snap, Aa presety), `/api/fonts` i ProSubtitleRenderer."""
    from engines.subtitles.ass_generator import SubtitleStyleConfig
    from engines.subtitles.pro_renderer import ProSubtitleRenderer
    import main as main_mod

    # 1. Wszystkie nowe pola w SubtitleStyleConfig i krzywe animacji
    cfg = SubtitleStyleConfig(
        render_engine="pro_html",
        tracking=0.05,
        line_height=1.25,
        color_mode="gradient",
        gradient_color_1="#FFFFFF",
        gradient_color_2="#22D3EE",
        glow_enabled=True,
        glow_color="#22D3EE",
        glow_radius=20.0,
        box_enabled=True,
        box_border_radius=16,
        box_padding=14,
        pos_x_pct=50.0,
        pos_y_pct=82.0,
        exit_animation="pop_out",
        easing="spring_overshoot",
        active_word_pill=True,
        active_word_pill_color="#7C3AED",
    )
    assert cfg.render_engine == "pro_html"
    assert ProSubtitleRenderer.evaluate_easing("linear", 0.5) == 0.5
    assert ProSubtitleRenderer.evaluate_easing("spring_overshoot", 0.5) > 0.5

    # 2. Wykrywanie własnych fontów z `assets/fonts/` + `/api/fonts`
    fonts_dir = tmp_path / "fonts"
    fonts_dir.mkdir()
    (fonts_dir / "Custom_Display.ttf").write_bytes(b"TTF-MOCK")
    discovered = ProSubtitleRenderer.discover_custom_fonts(fonts_dir)
    assert discovered and discovered[0]["family"] == "Custom Display"

    monkeypatch.setattr(main_mod, "ASSETS_FONTS_DIR", fonts_dir)
    client = TestClient(app)
    fonts_resp = client.get("/api/fonts")
    assert fonts_resp.status_code == 200
    assert fonts_resp.json()["custom"][0]["url"] == "/fonts/Custom_Display.ttf"

    # 3. Generowanie HTML5/CSS i osi klatek czasowych w ProSubtitleRenderer
    html_doc = ProSubtitleRenderer.build_html_document(cfg, width=1080, height=1920, fonts_dir=fonts_dir)
    assert "linear-gradient(" in html_doc
    assert "Custom Display" in html_doc
    assert "activePill" in html_doc

    visuals = [VisualAsset(slide_id="s1", index=1, image_path="a.png", subtitle_text="Testowy napis Pro 1:1.")]
    audios = [AudioAsset(slide_id="s1", audio_path="a.wav", duration_sec=3.0)]
    frames = ProSubtitleRenderer.build_timeline_frames(visuals, audios, cfg)
    assert any(f["active_idx"] >= 0 for f in frames)
    assert any("#in0" in f["state_key"] for f in frames) and any("#out0" in f["state_key"] for f in frames)

    # 4. FFmpegComposer obsługuje `overlay=0:0` dla Pro HTML oraz UI Inspektora DaVinci
    comp_src = _read_pkg_sources("engines/composer")
    assert "ProSubtitleRenderer.render_overlay_video(" in comp_src
    assert "[0:v][1:v]overlay=0:0:eof_action=pass[vout]" in comp_src

    ui_src = _read_ui_sources()
    for token in (
        "1. Text",
        "2. Shading",
        "3. Layout",
        "4. Animation &amp; Karaoke",
        "sub-snap-v",
        "sub-snap-h",
        "sub-play-pause-btn",
        "sub-timeline-scrubber",
        "Active Word Pill",
        "Pro Engine 1:1",
        "/api/fonts",
    ):
        assert token in ui_src


def test_ui_redesign_pro_subtitles_and_polish_typography(tmp_path: Path) -> None:
    """Weryfikuje redesign Studio (3 zakładki), fix_polish_orphans, efekty Pro i suwaki X/Y."""
    from engines.subtitles.ass_generator import SubtitleStyleConfig, fix_polish_orphans
    from engines.subtitles.pro_renderer import ProSubtitleRenderer

    # 1. Polskie sierotki sklejane przez NBSP (\u00A0), w tym pary kolejnych spójników
    glued = fix_polish_orphans("Idę w góry i na spacer z psem o świcie")
    assert "w\u00A0góry" in glued
    assert "i\u00A0na\u00A0spacer" in glued
    assert "z\u00A0psem" in glued
    assert "o\u00A0świcie" in glued

    # 2. Nowe pola Pro + domyślne wartości gradientu (#D1D5DB) oraz pos_y_pct=80.0
    cfg = SubtitleStyleConfig(
        color_mode="gradient",
        box_enabled=True,
        box_glass=True,
        ambient_shadow=True,
        word_stagger=True,
        active_word_tilt=True,
        active_word_pill=True,
    )
    assert cfg.pos_y_pct == 80.0
    assert cfg.gradient_color_2 == "#D1D5DB"

    # 3. ProSubtitleRenderer generuje inline-flex, Sliding Pill, Glassmorphism, Ambient Shadow i Tilt
    from engines.subtitles.ass_generator import BUILTIN_SUBTITLE_PRESETS
    minimal_preset = next(p for p in BUILTIN_SUBTITLE_PRESETS if p["id"] == "minimal_clean")
    assert minimal_preset["config"]["text_color"] == "#FFFFFF"
    assert minimal_preset["config"]["outline_width"] == 0.0

    html_doc = ProSubtitleRenderer.build_html_document(cfg, width=1080, height=1920)
    for token in (
        "column-gap: 0.38em;",
        "text-wrap: balance;",
        ".karaoke-pill",
        ".orphan-pair",
        "backdrop-filter: blur(12px);",
        "rgba(255, 255, 255, 0.16)",
        "rgba(0, 0, 0, 0.68)",
        "rgba(0, 0, 0, 0.45)",
        "rotate(${tiltDeg}deg)",
        "wordStagger",
    ):
        assert token in html_doc

    # 4. Redesign SaaS UI (Drawer, Split-Screen, Toggle Switch, .val-badge) i Live Preview
    ui_src = _read_ui_sources()
    for token in (
        "1. Projekt &amp; Źródła",
        "2. Lektor",
        "3. Napisy &amp; Styl",
        'id="sidebar-status-panel"',
        'id="render-drawer"',
        'id="toggle-render-drawer-btn"',
        "xl:sticky",
        "max-w-[1680px]",
        "xl:grid-cols-[440px_1fr]",
        "xl:grid-cols-[1fr_520px]",
        "#0B0E14",
        "#131722",
        "mb-16",
        "toggle-switch",
        "val-badge",
        "orphan-pair",
        'id="sub-pos-x" type="range"',
        'id="sub-pos-y" type="range"',
        "sub-ambient-shadow",
        "sub-box-glass",
        "sub-word-stagger",
        "sub-active-tilt",
        ".karaoke-pill",
        "fixPolishOrphans",
        "columnGap = '0.38em'",
        "captionEl.animate(",
    ):
        assert token in ui_src


def test_preset_layout_protection_and_new_subtitle_features(tmp_path: Path) -> None:
    """Weryfikuje zachowanie układu, Dim Upcoming, Clean Punctuation oraz Smart Highlight dla liczb."""
    from engines.subtitles.ass_generator import (
        AssSubtitleGenerator,
        SubtitleStyleConfig,
        clean_subtitle_punctuation,
        is_number_highlight_token,
    )
    from engines.subtitles.pro_renderer import ProSubtitleRenderer

    # 1. Clean Punctuation zachowuje liczby dziesiętne i ?/!, usuwa przecinki/kropki końcowe i łączniki
    assert clean_subtitle_punctuation("W 2026 roku, 95% widzów ogląda filmy z napisami!") == (
        "W 2026 roku 95% widzów ogląda filmy z napisami!"
    )
    assert clean_subtitle_punctuation("Wzrost o 1.5 oraz 3,14 — dlaczego? Tak - dokładnie…") == (
        "Wzrost o 1.5 oraz 3,14 dlaczego? Tak dokładnie"
    )
    assert clean_subtitle_punctuation("Tryb auto-pilot działa.") == "Tryb auto-pilot działa"

    # 2. Smart Highlight wykrywa liczby, procenty, daty i waluty/jednostki
    for tok in ("2026", "95%", "1.5gb", "50zł", "100€", "12ms"):
        assert is_number_highlight_token(tok) is True
    for tok in ("roku,", "napisami!", "auto-pilot", "wideo"):
        assert is_number_highlight_token(tok) is False

    # 3. Kompatybilność wsteczna ze starszym config/subtitle_presets.json (brak nowych kluczy)
    legacy_cfg = SubtitleStyleConfig(
        preset_id="custom_legacy",
        font_family="Inter",
        font_size=52,
        text_color="#FFFFFF",
    )
    assert legacy_cfg.clean_punctuation is False
    assert legacy_cfg.dim_upcoming_words is False
    assert legacy_cfg.dim_upcoming_opacity == 35
    assert legacy_cfg.smart_highlight_numbers is False
    assert legacy_cfg.number_highlight_color == "#38BDF8"
    assert legacy_cfg.number_highlight_scale == 112

    # 4. Silnik ASS: Clean Punctuation + Dim Upcoming (\1a&H) + Smart Highlight (\1c / \fscx) + priorytet Karaoke
    cfg = SubtitleStyleConfig(
        max_words_per_caption=6,
        all_caps=False,
        clean_punctuation=True,
        dim_upcoming_words=True,
        dim_upcoming_opacity=40,
        smart_highlight_numbers=True,
        number_highlight_color="#38BDF8",
        number_highlight_scale=115,
        karaoke_enabled=True,
        active_word_color="#FFE600",
        active_word_scale=120,
    )
    visuals = [
        VisualAsset(
            slide_id="s1",
            index=1,
            image_path="slide.png",
            subtitle_text="W 2026 roku, 95% napisów!",
        )
    ]
    audios = [AudioAsset(slide_id="s1", audio_path="s1.wav", duration_sec=3.0)]
    ass_path = tmp_path / "smart_features.ass"
    AssSubtitleGenerator.generate_ass(visuals, audios, ass_path, style=cfg, width=1080, height=1920)
    ass_text = ass_path.read_text(encoding="utf-8")
    assert "roku," not in ass_text
    assert "roku" in ass_text
    assert "napisów!" in ass_text
    assert "\\1a&H" in ass_text
    # #38BDF8 w formacie ASS BGR -> &HF8BD38&
    assert "F8BD38" in ass_text
    # #FFE600 w formacie ASS BGR -> &H00E6FF&
    assert "00E6FF" in ass_text

    # 5. Silnik ProSubtitleRenderer: build_timeline_frames + HTML
    frames = ProSubtitleRenderer.build_timeline_frames(visuals, audios, cfg)
    assert any("roku" in " ".join(fr["words"]) for fr in frames)
    assert all("roku," not in " ".join(fr["words"]) for fr in frames)

    html_doc = ProSubtitleRenderer.build_html_document(cfg, width=1080, height=1920)
    for token in (
        "dimUpcoming",
        "dimOpacity",
        "smartHighlightNumbers",
        "numberColor",
        "numberScale",
        "#38BDF8",
    ):
        assert token in html_doc

    # 6. Kontrolki i logika JS w UI
    ui_src = _read_ui_sources()
    for token in (
        'id="sub-preserve-layout"',
        'id="sub-clean-punctuation"',
        'id="sub-dim-upcoming"',
        'id="sub-dim-opacity"',
        'id="sub-smart-numbers"',
        'id="sub-number-color"',
        'id="sub-number-scale"',
        "LAYOUT_PROTECTED_KEYS",
        "applyPresetWithLayoutOption",
        "cleanSubtitlePunctuation",
        "isNumberHighlightToken",
    ):
        assert token in ui_src


def test_extended_animations_easings_and_custom_spline(tmp_path: Path) -> None:
    """Weryfikuje 10 nowych animacji wejścia/wyjścia, krzywe animacji i Custom Spline."""
    from engines.subtitles.ass_generator import SubtitleStyleConfig
    from engines.subtitles.pro_renderer import ProSubtitleRenderer

    entry_anims = [
        "none", "fade", "pop_bounce", "slide_up", "slide_down", "blur_in",
        "mask_reveal_up", "mask_reveal_left", "zoom_in_cinema", "zoom_out_punch",
        "flip_3d_x", "swing_in", "tracking_expand", "tracking_contract",
        "glitch_snap", "elastic_drop",
    ]
    exit_anims = [
        "none", "fade", "pop_out", "slide_up", "slide_down", "blur_out",
        "mask_hide_down", "mask_hide_right", "slide_up_out", "zoom_in_out",
        "zoom_out_vanish", "flip_3d_out", "tracking_disperse", "glitch_out",
        "drop_gravity",
    ]
    easings = [
        "ease-out", "spring_overshoot", "linear",
        "ease_out_expo", "ease_in_out_expo", "ease_out_quint", "ease_in_out_cubic",
        "snappy_ui", "back_out_soft", "back_in_out", "anticipate_in",
        "whip_pan", "steps_retro", "custom_spline",
    ]

    # 1. Wszystkie warianty przechodzą walidację Pydantic + clampowanie custom_bezier
    for anim in entry_anims:
        cfg = SubtitleStyleConfig(animation=anim)
        assert cfg.animation == anim
    for ex in exit_anims:
        cfg = SubtitleStyleConfig(exit_animation=ex)
        assert cfg.exit_animation == ex
    for eas in easings:
        cfg = SubtitleStyleConfig(easing=eas)
        assert cfg.easing == eas
        val = ProSubtitleRenderer.evaluate_easing(eas, 0.5, custom_bezier=[0.25, 1.4, 0.5, 1.0])
        assert isinstance(val, float)

    # Overshoot custom spline > 1.0 + clamp X=[0,1], Y=[-0.6,1.6]
    clamped = SubtitleStyleConfig(easing="custom_spline", custom_bezier=[-0.5, 2.2, 1.8, -1.2])
    assert clamped.custom_bezier == [0.0, 1.6, 1.0, -0.6]
    assert ProSubtitleRenderer.evaluate_easing("custom_spline", 0.4, [0.25, 1.55, 0.5, 1.0]) > 1.0
    assert ProSubtitleRenderer.evaluate_easing("steps_retro", 0.5) == 0.5

    # Kompatybilność wsteczna (brak custom_bezier -> domyślne [0.25, 1.0, 0.5, 1.0])
    legacy = SubtitleStyleConfig(preset_id="old", easing="ease-out")
    assert legacy.custom_bezier == [0.25, 1.0, 0.5, 1.0]

    # 2. ProSubtitleRenderer generuje klatki dla nowych animacji i przekazuje customBezier do HTML
    visuals = [VisualAsset(slide_id="s1", index=1, image_path="a.png", subtitle_text="Szybki test animacji")]
    audios = [AudioAsset(slide_id="s1", audio_path="a.wav", duration_sec=3.0)]

    for anim, ex, expected_key, expected_val in (
        ("mask_reveal_up", "mask_hide_down", "clip_path", "inset("),
        ("flip_3d_x", "flip_3d_out", "rotate_x_deg", None),
        ("glitch_snap", "glitch_out", "skew_x_deg", None),
        ("elastic_drop", "drop_gravity", "scale_y", None),
        ("tracking_expand", "tracking_disperse", "letter_spacing_em", None),
    ):
        test_cfg = SubtitleStyleConfig(
            animation=anim,
            exit_animation=ex,
            easing="custom_spline",
            custom_bezier=[0.30, 1.45, 0.60, 1.0],
        )
        frames = ProSubtitleRenderer.build_timeline_frames(visuals, audios, test_cfg)
        in_frames = [f for f in frames if "#in" in f["state_key"]]
        out_frames = [f for f in frames if "#out" in f["state_key"]]
        assert in_frames and out_frames
        assert expected_key in in_frames[0] and expected_key in out_frames[0]
        if expected_val is not None:
            assert expected_val in str(in_frames[0][expected_key])

    html_doc = ProSubtitleRenderer.build_html_document(
        SubtitleStyleConfig(easing="custom_spline", custom_bezier=[0.3, 1.45, 0.6, 1.0]),
        width=1080,
        height=1920,
    )
    assert "customBezier" in html_doc
    assert "perspective(600px) rotateX(" in html_doc
    assert "clipPath" in html_doc

    # 3. Kontrolki UI oraz Edytor Spline
    ui_src = _read_ui_sources()
    for token in (
        'value="mask_reveal_up"',
        'value="elastic_drop"',
        'value="mask_hide_down"',
        'value="drop_gravity"',
        'value="ease_out_expo"',
        'value="steps_retro"',
        'value="custom_spline"',
        'id="sub-spline-editor-panel"',
        'id="sub-spline-svg"',
        'id="sub-spline-p1"',
        'id="sub-spline-p2"',
        'id="sub-spline-formula"',
        'id="sub-spline-test-btn"',
    ):
        assert token in ui_src


def test_canva_oauth_pkce_autofill_csv_and_endpoints(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje Canva OAuth 2.0 PKCE, auto-refresh, parser CSV/XLSX, Autofill+Export i UI."""
    import asyncio
    import base64
    import hashlib
    import json
    from urllib.parse import parse_qs, urlparse

    import openpyxl

    from engines.canva.autofill_service import CanvaAutofillService, extract_chart_data_for_canva
    from engines.canva.canva_client import CANVA_SCOPES, CanvaClient, format_canva_error_message
    import main as main_mod

    # 1. PKCE S256 i budowanie adresu zgody OAuth
    env_file = tmp_path / ".env"
    tokens_file = tmp_path / "config" / "canva_tokens.json"
    canva = CanvaClient(tmp_path, tokens_path=tokens_file, env_path=env_file)
    canva.save_credentials("client-test-123", "secret-test-456", "http://127.0.0.1:8000/api/canva/callback")

    auth_url, state, verifier = canva.build_authorization_url()
    parsed_url = urlparse(auth_url)
    qs = parse_qs(parsed_url.query)
    expected_challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    assert parsed_url.netloc == "www.canva.com"
    assert qs["code_challenge_method"] == ["S256"]
    assert qs["code_challenge"] == [expected_challenge]
    assert qs["state"] == [state]
    for required_scope in ("design:content:write", "brandtemplate:content:read", "asset:write", "profile:read"):
        assert required_scope in qs["scope"][0]

    # 2. Parser CSV i XLSX -> dane wykresu/tabeli Canvy
    csv_path = tmp_path / "sprzedaz_2026.csv"
    csv_path.write_text("Miesiąc,Przychód,Wzrost\nStyczeń,12000,14.5%\nLuty,15500,29%\n", encoding="utf-8")
    csv_data = extract_chart_data_for_canva(csv_path)
    assert csv_data["headers"] == ["Miesiąc", "Przychód", "Wzrost"]
    assert csv_data["row_count"] == 3
    assert csv_data["chart"]["type"] == "chart"
    assert csv_data["chart"]["chart_data"]["rows"][1]["cells"][1] == {"type": "number", "value": 12000}
    assert csv_data["chart"]["chart_data"]["rows"][1]["cells"][2] == {"type": "number", "value": 14.5}

    xlsx_path = tmp_path / "raport_q1.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Kraj", "Użytkownicy"])
    ws.append(["Polska", 4200])
    wb.save(str(xlsx_path))
    wb.close()
    xlsx_data = extract_chart_data_for_canva(xlsx_path)
    assert xlsx_data["headers"] == ["Kraj", "Użytkownicy"]
    assert xlsx_data["chart"]["chart_data"]["rows"][1]["cells"][1] == {"type": "number", "value": 4200}

    # 3. Komunikaty błędów (w tym blokada scope / konta szkolnego EDU)
    edu_msg = format_canva_error_message(403, "insufficient_scope: brandtemplate missing")
    assert "szkolnego" in edu_msg or "Brand Templates" in edu_msg
    assert "Odmowa dostępu" in format_canva_error_message(403, "access_denied")

    # 4. Zapis tokenów + automatyczne odświeżenie przed wygaśnięciem
    canva.save_tokens({"access_token": "expired_tok", "refresh_token": "ref_tok_1", "expires_in": 10})
    tokens_data = json.loads(tokens_file.read_text(encoding="utf-8"))
    tokens_data["expires_at"] = 100.0  # dawno wygasły
    tokens_file.write_text(json.dumps(tokens_data), encoding="utf-8")

    async def fake_refresh() -> dict[str, Any]:
        return canva.save_tokens({"access_token": "fresh_tok_2", "refresh_token": "ref_tok_2", "expires_in": 3600})

    monkeypatch.setattr(canva, "refresh_access_token", fake_refresh)
    assert asyncio.run(canva.get_valid_access_token()) == "fresh_tok_2"

    # 5. AutofillService: upload lokalnego obrazu -> autofill polling -> export PNG -> download + edit_url
    frame_png = tmp_path / "frame.png"
    frame_png.write_bytes(b"\x89PNG\r\n\x1a\nMOCKFRAME")
    calls: list[tuple[str, str]] = []

    async def fake_request(method: str, path: str, **kwargs) -> dict[str, Any]:
        calls.append((method, path))
        if path == "/v1/asset-uploads":
            return {"job": {"id": "up_1", "status": "in_progress"}}
        if path == "/v1/asset-uploads/up_1":
            return {"job": {"id": "up_1", "status": "success", "asset": {"id": "asset_777"}}}
        if path == "/v1/autofills":
            assert kwargs["json_body"]["data"]["image"]["asset_id"] == "asset_777"
            return {"job": {"id": "af_1", "status": "in_progress"}}
        if path == "/v1/autofills/af_1":
            return {
                "job": {
                    "id": "af_1",
                    "status": "success",
                    "result": {
                        "type": "create_design",
                        "design": {"id": "DAG999", "urls": {"edit_url": "https://www.canva.com/design/DAG999/edit"}},
                    },
                }
            }
        if path == "/v1/exports":
            assert kwargs["json_body"]["format"] == {"type": "png"}
            return {"job": {"id": "ex_1", "status": "in_progress"}}
        if path == "/v1/exports/ex_1":
            return {"job": {"id": "ex_1", "status": "success", "urls": ["https://cdn.canva.test/out.png"]}}
        raise AssertionError(f"Unexpected Canva call: {method} {path}")

    async def fake_download(_url: str, timeout: float = 60.0) -> bytes:
        return b"\x89PNG\r\n\x1a\nEXPORTED"

    monkeypatch.setattr(canva, "request", fake_request)
    monkeypatch.setattr(canva, "download_bytes", fake_download)

    service = CanvaAutofillService(canva, tmp_path / "out_canva", poll_interval_sec=0.01, timeout_sec=5.0)
    exported = asyncio.run(
        service.autofill_and_export(
            "BT_123",
            {"title": {"type": "text", "text": "Tytuł"}, "image": {"type": "image", "local_path": str(frame_png)}},
            is_brand_template=True,
            filename_prefix="thumb",
        )
    )
    assert exported["design_id"] == "DAG999"
    assert exported["edit_url"] == "https://www.canva.com/design/DAG999/edit"
    assert exported["png_url"] == "/output/canva_assets/thumb_DAG999.png"
    assert Path(exported["png_path"]).read_bytes().startswith(b"\x89PNG")
    assert ("POST", "/v1/asset-uploads") in calls
    assert ("POST", "/v1/autofills") in calls
    assert ("POST", "/v1/exports") in calls

    # 6. Endpointy FastAPI i tokeny w UI + .gitignore
    out_dir = tmp_path / "output"
    out_dir.mkdir()
    (out_dir / "sample_video.mp4").write_bytes(b"MP4")
    (out_dir / "sample_video.canva.json").write_text(
        json.dumps({"thumbnail_url": "/output/canva_assets/thumb.png", "canva_edit_url": "https://www.canva.com/design/DAG999/edit"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(main_mod, "OUTPUT_DIR", out_dir)
    monkeypatch.setattr(main_mod, "CANVA_CLIENT", canva)

    client = TestClient(app)
    videos_resp = client.get("/api/videos")
    assert videos_resp.status_code == 200
    assert videos_resp.json()["videos"][0]["thumbnail_url"] == "/output/canva_assets/thumb.png"
    assert videos_resp.json()["videos"][0]["canva_edit_url"] == "https://www.canva.com/design/DAG999/edit"

    auth_resp = client.get("/api/canva/auth", follow_redirects=False)
    assert auth_resp.status_code == 302
    assert "https://www.canva.com/api/oauth/authorize" in auth_resp.headers["location"]

    err_cb = client.get("/api/canva/callback?error=access_denied", follow_redirects=False)
    assert err_cb.status_code == 302
    assert "canva_error=" in err_cb.headers["location"]

    gitignore_txt = (ROOT_DIR / ".gitignore").read_text(encoding="utf-8")
    assert "config/canva_tokens.json" in gitignore_txt

    ui_src = _read_ui_sources()
    for token in (
        'id="status-canva"',
        'id="use-canva-assets"',
        'id="canva-settings-card"',
        'id="canva-connect-btn"',
        'id="canva-client-id"',
        'id="canva-client-secret"',
        'id="live-canva-summary"',
        "Edytuj warstwy w Canvie",
        "Generuj wykresy/tabele i miniaturę przez Canvę",
    ):
        assert token in ui_src


def test_voicestudio_voice_parser_resolver_and_endpoint(monkeypatch) -> None:
    """Weryfikuje parsowanie `voicestudio voices list`, mapowanie nazw na ID oraz `/api/voicestudio/voices`."""
    from engines.audio.voicestudio_engine import (
        DEFAULT_POLISH_VOICE_ID,
        FALLBACK_VOICESTUDIO_VOICES,
        VoiceStudioAudioEngine,
        resolve_voicestudio_voice_id,
    )

    # 1. Wszystkie 10 domyślnych ID z mapy awaryjnej
    fallback_ids = {v["id"]: v for v in FALLBACK_VOICESTUDIO_VOICES}
    for expected_id in (
        "ac40cdf6", "ebe9e232", "6ba08ea7", "e92f7e3f", "53a45846",
        "d77572db", "71567259", "aad2554b", "04279f83", "91f28acb",
    ):
        assert expected_id in fallback_ids

    # 2. Parsowanie surowego wyjścia `voicestudio voices list` (TSV z prawdziwego CLI)
    raw_tsv = (
        "53a45846\tMarek\tPolish\tclone\t2026-12-04 09:29\t53a45846.wav\tprzykładowy tekst\n"
        "91f28acb\tPolish Narrator\tPolish\tdesign\t2026-12-04 08:31\t\topis\n"
        "aad2554b\tLektor 1\tPolish\tclone\t2026-12-04 08:46\taad2554b.wav\topis\n"
    )
    parsed = VoiceStudioAudioEngine.parse_voices_cli_output(raw_tsv)
    assert len(parsed) == 3
    assert parsed[0] == {"id": "53a45846", "name": "Marek", "language": "Polish", "kind": "clone"}
    assert parsed[1] == {"id": "91f28acb", "name": "Polish Narrator", "language": "Polish", "kind": "design"}

    # 3. Resolver ID: bezpośrednie ID, nazwa case-insensitive oraz fallback dla usuniętego głosu
    logs: list[str] = []
    assert resolve_voicestudio_voice_id("53a45846", parsed, log_cb=logs.append) == "53a45846"
    assert resolve_voicestudio_voice_id("marek", parsed, log_cb=logs.append) == "53a45846"
    assert resolve_voicestudio_voice_id("lektor 1", parsed, log_cb=logs.append) == "aad2554b"
    assert resolve_voicestudio_voice_id("Polish Narrator", parsed, log_cb=logs.append) == "91f28acb"

    logs.clear()
    fallback_res = resolve_voicestudio_voice_id("nieistniejacy_stary_glos", parsed, log_cb=logs.append)
    assert fallback_res == DEFAULT_POLISH_VOICE_ID == "53a45846"
    assert any("53a45846" in msg for msg in logs)

    # Gdy nie ma 53a45846, powinien wybrać pierwszy polski głos z listy
    custom_pl = [
        {"id": "demo0001", "name": "Demo Voice", "language": "English", "kind": "clone"},
        {"id": "6ba08ea7", "name": "Ola", "language": "Polish", "kind": "clone"},
    ]
    assert resolve_voicestudio_voice_id("missing", custom_pl) == "6ba08ea7"

    # 4. Endpoint GET /api/voicestudio/voices + UI selektor
    async def fake_fetch(cls, cli_cmd="voicestudio", timeout_sec=30):
        return parsed, "cli", None

    monkeypatch.setattr(VoiceStudioAudioEngine, "fetch_voicestudio_voices", classmethod(fake_fetch))
    client = TestClient(app)
    resp = client.get("/api/voicestudio/voices")
    assert resp.status_code == 200
    body = resp.json()
    assert body["default_voice_id"] == "53a45846"
    assert body["source"] == "cli"
    assert body["voices"][0]["id"] == "53a45846"
    assert body["voices"][0]["label"] == "Marek — Polish (clone)"

    ui_src = _read_ui_sources()
    for token in (
        'id="vs-voice-select"',
        'id="vs-voices-refresh-btn"',
        "/api/voicestudio/voices",
        "loadVoiceStudioSelect",
    ):
        assert token in ui_src


def test_notebooklm_close_open_dropdowns_and_safe_generate_click() -> None:
    """Weryfikuje zamykanie nakładki `.cdk-overlay-transparent-backdrop` oraz bezpieczny fallback kliknięcia Generate."""
    import asyncio
    from engines.visual.notebooklm_engine import NotebookLMVisualEngine, close_open_dropdowns

    # 1. close_open_dropdowns wysyła Escape i czeka na state="hidden" do 1500ms
    actions: list[tuple[Any, ...]] = []

    class FakeBackdropLocator:
        def __init__(self, visible: bool = True) -> None:
            self._visible = visible

        @property
        def first(self):
            return self

        @property
        def last(self):
            return self

        async def count(self) -> int:
            return 1 if self._visible else 0

        async def is_visible(self) -> bool:
            return self._visible

        async def wait_for(self, state: str = "visible", timeout: int = 1500) -> None:
            actions.append(("backdrop_wait", state, timeout))
            if state == "hidden":
                self._visible = False

    class FakeKeyboard:
        async def press(self, key: str) -> None:
            actions.append(("key", key))

    class FakeDropdownPage:
        def __init__(self, backdrop: FakeBackdropLocator) -> None:
            self.backdrop = backdrop
            self.keyboard = FakeKeyboard()

        def locator(self, selector: str):
            if "cdk-overlay-transparent-backdrop" in selector:
                return self.backdrop
            return FakeBackdropLocator(visible=False)

    bd = FakeBackdropLocator(visible=True)
    asyncio.run(close_open_dropdowns(FakeDropdownPage(bd)))
    assert ("key", "Escape") in actions
    assert ("backdrop_wait", "hidden", 1500) in actions
    assert bd._visible is False

    # 2. Sprawdzenie zawężonego lokatora modalu oraz 3-stopniowego fallbacku kliknięcia Generate
    click_trace: list[str] = []

    class FakeGenerateButton:
        def __init__(self, fail_normal: bool = True, fail_force: bool = True) -> None:
            self.fail_normal = fail_normal
            self.fail_force = fail_force

        @property
        def last(self):
            return self

        async def count(self) -> int:
            return 1

        async def is_visible(self) -> bool:
            return True

        async def is_enabled(self) -> bool:
            return True

        async def wait_for(self, state: str = "visible", timeout: int = 5000) -> None:
            return None

        async def click(self, force: bool = False, timeout: int = 5000) -> None:
            click_trace.append(f"click(force={force})")
            if not force and self.fail_normal:
                raise RuntimeError("cdk-overlay-transparent-backdrop intercepts pointer events")
            if force and self.fail_force:
                raise RuntimeError("still intercepted on force")

        async def evaluate(self, script: str) -> None:
            click_trace.append(f"evaluate:{script}")

    class FakeEmptyLocator:
        @property
        def first(self):
            return self

        @property
        def last(self):
            return self

        async def count(self) -> int:
            return 0

        async def is_visible(self) -> bool:
            return False

    class FakeDialogLocator:
        def __init__(self, gen_btn: FakeGenerateButton) -> None:
            self._gen_btn = gen_btn

        @property
        def last(self):
            return self

        async def count(self) -> int:
            return 1

        def locator(self, selector: str):
            if "Generate" in selector or "Generuj" in selector:
                return self._gen_btn
            return FakeEmptyLocator()

        def get_by_text(self, *_args, **_kwargs):
            return FakeEmptyLocator()

    class FakeModalPage:
        def __init__(self, gen_btn: FakeGenerateButton) -> None:
            self._dialog = FakeDialogLocator(gen_btn)
            self.keyboard = FakeKeyboard()

        def locator(self, selector: str):
            if "mat-dialog-container" in selector:
                return self._dialog
            return FakeBackdropLocator(visible=False)

        async def wait_for_timeout(self, ms: int) -> None:
            click_trace.append(f"wait:{ms}")

    cfg = load_config(ROOT_DIR / "config.json")
    engine = NotebookLMVisualEngine(cfg)
    logs: list[str] = []
    ok = asyncio.run(
        engine._fill_customize_slide_deck_dialog(
            FakeModalPage(FakeGenerateButton(fail_normal=True, fail_force=True)),
            combined_prompt="",
            nlm_format="",
            nlm_length="",
            nlm_language="",
            log_cb=logs.append,
        )
    )
    assert ok is True
    assert click_trace == [
        "click(force=False)",
        "wait:300",
        "click(force=True)",
        "evaluate:el => el.click()",
    ]
    assert any("intercepts pointer events" in msg for msg in logs)
    assert any("el.click()" in msg for msg in logs)


def test_sound_fx_web_audio_and_ui_controls() -> None:
    """Weryfikuje moduł SoundFX (Web Audio API), powiadomienia systemowe i kontrolki UI."""
    ui_src = _read_ui_sources()
    for token in (
        "class SoundFXEngine",
        "avf_sound_enabled",
        "avf_sound_volume",
        "AudioContext",
        "ctx.resume()",
        "playStart()",
        "playStep(",
        "playSuccess()",
        "playError()",
        "Notification.requestPermission",
        "AI Video Factory — Gotowe!",
        "AI Video Factory — Błąd",
        'id="sound-toggle-btn"',
        'id="sound-settings-card"',
        'id="settings-sound-enabled"',
        'id="settings-sound-volume"',
        'id="sound-test-step-btn"',
        'id="sound-test-success-btn"',
        'id="sound-test-error-btn"',
    ):
        assert token in ui_src


def test_subtitle_clamp_fail_fast_and_resume_checkpoints(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje limit shadow_depth<=40, clamp, walidację Fail-Fast na 0% oraz checkpointy Resume."""
    import asyncio
    import hashlib
    import json
    from engines.base import AudioAsset, JobState, VisualAsset
    from engines.subtitles.ass_generator import SubtitleStyleConfig
    from pipeline import VideoPipelineManager
    import main as main_mod

    # 1. Podniesiony limit shadow_depth <= 40 + clampowanie wartości spoza zakresu
    clamped = SubtitleStyleConfig(
        shadow_depth=24.0,
        shadow_distance=30.0,
        font_size=999,
        outline_width=-5.0,
        pos_x_pct=150.0,
        box_opacity=500,
    )
    assert clamped.shadow_depth == 24.0
    assert clamped.shadow_distance == 30.0
    assert clamped.font_size == 140
    assert clamped.outline_width == 0.0
    assert clamped.pos_x_pct == 90.0
    assert clamped.box_opacity == 100

    clamped_max = SubtitleStyleConfig(shadow_depth=99.0)
    assert clamped_max.shadow_depth == 40.0

    # 2. Fail-Fast w POST /api/start zanim ruszy pipeline (np. zły enum animacji lub prędkość)
    called_pipeline = False

    def spy_create_auto_job(*_args, **_kwargs):
        nonlocal called_pipeline
        called_pipeline = True
        raise AssertionError("Pipeline nie powinien ruszyć przy błędzie walidacji Fail-Fast!")

    monkeypatch.setattr(main_mod.PIPELINE, "create_auto_job", spy_create_auto_job)
    client = TestClient(app)

    bad_style_resp = client.post(
        "/api/start",
        json={
            "topics": ["Test"],
            "visual_engine": "tailwind",
            "subtitle_style": {"animation": "nieistniejaca_animacja"},
        },
    )
    assert bad_style_resp.status_code == 400
    assert "Błąd walidacji stylu napisów" in bad_style_resp.json()["detail"]
    assert called_pipeline is False

    bad_speed_resp = client.post(
        "/api/start",
        json={
            "topics": ["Test"],
            "visual_engine": "tailwind",
            "voicestudio": {"speed": 9.9},
        },
    )
    assert bad_speed_resp.status_code == 400
    assert called_pipeline is False

    # 3. Checkpointy Smart Cache / Resume (slajdy + audio > 10 KB + segmenty FFmpeg)
    temp_root = tmp_path / "temp"
    output_root = tmp_path / "output"
    music_root = tmp_path / "music"
    temp_root.mkdir()
    output_root.mkdir()
    music_root.mkdir()

    topic_label = "Test Resume Pipeline"
    cache_digest = hashlib.sha1(f"{topic_label}|tailwind|16:9".encode("utf-8")).hexdigest()[:8]
    cache_sub_dir = temp_root / "resume_cache" / f"test_resume_pipeline_16x9_{cache_digest}"
    visuals_dir = cache_sub_dir / "visuals"
    audio_dir = cache_sub_dir / "audio"
    visuals_dir.mkdir(parents=True)
    audio_dir.mkdir(parents=True)

    slide_png = visuals_dir / "nlm_01.png"
    slide_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 4096)
    cached_asset = VisualAsset(
        slide_id="nlm_01",
        index=1,
        image_path=str(slide_png),
        narration="Slajd z cache.",
        subtitle_text="Slajd z cache.",
        tts_text="Slajd z cache.",
    )
    (visuals_dir / "visuals_manifest.json").write_text(
        json.dumps([cached_asset.model_dump()], ensure_ascii=False),
        encoding="utf-8",
    )

    cached_wav = audio_dir / "nlm_01.wav"
    cached_wav.write_bytes(b"RIFF" + b"\x00" * 16000)  # > 10 KB

    class DummyVisualEngine:
        async def render_slides(self, **_kwargs):
            raise AssertionError("Generator slajdów nie powinien być wywołany przy Resume z cache!")

    class DummyAudioEngine:
        async def synthesize(self, **_kwargs):
            raise AssertionError("VoiceStudio synthesize nie powinno być wywołane przy cache audio > 10 KB!")

    class DummyRegistry:
        def get_visual_engine(self, *_args):
            return DummyVisualEngine()

        def get_audio_engine(self, *_args):
            return DummyAudioEngine()

    compose_calls: list[dict[str, Any]] = []

    async def fake_compose(
        self,
        visuals,
        audios,
        output_path,
        work_dir,
        aspect_ratio="16:9",
        burn_subtitles=True,
        music_path=None,
        log_cb=None,
        subtitle_style=None,
        resume_from_cache=True,
        transitions=None,
        **_kwargs,
    ):
        compose_calls.append(
            {
                "work_dir": work_dir,
                "visuals": len(visuals),
                "audios": len(audios),
                "resume_from_cache": resume_from_cache,
            }
        )
        output_path.write_bytes(b"MP4")
        return output_path

    monkeypatch.setattr(FFmpegComposer, "compose", fake_compose)

    mgr = VideoPipelineManager(tmp_path, DummyRegistry())
    job_id = "job_resume_test"
    mgr.jobs[job_id] = JobState(
        job_id=job_id,
        status="running",
        visual_engine="tailwind",
        audio_engine="voicestudio",
        aspect_ratio="16:9",
        topics=[topic_label],
        total_topics=1,
    )
    mgr._subscribers[job_id] = []

    cfg = load_config(ROOT_DIR / "config.json")
    asyncio.run(
        mgr._render_one_source(
            job_id=job_id,
            config=cfg,
            source={"project_title": topic_label, "slides": []},
            topic_label=topic_label,
            topic_idx=1,
            total_topics=1,
            job_dir=temp_root / job_id,
            temp_root=temp_root,
            output_root=output_root,
            music_root=music_root,
            resume_from_cache=True,
        )
    )
    logs_joined = "\n".join(mgr.jobs[job_id].logs)
    assert "[Resume] Używam istniejących slajdów z dysku (1 plików)" in logs_joined
    assert "[Resume] Audio już istnieje (nlm_01.wav) — pomijam" in logs_joined
    assert compose_calls and compose_calls[0]["resume_from_cache"] is True

    # 4. FFmpegComposer._is_valid_segment odrzuca < 10 KB, przyjmuje poprawne pliki
    bad_seg = tmp_path / "seg_small.mp4"
    bad_seg.write_bytes(b"0" * 500)
    assert FFmpegComposer._is_valid_segment(bad_seg) is False

    # 5. Endpoint /api/jobs/{job_id}/resume (404 dla nieznanego + UI tokeny)
    assert client.post("/api/jobs/nieznany_id_999/resume").status_code == 404

    ui_src = _read_ui_sources()
    for token in (
        "function formatApiError(",
        'id="resume-from-cache"',
        'id="resume-job-btn"',
        "Wznawiaj z cache (pomijaj gotowe slajdy/audio)",
        "Wznów od przerwanego etapu",
        'max="40"',
    ):
        assert token in ui_src


def test_learning_os_shell_and_soon_modules() -> None:
    """Weryfikuje powłokę Learning OS w sidebarze, zakładki `soon` i zachowanie AI Video Factory."""
    ui_src = _read_ui_sources()
    for token in (
        "Learning OS",
        "AI Video Factory",
        "Fiszki",
        "Desk Dash",
        "Canva Bulk Create",
        "Notebook Manager",
        'data-os-module="video-factory"',
        'data-os-module="fiszki"',
        'data-os-module="desk-dash"',
        'data-os-module="canva-bulk"',
        'data-os-module="notebook-manager"',
        'id="os-module-video-factory"',
        'id="os-module-soon"',
        'id="os-back-to-video-factory-btn"',
        "Wróć do AI Video Factory",
        "Wkrótce w Learning OS",
        "function switchOsModule(",
    ):
        assert token in ui_src


def test_learning_os_home_dashboard_and_back_buttons() -> None:
    """Weryfikuje ekran startowy Menu / Dashboard (`home`) i przyciski powrotu w każdym trybie."""
    ui_src = _read_ui_sources()
    for token in (
        'id="os-module-home"',
        'data-os-module="home"',
        "Learning OS — Menu / Dashboard",
        "Wróć do Menu / Dashboard",
        'id="studio-back-home-btn"',
        'id="gallery-back-home-btn"',
        'id="settings-back-home-btn"',
        'id="os-soon-back-home-btn"',
        'id="dash-status-vf"',
        'id="dash-status-voicestudio"',
        'id="dash-status-canva"',
        'id="dash-job-status-text"',
        'id="dash-open-logs-btn"',
        "activeModule: 'home'",
    ):
        assert token in ui_src


def test_desk_dash_service_and_endpoints(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje aktywny moduł Desk Dash: walidację JSON, zapis/usuwanie zestawów oraz endpointy."""
    import main as main_mod
    from engines.learning_os import DeskDashService

    svc = DeskDashService(tmp_path)
    monkeypatch.setattr(main_mod, "DESK_DASH_SERVICE", svc)
    client = TestClient(app)

    # 1. Domyślny zestaw startowy
    res_list = client.get("/api/desk-dash/decks")
    assert res_list.status_code == 200
    assert len(res_list.json()["decks"]) == 1

    # 2. Walidacja błędnego JSON
    bad_val = client.post("/api/desk-dash/decks/validate", json={"raw_json": "{bad"}).json()
    assert bad_val["valid"] is False and bad_val["errors"]

    # 3. Walidacja i zapis poprawnego zestawu
    valid_deck = {
        "schemaVersion": 1,
        "id": "quiz-python-test",
        "title": "Python Quiz",
        "subject": "Informatyka",
        "questions": [
            {
                "id": "q1",
                "type": "abc",
                "question": "Co zwraca len([1, 2, 3])?",
                "options": ["2", "3", "4"],
                "correctIndex": 1,
                "explanation": "Lista ma 3 elementy.",
            }
        ],
    }
    ok_val = client.post("/api/desk-dash/decks/validate", json={"raw_json": json.dumps(valid_deck)}).json()
    assert ok_val["valid"] is True and ok_val["card_count"] == 1

    saved = client.post("/api/desk-dash/decks", json={"raw_json": valid_deck})
    assert saved.status_code == 200
    assert any(d["id"] == "quiz-python-test" for d in saved.json()["decks"])

    deleted = client.delete("/api/desk-dash/decks/quiz-python-test")
    assert deleted.status_code == 200
    assert all(d["id"] != "quiz-python-test" for d in deleted.json()["decks"])

    ui_src = _read_ui_sources()
    for token in (
        'id="os-module-desk-dash"',
        'id="desk-dash-back-home-btn"',
        'id="desk-dash-iframe"',
        "/desk-dash-app/",
        'id="dd-reload-iframe-btn"',
        'id="dd-fullscreen-btn"',
        'id="dd-open-app-btn"',
    ):
        assert token in ui_src


def test_canva_bulk_auto_unzip_consent_and_1800_schedule(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje nowy przepływ Canva Bulk Create: trwałe ścieżki, auto-unzip .zip, zgodę oraz planowanie na 18:00."""
    import time
    import zipfile
    from datetime import date, datetime
    import main as main_mod
    from engines.learning_os import (
        CANVA_BULK_TEMPLATE_URL,
        DEFAULT_RIDDLES_PROMPT,
        CanvaBulkService,
        compute_next_18_00_slot,
    )

    # 1. Test logiki planowania 18:00
    before_18 = datetime(2026, 12, 5, 14, 30, 0)
    assert compute_next_18_00_slot(set(), now=before_18) == datetime(2026, 12, 5, 18, 0, 0)
    assert compute_next_18_00_slot({date(2026, 12, 5)}, now=before_18) == datetime(2026, 12, 6, 18, 0, 0)

    after_18 = datetime(2026, 12, 5, 19, 15, 0)
    assert compute_next_18_00_slot(set(), now=after_18) == datetime(2026, 12, 6, 18, 0, 0)
    assert compute_next_18_00_slot({date(2026, 12, 6), date(2026, 12, 7)}, now=after_18) == datetime(
        2026, 12, 8, 18, 0, 0
    )

    # 2. Przygotowanie izolowanego serwisu + paczki .zip w folderze pobierania
    svc = CanvaBulkService(tmp_path, tmp_path / "clips_out")
    monkeypatch.setattr(main_mod, "CANVA_BULK_SERVICE", svc)

    dl_dir = tmp_path / "Downloads"
    dl_dir.mkdir(parents=True, exist_ok=True)
    target_dir = tmp_path / "YouTubeVideos"
    target_dir.mkdir(parents=True, exist_ok=True)

    zip_path = dl_dir / "canva_30_zagadek.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        for i in range(1, 5):
            zf.writestr(f"clip_{i:02d}.mp4", b"mp4mock")

    with TestClient(app) as client:
        st0 = client.get("/api/canva-bulk/state")
        assert st0.status_code == 200
        assert st0.json()["template_url"] == CANVA_BULK_TEMPLATE_URL
        assert st0.json()["default_prompt"] == DEFAULT_RIDDLES_PROMPT

        # Trwały zapis ścieżek
        f_res = client.post(
            "/api/canva-bulk/folders",
            json={
                "downloads_dir": str(dl_dir),
                "target_video_dir": str(target_dir),
                "auto_watch": True,
            },
        )
        assert f_res.status_code == 200
        assert f_res.json()["folder_config"]["downloads_dir"] == str(dl_dir)
        assert f_res.json()["folder_config"]["target_video_dir"] == str(target_dir)

        # Auto-unzip do stagingu BEZ automatycznego przenoszenia do target_dir
        scan_res = client.post("/api/canva-bulk/scan-zips")
        assert scan_res.status_code == 200
        scan_data = scan_res.json()
        assert scan_data["newly_unzipped"] == 4
        assert len(scan_data["pending_move"]) == 4
        assert list(target_dir.glob("*.mp4")) == []

        # Zgoda użytkownika -> przeniesienie plików i wyznaczenie kolejnych dni na 18:00
        app_res = client.post("/api/canva-bulk/move/approve")
        assert app_res.status_code == 200
        app_data = app_res.json()
        assert app_data["pending_move"] == []
        assert len(list(target_dir.glob("*.mp4"))) == 4
        assert len(app_data["clips"]) == 4
        assert all(c["scheduled_at"].endswith("18:00") for c in app_data["clips"])
        dates = [c["scheduled_date"] for c in app_data["clips"]]
        assert len(set(dates)) == 4

        # Kolejka YouTube (tryb testowy simulate)
        cfg_res = client.post(
            "/api/canva-bulk/settings",
            json={"upload_mode": "simulate", "interval_seconds": 0, "daily_limit": 30, "privacy": "unlisted"},
        )
        assert cfg_res.status_code == 200

        pub_res = client.post("/api/canva-bulk/publish/start")
        assert pub_res.status_code == 200
        deadline = time.time() + 10.0
        final_state = client.get("/api/canva-bulk/state").json()
        while final_state["publisher"]["state"] in ("running", "paused") and time.time() < deadline:
            time.sleep(0.1)
            final_state = client.get("/api/canva-bulk/state").json()

        assert final_state["counts"]["uploaded"] == 4
        assert all(c["youtube_url"].startswith("https://youtube.com/shorts/sim_clip_") for c in final_state["clips"])

    ui_src = _read_ui_sources()
    for token in (
        'id="os-module-canva-bulk"',
        'id="canva-bulk-back-home-btn"',
        CANVA_BULK_TEMPLATE_URL,
        DEFAULT_RIDDLES_PROMPT,
        "https://gemini.google.com/app",
        "https://chatgpt.com",
        "Wróć do szablonu w Canvie",
        "Bulk Create",
        'id="cb-downloads-dir-input"',
        'id="cb-target-dir-input"',
        'id="cb-move-consent-card"',
        'id="cb-consent-approve-btn"',
        'id="cb-consent-cancel-btn"',
        'id="cb-pub-start-btn"',
    ):
        assert token in ui_src
    assert 'id="cb-table-input"' not in ui_src
    assert 'id="cb-parse-btn"' not in ui_src


def test_notebook_manager_cache_tapnote_and_endpoints(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje aktywny moduł Notebook Manager: cache JSON, wzbogacanie TapNote, endpointy i UI."""
    import main as main_mod
    from engines.learning_os import (
        STUDIO_ARTIFACT_TYPES,
        NotebookManagerService,
        apply_tapnote_summaries_to_tree,
    )

    # 1. Sprawdzenie 10 typów generatorów Studio (8 bazowych + Timeline + Cause & Effect)
    assert len(STUDIO_ARTIFACT_TYPES) == 10
    assert {a["id"] for a in STUDIO_ARTIFACT_TYPES} == {
        "audio_overview",
        "video_overview",
        "report",
        "quiz",
        "slide_deck",
        "mind_map",
        "flashcards",
        "infographic",
        "timeline",
        "cause_effect",
    }

    # 2. Test wzbogacania TapNote + cache JSON
    svc = NotebookManagerService(tmp_path)
    monkeypatch.setattr(main_mod, "NOTEBOOK_MANAGER_SERVICE", svc)

    nb_url = "https://notebooklm.google.com/notebook/abc-123-xyz"
    tree = {
        "id": "root",
        "label": "Polska po powstaniu styczniowym",
        "children": [
            {"id": "n1", "label": "Działalność polityczna w XIX wieku", "children": []},
        ],
    }
    tapnote_json = json.dumps(
        {
            "nodes": [
                {
                    "id": "root",
                    "label": "Polska po powstaniu styczniowym",
                    "summary": "Okres po 1864 roku przyniósł intensyfikację rusyfikacji i germanizacji, ale także rozwój pracy organicznej.",
                },
                {
                    "id": "n1",
                    "label": "Działalność polityczna w XIX wieku",
                    "summary": "W drugiej połowie XIX wieku na ziemiach polskich powstały nowoczesne partie polityczne reprezentujące różne interesy społeczne.",
                },
            ]
        },
        ensure_ascii=False,
    )
    enriched = apply_tapnote_summaries_to_tree(tree, f"```json\n{tapnote_json}\n```")
    assert "pracy organicznej" in enriched["summary"]
    assert "partie polityczne" in enriched["children"][0]["summary"]

    svc.save_cache(
        {
            "notebook_url": nb_url,
            "title": "Polska po powstaniu styczniowym",
            "sources": [{"id": "src_1", "title": "Podręcznik historii", "selected": True, "kind": "PDF"}],
            "chat_history": [],
            "artifacts": [{"id": "art_1", "title": "Mind Map (Tryb TapNote)", "artifact_type": "mind_map", "status": "Gotowy"}],
            "mind_map": enriched,
        }
    )

    with TestClient(app) as client:
        st_res = client.get("/api/notebook-manager/state", params={"notebook_url": nb_url})
        assert st_res.status_code == 200
        assert st_res.json()["mind_map"]["children"][0]["summary"].startswith("W drugiej połowie XIX wieku")

        tog = client.post(
            "/api/notebook-manager/sources/toggle",
            json={"notebook_url": nb_url, "source_id": "src_1", "selected": False},
        )
        assert tog.status_code == 200
        assert tog.json()["sources"][0]["selected"] is False

    # 3. Weryfikacja elementów UI i braku `soon` przy Notebook Manager
    ui_src = _read_ui_sources()
    for token in (
        'id="os-module-notebook-manager"',
        'id="nm-entry-view"',
        'id="nm-workspace-view"',
        'id="nm-topic-input"',
        'id="nm-create-topic-btn"',
        'id="nm-create-sources-btn"',
        'id="nm-open-existing-btn"',
        'id="nm-sources-list"',
        'id="nm-chat-messages"',
        'id="nm-studio-grid"',
        'id="nm-artifacts-list"',
        'id="nm-mindmap-modal"',
        'id="nm-mindmap-enrich-btn"',
        'id="nm-node-ask-chat-btn"',
        'id="nm-node-to-flashcards-btn"',
        'id="nm-node-to-quiz-btn"',
        "Wzbogać kafelki (styl TapNote)",
    ):
        assert token in ui_src
    assert 'data-os-module="mind-maps"' not in ui_src


def test_notebook_manager_v4_custom_artifacts_pipelines_and_filters(tmp_path, monkeypatch):
    """Sprawdza Notebook Manager v4.0: filtr ikon Material, tryb własny, Timeline, Cause & Effect, edycję TapNote, cytaty i pipeline'y."""
    from fastapi.testclient import TestClient
    from engines.learning_os.notebook_manager_service import (
        NotebookManagerService,
        is_valid_artifact_title,
        STUDIO_ARTIFACT_TYPES,
    )
    import main as app_main

    # 1. Filtr ikon Material i wierszy metadanych
    for bad in (
        "audio_spark",
        "tablet",
        "videocam",
        "flowchart",
        "auto_tab_group",
        "copy",
        "stacked_bar_chart",
        "more_vert",
        "5 sources · 2m ago",
        "  ",
    ):
        assert not is_valid_artifact_title(bad), f"Powinno odrzucić: {bad}"

    for good in (
        "Praca organiczna — Audio Overview",
        "Oś czasu powstania",
        "Podsumowanie pozytywizmu",
    ):
        assert is_valid_artifact_title(good), f"Powinno zaakceptować: {good}"

    assert len(STUDIO_ARTIFACT_TYPES) == 10
    keys = {item["id"] for item in STUDIO_ARTIFACT_TYPES}
    assert {"timeline", "cause_effect"}.issubset(keys)

    # 2. Testy endpointów v4.0
    nm = NotebookManagerService(tmp_path)
    monkeypatch.setattr(app_main, "NOTEBOOK_MANAGER_SERVICE", nm)
    nb_url = "https://notebooklm.google.com/notebook/test-v4-123"
    nm.save_cache(
        {
            "notebook_url": nb_url,
            "title": "Pozytywizm warszawski",
            "sources": [
                {"id": "src_1", "title": "Praca u podstaw.pdf", "selected": True, "kind": "PDF"},
                {"id": "src_2", "title": "Lalka — kontekst.md", "selected": True, "kind": "MD"},
            ],
            "chat_history": [
                {
                    "role": "assistant",
                    "text": "Pozytywiści stawiali na edukację [1] oraz rozwój przemysłu [2].",
                    "citations": [
                        {"num": 1, "label": "[1] Praca u podstaw.pdf", "snippet": "Edukacja ludu była fundamentem.", "source_id": "src_1", "source_title": "Praca u podstaw.pdf"},
                        {"num": 2, "label": "[2] Lalka — kontekst.md", "snippet": "Handel i przemysł budowały kapitał.", "source_id": "src_2", "source_title": "Lalka — kontekst.md"},
                    ],
                    "timestamp": "12:00",
                }
            ],
            "artifacts": [],
            "mind_map": {
                "id": "root",
                "label": "Pozytywizm warszawski",
                "summary": "Główny nurt po 1864 roku.",
                "status": "todo",
                "children": [],
            },
        }
    )

    with TestClient(app_main.app) as client:
        # Generowanie lokalne ("custom") dla timeline, cause_effect, quiz, slide_deck, mind_map
        for art_type in ("timeline", "cause_effect", "quiz", "slide_deck", "mind_map"):
            res = client.post(
                "/api/notebook-manager/studio/generate",
                json={"notebook_url": nb_url, "artifact_type": art_type, "mode": "custom"},
            )
            assert res.status_code == 200, res.text
            body = res.json()
            state_obj = body.get("state") or body
            matching = [a for a in state_obj.get("artifacts", []) if a.get("artifact_type") == art_type]
            assert matching, f"Brak artefaktu {art_type} w odpowiedzi: {body}"
            assert matching[-1]["source_origin"] == "Własny"

        # Edycja TapNote (dodanie, aktualizacja, usunięcie) + oznaczenie "Przerobiony z NLM"
        add_res = client.post(
            "/api/notebook-manager/mind-map/nodes/add",
            json={
                "notebook_url": nb_url,
                "parent_id": "root",
                "label": "Praca organiczna",
                "summary": "Rozwój gospodarki i nauki.",
                "icon": "🌱",
                "color": "#10b981",
            },
        )
        assert add_res.status_code == 200, add_res.text
        mm_arts = [a for a in add_res.json()["artifacts"] if a["artifact_type"] == "mind_map"]
        assert mm_arts and mm_arts[0]["source_origin"] in ("Własny", "Przerobiony z NLM")
        new_node_id = add_res.json()["mind_map"]["children"][-1]["id"]

        upd_res = client.post(
            "/api/notebook-manager/mind-map/nodes/update",
            json={"notebook_url": nb_url, "node_id": new_node_id, "status": "mastered", "label": "Praca organiczna (v2)"},
        )
        assert upd_res.status_code == 200, upd_res.text
        assert upd_res.json()["mind_map"]["children"][-1]["status"] == "mastered"

        del_res = client.post(
            "/api/notebook-manager/mind-map/nodes/delete",
            json={"notebook_url": nb_url, "node_id": new_node_id},
        )
        assert del_res.status_code == 200, del_res.text

        # Przypięcie odpowiedzi czatu jako źródło i jako kafelek Mapy Myśli
        pin_src = client.post(
            "/api/notebook-manager/chat/pin-source",
            json={"notebook_url": nb_url, "reply_text": "Notatka z czatu o pozytywizmie.", "title": "Notatka z czatu"},
        )
        assert pin_src.status_code == 200, pin_src.text
        assert any(s["title"] == "Notatka z czatu" for s in pin_src.json()["sources"])

        pin_map = client.post(
            "/api/notebook-manager/chat/to-mindmap",
            json={"notebook_url": nb_url, "reply_text": "Kafelek wygenerowany z odpowiedzi AI.", "title": "Wniosek AI"},
        )
        assert pin_map.status_code == 200, pin_map.text
        assert any(c["label"] == "Wniosek AI" for c in pin_map.json()["mind_map"]["children"])

        # Pipeline 1-Click: Quiz -> Desk Dash
        quiz_id = next(a["id"] for a in pin_map.json()["artifacts"] if a["artifact_type"] == "quiz")
        dd_res = client.post(
            "/api/notebook-manager/artifacts/send-to-desk-dash",
            json={"notebook_url": nb_url, "artifact_id": quiz_id},
        )
        assert dd_res.status_code == 200, dd_res.text
        assert dd_res.json().get("deck") or dd_res.json().get("deck_id")

        # Pipeline 1-Click: Slide Deck -> AI Video Factory
        deck_id = next(a["id"] for a in pin_map.json()["artifacts"] if a["artifact_type"] == "slide_deck")
        vf_res = client.post(
            "/api/notebook-manager/artifacts/prepare-video-factory",
            json={"notebook_url": nb_url, "artifact_id": deck_id},
        )
        assert vf_res.status_code == 200, vf_res.text
        assert vf_res.json().get("topic")

    # 3. Elementy UI v4.0
    ui_src = _read_ui_sources()
    for token in (
        'data-nm-cfg-mode="custom"',
        'data-nm-cfg-mode="notebooklm"',
        'id="nm-artifacts-custom-list"',
        'id="nm-artifacts-nlm-list"',
        'Mind Map v2 (Wersja własna / TapNote + Active Recall)',
        'data-nm-artifact="timeline"',
        'data-nm-artifact="cause_effect"',
        'id="nm-artifact-modal"',
        'id="nm-mm-add-toggle-btn"',
        'id="nm-node-edit-box"',
        'data-nm-chip="eli14"',
        'data-nm-chip="contradictions"',
        "Przypnij jako notatkę",
        "Dodaj jako kafelek na Mapie Myśli",
        "Wyślij do AI Video Factory",
        "Wyślij do Fiszek / Desk Dash",
    ):
        assert token in ui_src, f"Brak tokenu v4.0 w UI: {token}"


def test_notebook_manager_v5_graph_configurators_and_clean_artifacts(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje Notebook Manager v5: czyszczenie ikon, reguły konfiguratorów 1:1 NLM, szablony raportów i status `hard` w grafie v2."""
    from fastapi.testclient import TestClient
    import main as app_main
    from engines.learning_os import (
        NotebookManagerService,
        is_valid_artifact_title,
        sanitize_studio_options,
    )

    # 1. Rozszerzone filtrowanie ikon Google/Material i wierszy metadat
    for bad in (
        "podcasts",
        "slideshow",
        "quiz",
        "tablet",
        "audio_spark",
        "more_vert",
        "5 sources · 14h ago",
        "12 źródeł · 2h temu",
        "·",
    ):
        assert not is_valid_artifact_title(bad), f"Powinno odrzucić: {bad}"

    # 2. Reguły konfiguratora 1:1 z NotebookLM
    assert sanitize_studio_options("audio_overview", {"format": "Brief", "length": "Long", "language": "English"})["length"] is None
    assert sanitize_studio_options("audio_overview", {"format": "Deep Dive", "length": "Long", "language": "polski"})["length"] == "Default"
    assert sanitize_studio_options("audio_overview", {"format": "Deep Dive", "length": "Long", "language": "English"})["length"] == "Long"

    cin = sanitize_studio_options("video_overview", {"format": "Cinematic", "language": "polski", "visual_style": "Anime"})
    assert cin["language"] == "English" and cin["visual_style"] is None
    exp = sanitize_studio_options("video_overview", {"format": "Explainer", "visual_style": "Watercolor"})
    assert exp["visual_style"] == "Watercolor"

    assert sanitize_studio_options("flashcards", {"language": "polski", "length": "Long"})["length"] == "Default"
    assert sanitize_studio_options("infographic", {"language": "English", "length": "Long"})["length"] == "Long"

    # 3. Auto-czyszczenie śmieci w load_cache + endpointy v5
    nm = NotebookManagerService(tmp_path)
    monkeypatch.setattr(app_main, "NOTEBOOK_MANAGER_SERVICE", nm)
    nb_url = "https://notebooklm.google.com/notebook/test-v5-graph"
    nm.save_cache(
        {
            "notebook_url": nb_url,
            "title": "Architektura LLM",
            "sources": [{"id": "s1", "title": "Attention Is All You Need.pdf", "selected": True, "kind": "PDF"}],
            "chat_history": [],
            "artifacts": [
                {"id": "dirty_1", "title": "audio_spark", "artifact_type": "audio_overview", "source_origin": "NotebookLM"},
                {"id": "dirty_2", "title": "5 sources · 14h ago", "artifact_type": "report", "source_origin": "NotebookLM"},
                {"id": "clean_1", "title": "Architektura Transformerów", "artifact_type": "audio_overview", "source_origin": "NotebookLM"},
            ],
            "mind_map": {
                "id": "root",
                "label": "Architektura LLM",
                "icon": "🧠",
                "color": "amber",
                "status": "new",
                "summary": "Główna mapa pojęć.",
                "children": [{"id": "n1", "label": "Self-Attention", "icon": "⚡", "color": "cyan", "status": "new", "summary": "Mechanizm uwagi.", "children": []}],
            },
        }
    )

    loaded = nm.load_cache(nb_url)
    assert [a["title"] for a in loaded["artifacts"]] == ["Architektura Transformerów"]

    with TestClient(app_main.app) as client:
        tpl_res = client.get("/api/notebook-manager/reports/suggested-templates", params={"notebook_url": nb_url})
        assert tpl_res.status_code == 200
        assert len(tpl_res.json()["templates"]) >= 3

        quiz_res = client.post(
            "/api/notebook-manager/studio/generate",
            json={
                "notebook_url": nb_url,
                "artifact_type": "quiz",
                "mode": "custom",
                "options": {
                    "num_questions": "Fewer",
                    "difficulty": "Hard",
                    "include_images": "Text Only",
                    "question_types": ["Multiple Choice", "Short Answer"],
                    "language": "polski",
                },
            },
        )
        assert quiz_res.status_code == 200
        q_art = quiz_res.json()["state"]["artifacts"][0]
        assert len(q_art["payload"]["questions"]) == 3
        assert q_art["options"]["difficulty"] == "Hard"

        upd = client.post(
            "/api/notebook-manager/mind-map/nodes/update",
            json={"notebook_url": nb_url, "node_id": "n1", "status": "hard", "color": "rose"},
        )
        assert upd.status_code == 200
        assert upd.json()["mind_map"]["children"][0]["status"] == "hard"
        assert upd.json()["mind_map"]["children"][0]["color"] == "rose"

    # 4. Tokeny UI v5 (Graf poziomy v2 + mini-mapa + konfiguratory 1:1)
    ui_src = _read_ui_sources()
    for token in (
        'id="nm-mm-edges-svg"',
        'id="nm-mm-minimap"',
        'id="nm-mm-search-input"',
        'id="nm-mm-focus-branch-btn"',
        'id="nm-mm-recall-btn"',
        'id="nm-mm-progress-pill"',
        'id="nm-node-status-hard-btn"',
        'id="nm-node-breadcrumbs"',
        'id="nm-studio-config-modal"',
        "Cinematic Video jest dostępne tylko po angielsku",
        "nm-fc-card",
        "nm-info-export-png-btn",
        "Graf pojęć v2",
    ):
        assert token in ui_src, f"Brak tokenu v5 w UI: {token}"

    # 5. Rozpoznawanie typu po ikonie DOM + czyszczenie starego cache + lokalne audio TTS
    from engines.learning_os.notebook_manager_service import infer_artifact_type_from_title

    assert infer_artifact_type_from_title("Push-Through Shuffle Algorithm", icon_hint="tablet") == "slide_deck"
    assert infer_artifact_type_from_title("Omówienie rozdziału", icon_hint="audio_spark") == "audio_overview"
    assert infer_artifact_type_from_title("Zestaw pytań", icon_hint="quiz") == "quiz"

    nm.save_cache(
        {
            "notebook_url": nb_url,
            "title": "Test Audio Własne",
            "sources": [{"id": "s1", "title": "Źródło testowe.pdf", "selected": True, "kind": "PDF"}],
            "chat_history": [],
            "artifacts": [
                {"id": "old_1", "title": "Mind Map (Tryb TapNote)", "artifact_type": "mind_map"},
                {"id": "old_2", "title": "audio_spark", "type": "studio"},
                {"id": "old_3", "title": "Push-Through Shuffle Algorithm", "artifact_type": "slide_deck", "source_origin": "NotebookLM"},
            ],
            "mind_map": None,
        }
    )
    reloaded = nm.load_cache(nb_url)
    assert [a["title"] for a in reloaded["artifacts"]] == ["Mind Map", "Push-Through Shuffle Algorithm"]

    with TestClient(app_main.app) as client:
        aud_res = client.post(
            "/api/notebook-manager/studio/generate",
            json={"notebook_url": nb_url, "artifact_type": "audio_overview", "mode": "custom", "options": {"language": "polski"}},
        )
        assert aud_res.status_code == 200
        aud_art = aud_res.json()["state"]["artifacts"][0]
        assert aud_art.get("media_url", "").startswith("/api/notebook-manager/media/")
        media_res = client.get(aud_art["media_url"])
        assert media_res.status_code == 200 and len(media_res.content) > 100

    # 6. Tryb NotebookLM Studio NIE używa czatu — klika bezpośrednio panel Studio i pobiera artefakt
    import inspect
    run_src = inspect.getsource(NotebookManagerService._run_studio_generation)
    assert "fetch_mind_map_and_enrich" not in run_src
    assert "_send_chat_and_read_clean_reply" not in run_src
    assert "_apply_studio_dialog_options" in run_src
    assert "_wait_for_studio_artifact_ready" in run_src
    assert "_download_or_extract_studio_artifact" in run_src

    # 7. Mind Map NLM: brak Escape w _apply_studio_dialog_options + rekonstrukcja drzewa rodzic -> dziecko
    dlg_src = inspect.getsource(NotebookManagerService._apply_studio_dialog_options)
    assert 'press("Escape")' not in dlg_src
    assert "Generate now" in dlg_src

    tree = NotebookManagerService._build_mind_map_tree_from_coords(
        [
            {"label": "Temat główny", "x": 100, "y": 200},
            {"label": "Gałąź A", "x": 350, "y": 100},
            {"label": "Gałąź B", "x": 350, "y": 300},
            {"label": "Podwęzeł A1", "x": 600, "y": 95},
            {"label": "Podwęzeł B1", "x": 600, "y": 305},
        ]
    )
    assert tree["label"] == "Temat główny"
    assert [c["label"] for c in tree["children"]] == ["Gałąź A", "Gałąź B"]
    assert tree["children"][0]["children"][0]["label"] == "Podwęzeł A1"
    assert tree["children"][1]["children"][0]["label"] == "Podwęzeł B1"
    assert tree["summary"] == ""


def test_notebook_manager_v6_mindmap_no_chat_and_v2_players(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje v6: brak czatu/reloadu przy Mind Map NLM, Bank Błędów -> Desk Dash, Remix MP4, Audio v2, Timeline i Cause & Effect."""
    import asyncio
    import inspect
    import pytest
    from fastapi.testclient import TestClient
    import main as app_main
    from engines.learning_os import DeskDashService, NotebookManagerService

    # 1. fetch_mind_map_and_enrich NIE może tworzyć mapy przez czat i używa _get_or_open_notebook_page
    enrich_src = inspect.getsource(NotebookManagerService.fetch_mind_map_and_enrich)
    assert "if not tree:" in enrich_src
    assert "_get_or_open_notebook_page" in enrich_src
    assert "if not tree:" in enrich_src and "Brak zapisanej Mapy Myśli" in enrich_src

    dlg_src = inspect.getsource(NotebookManagerService._apply_studio_dialog_options)
    assert "dispatchEvent(new Event('input'" in dlg_src
    assert "Generate now" in dlg_src
    assert 'press("Escape")' not in dlg_src

    nm = NotebookManagerService(tmp_path)
    dd = DeskDashService(tmp_path)
    monkeypatch.setattr(app_main, "NOTEBOOK_MANAGER_SERVICE", nm)
    monkeypatch.setattr(app_main, "DESK_DASH_SERVICE", dd)

    nb_url = "https://notebooklm.google.com/notebook/test-v6-players"
    nm.save_cache(
        {
            "notebook_url": nb_url,
            "title": "Test v6",
            "sources": [{"id": "s1", "title": "Rozdział 1.pdf", "selected": True, "kind": "PDF"}],
            "chat_history": [],
            "artifacts": [
                {
                    "id": "quiz_v6",
                    "title": "Quiz testowy",
                    "artifact_type": "quiz",
                    "source_origin": "NotebookLM",
                    "status": "Gotowy",
                    "payload": {
                        "questions": [
                            {"id": "q1", "question": "Pytanie 1", "options": ["A", "B"], "correctIndex": 0},
                            {"id": "q2", "question": "Pytanie 2 (błędne)", "options": ["X", "Y"], "correctIndex": 1},
                        ]
                    },
                },
                {
                    "id": "vid_v6",
                    "title": "Wideo testowe",
                    "artifact_type": "video_overview",
                    "source_origin": "NotebookLM",
                    "status": "Gotowy",
                    "media_url": "/api/notebook-manager/media/demo_clip.mp4",
                    "payload": {"summary": "Krótkie podsumowanie klipu."},
                },
            ],
            "mind_map": None,
        }
    )

    with pytest.raises(ValueError, match="Brak zapisanej Mapy Myśli"):
        asyncio.run(nm.fetch_mind_map_and_enrich(nb_url, force_enrich=True))

    with TestClient(app_main.app) as client:
        # 2. Bank Błędów -> Desk Dash (tylko wybrane pytanie q2)
        bank_res = client.post(
            "/api/notebook-manager/artifacts/send-to-desk-dash",
            json={"notebook_url": nb_url, "artifact_id": "quiz_v6", "only_question_ids": ["q2"]},
        )
        assert bank_res.status_code == 200
        deck = bank_res.json()["deck"]
        assert "(Bank Błędów)" in deck["title"]
        assert len(deck["questions"]) == 1
        assert deck["questions"][0]["id"] == "q2"

        # 3. Video Overview Remix -> AI Video Factory zwraca ścieżkę wideo
        rem_res = client.post(
            "/api/notebook-manager/artifacts/prepare-video-factory",
            json={"notebook_url": nb_url, "artifact_id": "vid_v6"},
        )
        assert rem_res.status_code == 200
        assert rem_res.json()["media_url"] == "/api/notebook-manager/media/demo_clip.mp4"
        assert rem_res.json()["local_video_path"].endswith("demo_clip.mp4")

    # 4. Tokeny UI v6 (Timeline search, Cause & Effect Active Recall + SVG strzałki, Audio v2, Quiz v2, Video Remix)
    ui_src = _read_ui_sources()
    for token in (
        'id="nm-timeline-search"',
        'id="nm-ce-recall-toggle"',
        'id="nm-audio-pause-ask-btn"',
        'id="nm-audio-resume-btn"',
        'id="nm-quiz-retry-wrong-btn"',
        'id="nm-quiz-send-dd-btn"',
        'id="nm-quiz-goto-dd-btn"',
        'id="nm-video-remix-vf-btn"',
        'id="vf-remix-source-banner"',
    ):
        assert token in ui_src, f"Brak tokenu v6 w UI: {token}"


def test_notebook_manager_v7_report_slides_infographic_and_title_refresh(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje v7: Report Highlight->Fiszka, Slide Deck edycja, Infographic Magic Layers + PDF oraz pełne drzewo Mind Map."""
    import base64
    from io import BytesIO
    from fastapi.testclient import TestClient
    from PIL import Image
    import main as app_main
    from engines.learning_os import NotebookManagerService

    nm = NotebookManagerService(tmp_path)
    monkeypatch.setattr(app_main, "NOTEBOOK_MANAGER_SERVICE", nm)

    nb_url = "https://notebooklm.google.com/notebook/test-v7-features"
    nm.save_cache(
        {
            "notebook_url": nb_url,
            "title": "Fałszywe tasowanie",
            "sources": [{"id": "s1", "title": "Techniki karciane.pdf", "selected": True, "kind": "PDF"}],
            "chat_history": [],
            "artifacts": [
                {
                    "id": "deck_v7",
                    "title": "Prezentacja",
                    "artifact_type": "slide_deck",
                    "source_origin": "NotebookLM",
                    "status": "Gotowy",
                    "payload": {"slides": [{"index": 1, "title": "Wstęp", "subtitle_text": "Stary opis."}]},
                },
                {
                    "id": "info_v7",
                    "title": "Infografika",
                    "artifact_type": "infographic",
                    "source_origin": "NotebookLM",
                    "status": "Gotowy",
                    "payload": {
                        "headline": "Statystyki",
                        "stats": [{"label": "Źródła", "value": "5", "detail": "PDF"}],
                        "takeaways": ["Pierwszy wniosek"],
                    },
                },
            ],
            "mind_map": None,
        }
    )

    with TestClient(app_main.app) as client:
        # 1. Raport Highlight -> Fiszka
        fc_res = client.post(
            "/api/notebook-manager/flashcards/from-selection",
            json={"notebook_url": nb_url, "selection_text": "Tasowanie Push-Through utrzymuje kolejność całej talii kart."},
        )
        assert fc_res.status_code == 200
        assert "Push-Through" in fc_res.json()["card"]["back"]

        # 2. Slide Deck v2 edycja notatek prezentera
        sl_res = client.post(
            "/api/notebook-manager/artifacts/update-slides",
            json={
                "notebook_url": nb_url,
                "artifact_id": "deck_v7",
                "slides": [{"index": 1, "title": "Wstęp v2", "subtitle_text": "Nowa notatka lektora."}],
            },
        )
        assert sl_res.status_code == 200
        updated_deck = next(a for a in sl_res.json()["artifacts"] if a["id"] == "deck_v7")
        assert updated_deck["payload"]["slides"][0]["subtitle_text"] == "Nowa notatka lektora."

        # 3. Infographic v2 Magic Layers + PDF export
        ml_res = client.post(
            "/api/notebook-manager/infographic/magic-layers",
            json={"notebook_url": nb_url, "artifact_id": "info_v7"},
        )
        assert ml_res.status_code == 200
        ml_data = ml_res.json()
        assert ml_data["background_url"].startswith("/api/notebook-manager/media/")
        assert len(ml_data["layers"]) >= 2 and all("x" in l and "text" in l for l in ml_data["layers"])

        buf = BytesIO()
        Image.new("RGB", (320, 200), color=(11, 14, 20)).save(buf, format="PNG")
        data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        pdf_res = client.post(
            "/api/notebook-manager/infographic/export-pdf",
            json={"png_data_url": data_url, "title": "Test PDF"},
        )
        assert pdf_res.status_code == 200
        assert pdf_res.content.startswith(b"%PDF-")

    # 4. Pełne etykiety w Mind Map (bez limitu 100 znaków) i tokeny UI v7
    long_lbl = "Bardzo długi tytuł gałęzi mapy myśli " * 4
    tree = NotebookManagerService._build_mind_map_tree_from_coords([{"label": long_lbl.strip(), "x": 100, "y": 100}])
    assert len(tree["label"]) > 100

    ui_src = _read_ui_sources()
    for token in (
        'id="nm-report-highlight-menu"',
        'id="nm-hl-explain-btn"',
        'id="nm-hl-flashcard-btn"',
        'id="nm-hl-mindmap-btn"',
        'id="nm-deck-presenter-panel"',
        'id="nm-deck-to-vf-btn"',
        'id="nm-slide-ask-chat-btn"',
        'id="nm-info-magic-layers-btn"',
        'id="nm-info-walkthrough-btn"',
        'id="nm-info-export-png-btn"',
        'id="nm-info-export-pdf-btn"',
        'id="nm-info-canvas"',
        'id="nm-artifacts-trash-section"',
        'id="nm-empty-trash-btn"',
        "Usuń do kosza",
    ):
        assert token in ui_src, f"Brak tokenu v7 w UI: {token}"

    # 5. Odrzucanie fałszywych kafelków generatorów + trwały Kosz (trash -> restore -> delete-permanent)
    from engines.learning_os import is_valid_artifact_title
    for fake_tile in ("Audio Overview", "Video Overview", "Reports", "Slide Deck", "Mind Map", "Flashcards", "Infographic"):
        assert not is_valid_artifact_title(fake_tile), f"Powinno odrzucić fałszywy kafelek: {fake_tile}"

    with TestClient(app_main.app) as client:
        tr = client.post("/api/notebook-manager/artifacts/trash", json={"notebook_url": nb_url, "artifact_id": "deck_v7"})
        assert tr.status_code == 200
        assert any(a["id"] == "deck_v7" for a in tr.json()["trash"])
        assert not any(a["id"] == "deck_v7" for a in tr.json()["artifacts"])

        # Po ponownym odczycie z dysku artefakt nadal jest w koszu (trwałe)
        reloaded_state = nm.load_cache(nb_url)
        assert any(a["id"] == "deck_v7" for a in reloaded_state["trash"])

        rs = client.post("/api/notebook-manager/artifacts/restore", json={"notebook_url": nb_url, "artifact_id": "deck_v7"})
        assert rs.status_code == 200
        assert any(a["id"] == "deck_v7" for a in rs.json()["artifacts"])

        client.post("/api/notebook-manager/artifacts/trash", json={"notebook_url": nb_url, "artifact_id": "deck_v7"})
        dp = client.post("/api/notebook-manager/artifacts/delete-permanent", json={"notebook_url": nb_url, "artifact_id": "deck_v7"})
        assert dp.status_code == 200
        assert not any(a["id"] == "deck_v7" for a in dp.json()["trash"])


def test_universal_media_and_slide_transitions(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje uniwersalne kodowanie MP4/WAV/MP3, overlap przejść slajdów oraz tokeny UI."""
    import shutil
    import subprocess
    import wave

    from engines.composer.universal_media import ensure_universal_mp4, export_universal_audio
    from engines.transition_timing import transition_overlap

    assert transition_overlap({"enabled": True, "default_type": "none", "duration": 0.4}, 0) == 0.0
    assert transition_overlap({"enabled": True, "default_type": "cross_dissolve", "duration": 0.4}, 0) == 0.4
    assert transition_overlap(
        {
            "enabled": True,
            "default_type": "cross_dissolve",
            "duration": 0.4,
            "pairs": {"0": {"type": "slide_left", "duration": 0.7}},
        },
        0,
    ) == 0.7

    html_text = _read_ui_sources()
    for token in (
        "nm-audio-export-wav-btn",
        "nm-audio-export-mp3-btn",
        "nm-tr-enabled",
        "nm-tr-default",
        "nm-tr-duration",
        "data-nm-tr-pair",
        "vfSlideDeckTransitions",
    ):
        assert token in html_text, f"Brak tokenu UI: {token}"

    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffmpeg_bin or not ffprobe_bin:
        return

    wav_src = tmp_path / "src_mono.wav"
    with wave.open(str(wav_src), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(b"\x00\x00" * 24000)

    raw_mp4 = tmp_path / "raw_input.mp4"
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x240:d=1",
            "-i",
            str(wav_src),
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            "-shortest",
            str(raw_mp4),
        ],
        check=True,
        capture_output=True,
    )

    univ_mp4 = tmp_path / "universal.mp4"
    ensure_universal_mp4(raw_mp4, univ_mp4)
    assert univ_mp4.exists()

    probe = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,sample_rate,channels,pix_fmt",
            "-of",
            "json",
            str(univ_mp4),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    streams = json.loads(probe.stdout)["streams"]
    v_stream = next(s for s in streams if s["codec_type"] == "video")
    a_stream = next(s for s in streams if s["codec_type"] == "audio")
    assert v_stream["codec_name"] == "h264"
    assert v_stream["pix_fmt"] == "yuv420p"
    assert a_stream["codec_name"] == "aac"
    assert str(a_stream["sample_rate"]) == "48000"
    assert int(a_stream["channels"]) == 2


def test_elevenlabs_engine_and_voices_timeout_fallback(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje rejestrację ElevenLabs, syntezę z FFmpeg 48kHz, timeout 5s i domyślny Edge Neural w komiksie."""
    import asyncio
    import subprocess
    from engines.audio.elevenlabs_engine import ElevenLabsAudioEngine
    from engines.audio.voices_catalog import VoiceCatalogService
    from engines.learning_os.notebook_manager.comic.processor import DEFAULT_COMIC_CAST

    assert DEFAULT_COMIC_CAST["narrator"] == "pl-PL-MarekNeural"
    assert DEFAULT_COMIC_CAST["speaker_m"] == "pl-PL-MarekNeural"
    assert DEFAULT_COMIC_CAST["speaker_f"] == "pl-PL-ZofiaNeural"

    registry = EngineRegistry().discover()
    audio_ids = {m["engine_id"] for m in registry.list_audio_engines()}
    assert "elevenlabs" in audio_ids

    # 1. Timeout 5s w list_saved_voices zwraca zapisany fallback zamiast pustej listy
    monkeypatch.setattr("engines.audio.voices_catalog.shutil.which", lambda name: f"C:/bin/{name}.exe")

    def fake_timeout_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="voicestudio", timeout=6)

    monkeypatch.setattr("engines.audio.voices_catalog.subprocess.run", fake_timeout_run)
    fallback_voices, err = asyncio.run(VoiceCatalogService.list_saved_voices(timeout_sec=5))
    assert fallback_voices and err
    assert any(v.get("id") == "53a45846" for v in fallback_voices)

    # 2. Synteza ElevenLabsAudioEngine (mock httpx.AsyncClient + FFmpeg)
    cfg = load_config(ROOT_DIR / "config.json")
    cfg["audio"]["elevenlabs"]["api_key"] = "el_test_key"
    cfg["audio"]["elevenlabs"]["custom_voices"] = [{"name": "Mój Lektor", "voice_id": "relIjtcZUm59LCnmL7vw"}]
    engine = registry.get_audio_engine("elevenlabs", cfg)
    assert isinstance(engine, ElevenLabsAudioEngine)

    posted: list[dict] = []

    class FakeResp:
        status_code = 200
        content = b"ID3" + b"\x00" * 4096
        text = ""

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            posted.append({"url": url, "headers": headers, "json": json})
            return FakeResp()

    ffmpeg_cmds: list[list[str]] = []

    class FakeProc:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_ffmpeg_run(cmd, **kwargs):
        ffmpeg_cmds.append(cmd)
        if "-ar" in cmd:
            Path(cmd[-1]).write_bytes(b"RIFF" + b"\x00" * 5000)
        return FakeProc()

    monkeypatch.setattr("engines.audio.elevenlabs_engine.httpx.AsyncClient", FakeAsyncClient)
    monkeypatch.setattr("engines.audio.elevenlabs_engine.shutil.which", lambda name: f"C:/bin/{name}.exe")
    monkeypatch.setattr("engines.audio.elevenlabs_engine.subprocess.run", fake_ffmpeg_run)

    out_wav = tmp_path / "el_test.wav"
    asset = asyncio.run(engine.synthesize("Test ElevenLabs", out_wav, voice="elevenlabs:relIjtcZUm59LCnmL7vw"))
    assert asset.provider_mode == "elevenlabs"
    assert out_wav.exists()
    assert posted[0]["url"] == "https://api.elevenlabs.io/v1/text-to-speech/relIjtcZUm59LCnmL7vw?output_format=mp3_44100_128"
    assert posted[0]["json"]["model_id"] == "eleven_flash_v2_5"
    assert "-ar" in ffmpeg_cmds[0] and "48000" in ffmpeg_cmds[0] and "-ac" in ffmpeg_cmds[0] and "2" in ffmpeg_cmds[0]

    # 2b. Bezpiecznik Free Tier: HTTP 429 / quota_exceeded -> płynny fallback na Edge Neural bez wyjątku
    from engines.audio.elevenlabs_client import clear_elevenlabs_voices_cache, fetch_account_voices

    class FakeQuotaResp:
        status_code = 429
        content = b""
        text = '{"detail":{"status":"quota_exceeded","message":"Quota exceeded"}}'

    class FakeQuotaClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            posted.append({"url": url, "headers": headers, "json": json})
            return FakeQuotaResp()

    class FakeEdgeCommunicate:
        def __init__(self, text, voice, rate="+0%"):
            self.voice = voice

        async def save(self, path):
            Path(path).write_bytes(b"ID3" + b"\x00" * 4096)

    import edge_tts

    monkeypatch.setattr("engines.audio.elevenlabs_engine.httpx.AsyncClient", FakeQuotaClient)
    monkeypatch.setattr(edge_tts, "Communicate", FakeEdgeCommunicate)

    logs_el: list[str] = []
    quota_engine = ElevenLabsAudioEngine(cfg)
    fb_asset1 = asyncio.run(quota_engine.synthesize("Test limitu", tmp_path / "fb1.wav", voice="elevenlabs:Rachel", log_cb=logs_el.append))
    assert fb_asset1.provider_mode == "edge-tts-fallback"
    assert Path(fb_asset1.audio_path).exists()
    assert "[ElevenLabs] Darmowy limit 10k wykorzystany — przełączam płynnie na darmowy Edge Neural" in logs_el

    calls_before = len(posted)
    fb_asset2 = asyncio.run(quota_engine.synthesize("Kolejna kwestia", tmp_path / "fb2.wav", voice="elevenlabs:Rachel", log_cb=logs_el.append))
    assert fb_asset2.provider_mode == "edge-tts-fallback"
    assert len(posted) == calls_before  # Druga kwestia od razu idzie przez Edge Neural bez kolejnego HTTP

    # 2c. Pobieranie konta /v1/voices (filtracja professional) + /api/voices/elevenlabs/subscription
    clear_elevenlabs_voices_cache()

    class FakeClientGet:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, headers=None):
            class _R:
                status_code = 200
                content = b"{}"
                text = ""

                def json(self_inner):
                    if "subscription" in url:
                        return {"tier": "free", "character_count": 1580, "character_limit": 10000}
                    return {
                        "voices": [
                            {"voice_id": "21m00Tcm4TlvDq8ikWAM", "name": "Rachel", "category": "premade"},
                            {"voice_id": "pro123", "name": "Pro Paid", "category": "professional"},
                        ]
                    }

            return _R()

    monkeypatch.setattr("engines.audio.elevenlabs_client.httpx.AsyncClient", FakeClientGet)
    free_acc, skipped_pro = asyncio.run(fetch_account_voices("el_test_key"))
    assert skipped_pro == 1
    assert [v["name"] for v in free_acc] == ["Rachel"]

    # 3. Endpointy /api/voices/elevenlabs + /api/voices/elevenlabs/subscription + /api/voices + DELETE
    import main as main_mod
    tmp_cfg = tmp_path / "config.json"
    tmp_cfg.write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setattr(main_mod, "BASE_DIR", tmp_path)
    monkeypatch.setattr(main_mod, "VOICE_PREVIEWS_DIR", tmp_path / "voice_previews")
    client = TestClient(app)

    sub_resp = client.get("/api/voices/elevenlabs/subscription")
    assert sub_resp.status_code == 200
    assert sub_resp.json()["label"] == "Pozostało: 8 420 / 10 000 kredytów"

    add_resp = client.post("/api/voices/elevenlabs", json={"name": "Test EL", "voice_id": "relIjtcZUm59LCnmL7vw"})
    assert add_resp.status_code == 200
    assert add_resp.json()["ok"] is True

    list_resp = client.get("/api/voices")
    assert list_resp.status_code == 200
    ids = [v["id"] for v in list_resp.json()["voices"]]
    assert ids[:2] == ["edge_marek", "edge_zofia"]
    assert "el_relIjtcZUm59LCnmL7vw" in ids
    assert "el_21m00Tcm4TlvDq8ikWAM" in ids

    del_resp = client.delete("/api/voices/elevenlabs/relIjtcZUm59LCnmL7vw")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted_id"] == "relIjtcZUm59LCnmL7vw"

    ui_src = _read_ui_sources()
    assert "elevenlabs-api-key" in ui_src and "elevenlabs-voice-id" in ui_src
    assert "elevenlabs-model-id" in ui_src and "elevenlabs-check-credits-btn" in ui_src and "elevenlabs-credits-info" in ui_src
    assert "finally {" in ui_src and "pl-PL-MarekNeural" in ui_src


    out_wav = tmp_path / "exported.wav"
    export_universal_audio(wav_src, out_wav, fmt="wav")
    assert out_wav.exists()

    import main as app_main

    monkeypatch.setattr(app_main.NOTEBOOK_MANAGER_SERVICE, "media_dir", tmp_path)
    client = TestClient(app_main.app)
    r_wav = client.get("/api/audio/export", params={"filename": "src_mono.wav", "fmt": "wav"})
    assert r_wav.status_code == 200
    r_mp3 = client.get("/api/audio/export", params={"filename": "src_mono.wav", "fmt": "mp3"})
    assert r_mp3.status_code == 200


def test_desk_dash_ghost_mindmap_sync_ducking_and_below_slide_mp4(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje Ghost Run, Auto-Sync słabych punktów z Mapą Myśli, Audio Ducking, układ napisów pod slajdem i MP4."""
    import asyncio
    import shutil
    import subprocess
    import wave

    from PIL import Image

    import main as app_main
    from engines.base import AudioAsset, VisualAsset
    from engines.composer.ffmpeg_composer import FFmpegComposer
    from engines.learning_os.desk_dash_service import DeskDashService
    from engines.learning_os.notebook_manager_service import NotebookManagerService
    from engines.subtitles.ass_generator import AssSubtitleGenerator, SubtitleStyleConfig

    # 1. Ghost Run & Auto-Sync słabych punktów z Mapą Myśli
    dd_svc = DeskDashService(tmp_path)
    nm_svc = NotebookManagerService(tmp_path)
    nb_url = "https://notebooklm.google.com/notebook/dd-sync-test"
    cache = nm_svc.load_cache(nb_url)
    cache["title"] = "Algorytmy Sortowania"
    cache["mind_map"] = {
        "id": "root",
        "label": "Algorytmy Sortowania",
        "summary": "Przegląd algorytmów",
        "status": "new",
        "children": [
            {
                "id": "n_quicksort",
                "label": "Quicksort",
                "summary": "Dziel i zwyciężaj z pivotem",
                "status": "new",
                "children": [],
            },
            {
                "id": "n_mergesort",
                "label": "Mergesort",
                "summary": "Stabilne scalanie tablic",
                "status": "new",
                "children": [],
            },
        ],
    }
    nm_svc.save_cache(cache)

    monkeypatch.setattr(app_main, "DESK_DASH_SERVICE", dd_svc)
    monkeypatch.setattr(app_main, "NOTEBOOK_MANAGER_SERVICE", nm_svc)
    client = TestClient(app_main.app)

    g_post = client.post(
        "/api/desk-dash/ghost",
        json={
            "deck_id": "algo-deck",
            "score": 1200,
            "elapsed_sec": 38.5,
            "best_run_timeline": [
                {"t": 0.0, "score": 0, "x": 0.0, "y": 0.0, "qIndex": 0},
                {"t": 15.0, "score": 600, "x": -1.5, "y": 0.0, "qIndex": 2},
                {"t": 38.5, "score": 1200, "x": 1.5, "y": 0.0, "qIndex": 4},
            ],
        },
    )
    assert g_post.status_code == 200
    assert g_post.json()["saved"] is True

    g_get = client.get("/api/desk-dash/ghost/algo-deck")
    assert g_get.status_code == 200
    assert g_get.json()["best_run"]["score"] == 1200
    assert len(g_get.json()["best_run"]["best_run_timeline"]) == 3

    sync1 = client.post(
        "/api/desk-dash/sync-weak-points",
        json={
            "deck_id": "algo-deck",
            "notebook_url": nb_url,
            "mistakes": [{"id": "q1", "question": "Jak działa pivot w Quicksort?", "explanation": "Dziel i zwyciężaj"}],
        },
    )
    assert sync1.status_code == 200
    d1 = sync1.json()
    assert d1["synced_count"] == 1
    assert d1["updated_nodes"][0]["id"] == "n_quicksort"
    assert d1["updated_nodes"][0]["status"] == "review"
    assert "Zsynchronizowano 1 słabych punktów z Mapą Myśli" in d1["message"]

    sync2 = client.post(
        "/api/desk-dash/sync-weak-points",
        json={
            "deck_id": "algo-deck",
            "notebook_url": nb_url,
            "mistakes": [{"id": "q1", "question": "Jak działa pivot w Quicksort?", "explanation": "Dziel i zwyciężaj"}],
        },
    )
    assert sync2.status_code == 200
    assert sync2.json()["updated_nodes"][0]["status"] == "hard"

    # 2. Inteligentny Audio Ducking (sidechaincompress) + napisy pod slajdem
    mix_filter = FFmpegComposer._build_audio_mix_filter("0:a", "1:a", music_volume=0.2, audio_ducking=True, ducking_level_pct=20)
    assert "sidechaincompress" in mix_filter
    assert "aresample=48000" in mix_filter
    assert "channel_layouts=stereo" in mix_filter
    assert "normalize=0" in mix_filter
    assert "duration=first" in mix_filter

    style_cfg = SubtitleStyleConfig(subtitle_layout="below_slide", render_engine="ass")
    assert style_cfg.subtitle_layout == "below_slide"

    # 3. Tokeny UI
    html_text = _read_ui_sources()
    for token in (
        "audio-ducking-enabled",
        "audio-ducking-level",
        "sub-layout-mode",
        "below_slide",
        "vf-transitions-card",
        "vf-tr-enabled",
        "vf-tr-default",
        "vf-tr-duration",
        "vf-tr-slides-list",
        "vf-tr-preview-stage",
        "vf-tr-play-preview",
        "vf-tr-quick-pills",
        "playVfTransitionPreview",
    ):
        assert token in html_text, f"Brak tokenu UI: {token}"

    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffmpeg_bin or not ffprobe_bin:
        return

    img_path = tmp_path / "slide1.png"
    Image.new("RGB", (1280, 720), color=(24, 48, 96)).save(img_path)

    voice_wav = tmp_path / "voice_24k_mono.wav"
    with wave.open(str(voice_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(b"\x10\x00" * 24000 * 2)

    music_wav = tmp_path / "music_bg.wav"
    with wave.open(str(music_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(44100)
        wf.writeframes(b"\x05\x00\x05\x00" * 44100 * 2)

    ass_out = AssSubtitleGenerator.generate_ass(
        visuals=[VisualAsset(slide_id="s1", index=0, image_path=str(img_path), subtitle_text="Test napisu pod slajdem")],
        audios=[AudioAsset(slide_id="s1", audio_path=str(voice_wav), duration_sec=2.0)],
        ass_path=tmp_path / "sub_test.ass",
        style=style_cfg,
        width=1280,
        height=720,
    )
    assert ass_out.exists()

    logs: list[str] = []
    composer = FFmpegComposer({"composer": {"prefer_nvenc": False, "fps": 30, "ken_burns_enabled": False}})
    out_mp4 = tmp_path / "final_universal.mp4"
    asyncio.run(
        composer.compose(
            visuals=[VisualAsset(slide_id="s1", index=0, image_path=str(img_path), subtitle_text="Test napisu pod slajdem")],
            audios=[AudioAsset(slide_id="s1", audio_path=str(voice_wav), duration_sec=2.0)],
            output_path=out_mp4,
            work_dir=tmp_path / "work",
            aspect_ratio="16:9",
            burn_subtitles=True,
            music_path=music_wav,
            log_cb=logs.append,
            subtitle_style={"subtitle_layout": "below_slide", "render_engine": "ass"},
            resume_from_cache=False,
            audio_ducking=True,
            ducking_level_pct=20,
        )
    )
    assert out_mp4.exists()
    assert any("[ffprobe]" in line for line in logs), f"Brak loga ffprobe w SSE: {logs}"

    probe = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,sample_rate,channels,pix_fmt",
            "-of",
            "json",
            str(out_mp4),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    streams = json.loads(probe.stdout)["streams"]
    v_stream = next(s for s in streams if s["codec_type"] == "video")
    a_stream = next(s for s in streams if s["codec_type"] == "audio")
    assert v_stream["codec_name"] == "h264"
    assert v_stream["pix_fmt"] == "yuv420p"
    assert a_stream["codec_name"] == "aac"
    assert str(a_stream["sample_rate"]) == "48000"
    assert int(a_stream["channels"]) == 2


def test_elevenlabs_engine_and_voices_timeout_fallback(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje rejestrację ElevenLabs, syntezę z FFmpeg 48kHz, timeout 5s i domyślny Edge Neural w komiksie."""
    import asyncio
    import subprocess
    from engines.audio.elevenlabs_engine import ElevenLabsAudioEngine
    from engines.audio.voices_catalog import VoiceCatalogService
    from engines.learning_os.notebook_manager.comic.processor import DEFAULT_COMIC_CAST

    assert DEFAULT_COMIC_CAST["narrator"] == "pl-PL-MarekNeural"
    assert DEFAULT_COMIC_CAST["speaker_m"] == "pl-PL-MarekNeural"
    assert DEFAULT_COMIC_CAST["speaker_f"] == "pl-PL-ZofiaNeural"

    registry = EngineRegistry().discover()
    audio_ids = {m["engine_id"] for m in registry.list_audio_engines()}
    assert "elevenlabs" in audio_ids

    # 1. Timeout 5s w list_saved_voices zwraca zapisany fallback zamiast pustej listy
    monkeypatch.setattr("engines.audio.voices_catalog.shutil.which", lambda name: f"C:/bin/{name}.exe")

    def fake_timeout_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="voicestudio", timeout=6)

    monkeypatch.setattr("engines.audio.voices_catalog.subprocess.run", fake_timeout_run)
    fallback_voices, err = asyncio.run(VoiceCatalogService.list_saved_voices(timeout_sec=5))
    assert fallback_voices and err
    assert any(v.get("id") == "53a45846" for v in fallback_voices)

    # 2. Synteza ElevenLabsAudioEngine (mock httpx.AsyncClient + FFmpeg)
    cfg = load_config(ROOT_DIR / "config.json")
    cfg["audio"]["elevenlabs"]["api_key"] = "el_test_key"
    cfg["audio"]["elevenlabs"]["custom_voices"] = [{"name": "Mój Lektor", "voice_id": "relIjtcZUm59LCnmL7vw"}]
    engine = registry.get_audio_engine("elevenlabs", cfg)
    assert isinstance(engine, ElevenLabsAudioEngine)

    posted: list[dict] = []

    class FakeResp:
        status_code = 200
        content = b"ID3" + b"\x00" * 4096
        text = ""

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            posted.append({"url": url, "headers": headers, "json": json})
            return FakeResp()

    ffmpeg_cmds: list[list[str]] = []

    class FakeProc:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_ffmpeg_run(cmd, **kwargs):
        ffmpeg_cmds.append(cmd)
        if "-ar" in cmd:
            Path(cmd[-1]).write_bytes(b"RIFF" + b"\x00" * 5000)
        return FakeProc()

    monkeypatch.setattr("engines.audio.elevenlabs_engine.httpx.AsyncClient", FakeAsyncClient)
    monkeypatch.setattr("engines.audio.elevenlabs_engine.shutil.which", lambda name: f"C:/bin/{name}.exe")
    monkeypatch.setattr("engines.audio.elevenlabs_engine.subprocess.run", fake_ffmpeg_run)

    out_wav = tmp_path / "el_test.wav"
    asset = asyncio.run(engine.synthesize("Test ElevenLabs", out_wav, voice="elevenlabs:relIjtcZUm59LCnmL7vw"))
    assert asset.provider_mode == "elevenlabs"
    assert out_wav.exists()
    assert posted[0]["url"] == "https://api.elevenlabs.io/v1/text-to-speech/relIjtcZUm59LCnmL7vw?output_format=mp3_44100_128"
    assert posted[0]["json"]["model_id"] == "eleven_flash_v2_5"
    assert "-ar" in ffmpeg_cmds[0] and "48000" in ffmpeg_cmds[0] and "-ac" in ffmpeg_cmds[0] and "2" in ffmpeg_cmds[0]

    # 2b. Bezpiecznik Free Tier: HTTP 429 / quota_exceeded -> płynny fallback na Edge Neural bez wyjątku
    from engines.audio.elevenlabs_client import clear_elevenlabs_voices_cache, fetch_account_voices

    class FakeQuotaResp:
        status_code = 429
        content = b""
        text = '{"detail":{"status":"quota_exceeded","message":"Quota exceeded"}}'

    class FakeQuotaClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            posted.append({"url": url, "headers": headers, "json": json})
            return FakeQuotaResp()

    class FakeEdgeCommunicate:
        def __init__(self, text, voice, rate="+0%"):
            self.voice = voice

        async def save(self, path):
            Path(path).write_bytes(b"ID3" + b"\x00" * 4096)

    import edge_tts

    monkeypatch.setattr("engines.audio.elevenlabs_engine.httpx.AsyncClient", FakeQuotaClient)
    monkeypatch.setattr(edge_tts, "Communicate", FakeEdgeCommunicate)

    logs_el: list[str] = []
    quota_engine = ElevenLabsAudioEngine(cfg)
    fb_asset1 = asyncio.run(quota_engine.synthesize("Test limitu", tmp_path / "fb1.wav", voice="elevenlabs:Rachel", log_cb=logs_el.append))
    assert fb_asset1.provider_mode == "edge-tts-fallback"
    assert Path(fb_asset1.audio_path).exists()
    assert "[ElevenLabs] Darmowy limit 10k wykorzystany — przełączam płynnie na darmowy Edge Neural" in logs_el

    calls_before = len(posted)
    fb_asset2 = asyncio.run(quota_engine.synthesize("Kolejna kwestia", tmp_path / "fb2.wav", voice="elevenlabs:Rachel", log_cb=logs_el.append))
    assert fb_asset2.provider_mode == "edge-tts-fallback"
    assert len(posted) == calls_before  # Druga kwestia od razu idzie przez Edge Neural bez kolejnego HTTP

    # 2c. Pobieranie konta /v1/voices (filtracja professional) + /api/voices/elevenlabs/subscription
    clear_elevenlabs_voices_cache()

    class FakeClientGet:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, headers=None):
            class _R:
                status_code = 200
                content = b"{}"
                text = ""

                def json(self_inner):
                    if "subscription" in url:
                        return {"tier": "free", "character_count": 1580, "character_limit": 10000}
                    return {
                        "voices": [
                            {"voice_id": "21m00Tcm4TlvDq8ikWAM", "name": "Rachel", "category": "premade"},
                            {"voice_id": "pro123", "name": "Pro Paid", "category": "professional"},
                        ]
                    }

            return _R()

    monkeypatch.setattr("engines.audio.elevenlabs_client.httpx.AsyncClient", FakeClientGet)
    free_acc, skipped_pro = asyncio.run(fetch_account_voices("el_test_key"))
    assert skipped_pro == 1
    assert [v["name"] for v in free_acc] == ["Rachel"]

    # 3. Endpointy /api/voices/elevenlabs + /api/voices/elevenlabs/subscription + /api/voices + DELETE
    import main as main_mod
    tmp_cfg = tmp_path / "config.json"
    tmp_cfg.write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setattr(main_mod, "BASE_DIR", tmp_path)
    monkeypatch.setattr(main_mod, "VOICE_PREVIEWS_DIR", tmp_path / "voice_previews")
    client = TestClient(app)

    sub_resp = client.get("/api/voices/elevenlabs/subscription")
    assert sub_resp.status_code == 200
    assert sub_resp.json()["label"] == "Pozostało: 8 420 / 10 000 kredytów"

    add_resp = client.post("/api/voices/elevenlabs", json={"name": "Test EL", "voice_id": "relIjtcZUm59LCnmL7vw"})
    assert add_resp.status_code == 200
    assert add_resp.json()["ok"] is True

    list_resp = client.get("/api/voices")
    assert list_resp.status_code == 200
    ids = [v["id"] for v in list_resp.json()["voices"]]
    assert ids[:2] == ["edge_marek", "edge_zofia"]
    assert "el_relIjtcZUm59LCnmL7vw" in ids
    assert "el_21m00Tcm4TlvDq8ikWAM" in ids

    del_resp = client.delete("/api/voices/elevenlabs/relIjtcZUm59LCnmL7vw")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted_id"] == "relIjtcZUm59LCnmL7vw"

    ui_src = _read_ui_sources()
    assert "elevenlabs-api-key" in ui_src and "elevenlabs-voice-id" in ui_src
    assert "elevenlabs-model-id" in ui_src and "elevenlabs-check-credits-btn" in ui_src and "elevenlabs-credits-info" in ui_src
    assert "finally {" in ui_src and "pl-PL-MarekNeural" in ui_src



def test_25_slide_transitions_library_and_ffmpeg_render(tmp_path: Path) -> None:
    """Weryfikuje pełną bibliotekę 25 przejść w UI i backendzie FFmpeg oraz render 2-slajdowego wideo."""
    import asyncio
    import shutil
    import subprocess
    import wave

    from PIL import Image

    from engines.base import AudioAsset, VisualAsset
    from engines.composer.ffmpeg_composer import FFmpegComposer

    expected_25 = {
        "cross_dissolve", "dip_to_black", "dip_to_white", "brand_color_dip",
        "additive_dissolve", "luma_fade", "subtle_light_leak",
        "smooth_push", "vertical_push", "slide_over", "uncover",
        "parallax_slide", "card_deck", "squeeze_slide", "whip_pan",
        "soft_linear_wipe", "diagonal_soft_wipe", "split_reveal", "radial_reveal",
        "subtle_zoom_dissolve", "zoom_out_reveal", "blur_dissolve", "directional_blur",
        "micro_tilt", "clean_rgb_glitch",
    }
    assert set(FFmpegComposer.TRANSITION_XFADE_MAP.keys()) == expected_25

    html_text = _read_ui_sources()
    for token in (
        "Przenikania i Światło",
        "Ruch i Przesunięcia",
        "Odkrycia i Kształty",
        "Filmowe i Zoom",
        "vf-tr-randomize",
        "nm-tr-randomize",
        "buildTransitionOptionsHtml",
        *expected_25,
    ):
        assert token in html_text, f"Brak przejścia lub elementu UI: {token}"

    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if not ffmpeg_bin or not ffprobe_bin:
        return

    s1_img = tmp_path / "s1.png"
    s2_img = tmp_path / "s2.png"
    Image.new("RGB", (640, 360), color=(20, 90, 70)).save(s1_img)
    Image.new("RGB", (640, 360), color=(140, 80, 20)).save(s2_img)

    a1_wav = tmp_path / "a1.wav"
    a2_wav = tmp_path / "a2.wav"
    for wav_p in (a1_wav, a2_wav):
        with wave.open(str(wav_p), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(b"\x08\x00" * 24000 * 2)

    composer = FFmpegComposer({"composer": {"prefer_nvenc": False, "fps": 30, "ken_burns_enabled": False}})
    out_mp4 = tmp_path / "transitions_25.mp4"
    logs: list[str] = []
    asyncio.run(
        composer.compose(
            visuals=[
                VisualAsset(slide_id="s1", index=0, image_path=str(s1_img), subtitle_text="Slajd pierwszy"),
                VisualAsset(slide_id="s2", index=1, image_path=str(s2_img), subtitle_text="Slajd drugi"),
            ],
            audios=[
                AudioAsset(slide_id="s1", audio_path=str(a1_wav), duration_sec=2.0),
                AudioAsset(slide_id="s2", audio_path=str(a2_wav), duration_sec=2.0),
            ],
            output_path=out_mp4,
            work_dir=tmp_path / "work",
            aspect_ratio="16:9",
            burn_subtitles=False,
            log_cb=logs.append,
            resume_from_cache=False,
            transitions={
                "enabled": True,
                "default_type": "whip_pan",
                "duration": 0.4,
                "pairs": {"0": {"type": "clean_rgb_glitch", "duration": 0.3}},
            },
        )
    )
    assert out_mp4.exists()

    probe = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,sample_rate,channels,pix_fmt",
            "-of",
            "json",
            str(out_mp4),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    streams = json.loads(probe.stdout)["streams"]
    v_stream = next(s for s in streams if s["codec_type"] == "video")
    a_stream = next(s for s in streams if s["codec_type"] == "audio")
    assert v_stream["codec_name"] == "h264"
    assert v_stream["pix_fmt"] == "yuv420p"
    assert a_stream["codec_name"] == "aac"
    assert str(a_stream["sample_rate"]) == "48000"
    assert int(a_stream["channels"]) == 2


def test_elevenlabs_engine_and_voices_timeout_fallback(tmp_path: Path, monkeypatch) -> None:
    """Weryfikuje rejestrację ElevenLabs, syntezę z FFmpeg 48kHz, timeout 5s i domyślny Edge Neural w komiksie."""
    import asyncio
    import subprocess
    from engines.audio.elevenlabs_engine import ElevenLabsAudioEngine
    from engines.audio.voices_catalog import VoiceCatalogService
    from engines.learning_os.notebook_manager.comic.processor import DEFAULT_COMIC_CAST

    assert DEFAULT_COMIC_CAST["narrator"] == "pl-PL-MarekNeural"
    assert DEFAULT_COMIC_CAST["speaker_m"] == "pl-PL-MarekNeural"
    assert DEFAULT_COMIC_CAST["speaker_f"] == "pl-PL-ZofiaNeural"

    registry = EngineRegistry().discover()
    audio_ids = {m["engine_id"] for m in registry.list_audio_engines()}
    assert "elevenlabs" in audio_ids

    # 1. Timeout 5s w list_saved_voices zwraca zapisany fallback zamiast pustej listy
    monkeypatch.setattr("engines.audio.voices_catalog.shutil.which", lambda name: f"C:/bin/{name}.exe")

    def fake_timeout_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="voicestudio", timeout=6)

    monkeypatch.setattr("engines.audio.voices_catalog.subprocess.run", fake_timeout_run)
    fallback_voices, err = asyncio.run(VoiceCatalogService.list_saved_voices(timeout_sec=5))
    assert fallback_voices and err
    assert any(v.get("id") == "53a45846" for v in fallback_voices)

    # 2. Synteza ElevenLabsAudioEngine (mock httpx.AsyncClient + FFmpeg)
    cfg = load_config(ROOT_DIR / "config.json")
    cfg["audio"]["elevenlabs"]["api_key"] = "el_test_key"
    cfg["audio"]["elevenlabs"]["custom_voices"] = [{"name": "Mój Lektor", "voice_id": "relIjtcZUm59LCnmL7vw"}]
    engine = registry.get_audio_engine("elevenlabs", cfg)
    assert isinstance(engine, ElevenLabsAudioEngine)

    posted: list[dict] = []

    class FakeResp:
        status_code = 200
        content = b"ID3" + b"\x00" * 4096
        text = ""

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            posted.append({"url": url, "headers": headers, "json": json})
            return FakeResp()

    ffmpeg_cmds: list[list[str]] = []

    class FakeProc:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_ffmpeg_run(cmd, **kwargs):
        ffmpeg_cmds.append(cmd)
        if "-ar" in cmd:
            Path(cmd[-1]).write_bytes(b"RIFF" + b"\x00" * 5000)
        return FakeProc()

    monkeypatch.setattr("engines.audio.elevenlabs_engine.httpx.AsyncClient", FakeAsyncClient)
    monkeypatch.setattr("engines.audio.elevenlabs_engine.shutil.which", lambda name: f"C:/bin/{name}.exe")
    monkeypatch.setattr("engines.audio.elevenlabs_engine.subprocess.run", fake_ffmpeg_run)

    out_wav = tmp_path / "el_test.wav"
    asset = asyncio.run(engine.synthesize("Test ElevenLabs", out_wav, voice="elevenlabs:relIjtcZUm59LCnmL7vw"))
    assert asset.provider_mode == "elevenlabs"
    assert out_wav.exists()
    assert posted[0]["url"] == "https://api.elevenlabs.io/v1/text-to-speech/relIjtcZUm59LCnmL7vw?output_format=mp3_44100_128"
    assert posted[0]["json"]["model_id"] == "eleven_flash_v2_5"
    assert "-ar" in ffmpeg_cmds[0] and "48000" in ffmpeg_cmds[0] and "-ac" in ffmpeg_cmds[0] and "2" in ffmpeg_cmds[0]

    # 2b. Bezpiecznik Free Tier: HTTP 429 / quota_exceeded -> płynny fallback na Edge Neural bez wyjątku
    from engines.audio.elevenlabs_client import clear_elevenlabs_voices_cache, fetch_account_voices

    class FakeQuotaResp:
        status_code = 429
        content = b""
        text = '{"detail":{"status":"quota_exceeded","message":"Quota exceeded"}}'

    class FakeQuotaClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers=None, json=None):
            posted.append({"url": url, "headers": headers, "json": json})
            return FakeQuotaResp()

    class FakeEdgeCommunicate:
        def __init__(self, text, voice, rate="+0%"):
            self.voice = voice

        async def save(self, path):
            Path(path).write_bytes(b"ID3" + b"\x00" * 4096)

    import edge_tts

    monkeypatch.setattr("engines.audio.elevenlabs_engine.httpx.AsyncClient", FakeQuotaClient)
    monkeypatch.setattr(edge_tts, "Communicate", FakeEdgeCommunicate)

    logs_el: list[str] = []
    quota_engine = ElevenLabsAudioEngine(cfg)
    fb_asset1 = asyncio.run(quota_engine.synthesize("Test limitu", tmp_path / "fb1.wav", voice="elevenlabs:Rachel", log_cb=logs_el.append))
    assert fb_asset1.provider_mode == "edge-tts-fallback"
    assert Path(fb_asset1.audio_path).exists()
    assert "[ElevenLabs] Darmowy limit 10k wykorzystany — przełączam płynnie na darmowy Edge Neural" in logs_el

    calls_before = len(posted)
    fb_asset2 = asyncio.run(quota_engine.synthesize("Kolejna kwestia", tmp_path / "fb2.wav", voice="elevenlabs:Rachel", log_cb=logs_el.append))
    assert fb_asset2.provider_mode == "edge-tts-fallback"
    assert len(posted) == calls_before  # Druga kwestia od razu idzie przez Edge Neural bez kolejnego HTTP

    # 2c. Pobieranie konta /v1/voices (filtracja professional) + /api/voices/elevenlabs/subscription
    clear_elevenlabs_voices_cache()

    class FakeClientGet:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, headers=None):
            class _R:
                status_code = 200
                content = b"{}"
                text = ""

                def json(self_inner):
                    if "subscription" in url:
                        return {"tier": "free", "character_count": 1580, "character_limit": 10000}
                    return {
                        "voices": [
                            {"voice_id": "21m00Tcm4TlvDq8ikWAM", "name": "Rachel", "category": "premade"},
                            {"voice_id": "pro123", "name": "Pro Paid", "category": "professional"},
                        ]
                    }

            return _R()

    monkeypatch.setattr("engines.audio.elevenlabs_client.httpx.AsyncClient", FakeClientGet)
    free_acc, skipped_pro = asyncio.run(fetch_account_voices("el_test_key"))
    assert skipped_pro == 1
    assert [v["name"] for v in free_acc] == ["Rachel"]

    # 3. Endpointy /api/voices/elevenlabs + /api/voices/elevenlabs/subscription + /api/voices + DELETE
    import main as main_mod
    tmp_cfg = tmp_path / "config.json"
    tmp_cfg.write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setattr(main_mod, "BASE_DIR", tmp_path)
    monkeypatch.setattr(main_mod, "VOICE_PREVIEWS_DIR", tmp_path / "voice_previews")
    client = TestClient(app)

    sub_resp = client.get("/api/voices/elevenlabs/subscription")
    assert sub_resp.status_code == 200
    assert sub_resp.json()["label"] == "Pozostało: 8 420 / 10 000 kredytów"

    add_resp = client.post("/api/voices/elevenlabs", json={"name": "Test EL", "voice_id": "relIjtcZUm59LCnmL7vw"})
    assert add_resp.status_code == 200
    assert add_resp.json()["ok"] is True

    list_resp = client.get("/api/voices")
    assert list_resp.status_code == 200
    ids = [v["id"] for v in list_resp.json()["voices"]]
    assert ids[:2] == ["edge_marek", "edge_zofia"]
    assert "el_relIjtcZUm59LCnmL7vw" in ids
    assert "el_21m00Tcm4TlvDq8ikWAM" in ids

    del_resp = client.delete("/api/voices/elevenlabs/relIjtcZUm59LCnmL7vw")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted_id"] == "relIjtcZUm59LCnmL7vw"

    ui_src = _read_ui_sources()
    assert "elevenlabs-api-key" in ui_src and "elevenlabs-voice-id" in ui_src
    assert "elevenlabs-model-id" in ui_src and "elevenlabs-check-credits-btn" in ui_src and "elevenlabs-credits-info" in ui_src
    assert "finally {" in ui_src and "pl-PL-MarekNeural" in ui_src




