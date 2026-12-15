"""
Cel pliku:
    Testy jednostkowe i integracyjne wielogłosowego pipeline'u komiksowego
    (ComicProcessor OpenCV/PDF, normalizacja wzorów TTS, endpointy API,
    montaż FFmpeg z Ken Burns focus_box oraz elementy UI).

Format danych wejściowych:
    Syntetyczne plansze PNG, dokumenty PDF (PyMuPDF), próbki WAV oraz żądania FastAPI TestClient.

Format danych wyjściowych:
    Raport pytest weryfikujący poprawność parsowania, API, montażu MP4 i interfejsu użytkownika.

Klucze używane z `config.json`:
    `composer.*`, `paths.*`.
"""

from __future__ import annotations

import asyncio
import math
import struct
import sys
import wave
from pathlib import Path

if str(Path.cwd()) not in sys.path:
    sys.path.insert(0, str(Path.cwd()))

import cv2
import fitz
import numpy as np
from fastapi.testclient import TestClient

from config_loader import PROJECT_ROOT, load_config
from engines.base import AudioAsset, VisualAsset
from engines.composer.ffmpeg_composer import FFmpegComposer
from engines.learning_os.notebook_manager.comic_processor import (
    ComicProcessor,
    normalize_comic_tts_text,
)
from main import NOTEBOOK_MANAGER_SERVICE, app
from routers.video_factory import StartFactoryRequest


def _write_test_wav(path: Path, duration_sec: float = 1.2, freq_hz: float = 440.0) -> None:
    sample_rate = 48000
    n_samples = int(sample_rate * duration_sec)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_samples):
            val = int(8000 * math.sin(2.0 * math.pi * freq_hz * i / sample_rate))
            frames.extend(struct.pack("<hh", val, val))
        wf.writeframes(bytes(frames))


def _create_4panel_comic_png(path: Path) -> None:
    canvas = np.full((900, 1200, 3), 255, dtype=np.uint8)
    rects = [
        (40, 40, 520, 380),
        (600, 40, 520, 380),
        (40, 460, 520, 380),
        (600, 460, 520, 380),
    ]
    for x, y, w, h in rects:
        cv2.rectangle(canvas, (x, y), (x + w, y + h), (20, 20, 20), 6)
        cv2.ellipse(canvas, (x + w // 2, y + 80), (110, 40), 0, 0, 360, (245, 245, 245), -1)
    cv2.imwrite(str(path), canvas)


def _create_comic_pdf(path: Path) -> None:
    doc = fitz.open()
    page = doc.new_page(width=800, height=600)
    # 2 kadry obok siebie
    page.draw_rect(fitz.Rect(30, 30, 380, 560), color=(0, 0, 0), width=4)
    page.draw_rect(fitz.Rect(420, 30, 770, 560), color=(0, 0, 0), width=4)
    # Ramka zwoju w kadrze 1 (ciepłe tło)
    page.draw_rect(fitz.Rect(45, 45, 360, 130), color=(0.3, 0.2, 0.1), fill=(0.95, 0.88, 0.65), width=2)
    page.insert_textbox(fitz.Rect(52, 52, 350, 120), "Narrator: Gęstość wody wynosi 1000 kg/m³.", fontsize=12)
    # Dymek nauczyciela w kadrze 1
    page.insert_textbox(fitz.Rect(60, 220, 340, 310), "Nauczyciel: Siła wyporu F_w równa się ciężarowi wypartej cieczy.", fontsize=12)
    # Dymek uczennicy w kadrze 2
    page.insert_textbox(fitz.Rect(440, 140, 740, 250), "Uczennica: Zrozumiałam! Objętość 2 cm³ daje F_c przy 10 N/kg.", fontsize=12)
    doc.save(str(path))
    doc.close()


def test_normalize_comic_tts_text() -> None:
    raw = "DECYDUJE O PŁYWANIU; 13-letnia uczennica mierzy 1000 kg/m³, 5 m³, 20 cm³, 10 N/kg, F_w = F_c"
    out = normalize_comic_tts_text(raw)
    assert "Decyduje o pływaniu" in out
    assert "trzynastoletnia" in out
    assert ";" not in out and out.endswith(".")
    assert "kilogramów na metr sześcienny" in out
    assert "metrów sześciennych" in out
    assert "centymetrów sześciennych" in out
    assert "niutonów na kilogram" in out
    assert "ef wu" in out and "ef ce" in out


def test_master_voice_ffmpeg_and_ocr_bubble_separation(tmp_path: Path, monkeypatch) -> None:
    from engines.audio.tts_mastering import master_voice_ffmpeg
    from engines.learning_os.notebook_manager.comic import text_ocr

    wav_in = tmp_path / "raw_voice.wav"
    _write_test_wav(wav_in, duration_sec=0.8, freq_hz=300.0)
    mastered = master_voice_ffmpeg(wav_in, enabled=True)
    assert mastered.is_file() and mastered.stat().st_size > 2048
    with wave.open(str(mastered), "rb") as wf:
        assert wf.getframerate() == 48000 and wf.getnchannels() == 2

    assert not text_ocr.is_meaningful_comic_text("Zosia Kowalska: 13-letnia uczennica")
    monkeypatch.setattr(
        text_ocr,
        "_recognize_winocr_pl",
        lambda _img: [
            {"x": 20, "y": 30, "w": 90, "h": 20, "text": "Lewy dymek"},
            {"x": 240, "y": 30, "w": 110, "h": 20, "text": "Prawy dymek"},
        ],
    )
    blocks = text_ocr.extract_panel_ocr_blocks(np.full((120, 400, 3), 255, dtype=np.uint8))
    assert [b["text"] for b in blocks] == ["Lewy dymek", "Prawy dymek"]


def test_comic_subtitle_style_and_ass_wrapping(tmp_path: Path) -> None:
    from engines.subtitles.ass_generator import AssSubtitleGenerator
    from pipeline_pkg.comic_renderer import resolve_comic_subtitle_style

    style = resolve_comic_subtitle_style({"font_size": 64, "subtitle_layout": "overlay", "all_caps": True})
    assert style["subtitle_layout"] == "below_slide" and style["font_size"] <= 28 and style["all_caps"] is False

    ass_path = tmp_path / "comic.ass"
    visuals = [
        VisualAsset(
            slide_id="p1",
            index=1,
            image_path=str(tmp_path / "p1.png"),
            dialogues=[
                {"id": "d1", "subtitle_text": "To jest bardzo długa kwestia komiksowa, która musi się zawinąć w dwie krótkie linie.", "start_offset": 0.0, "end_offset": 2.0},
                {"id": "d2", "subtitle_text": "Druga osobna kwestia.", "start_offset": 2.2, "end_offset": 3.5},
            ],
        )
    ]
    audios = [AudioAsset(slide_id="p1", audio_path=str(tmp_path / "a1.wav"), duration_sec=3.5, provider_mode="test")]
    AssSubtitleGenerator.generate_ass(visuals, audios, ass_path, style=style, width=1920, height=1080)
    ass_txt = ass_path.read_text(encoding="utf-8")
    assert ",60,1" in ass_txt or ",108,1" in ass_txt  # MarginV >= 60 w Style: Default
    dialogues = [ln for ln in ass_txt.splitlines() if ln.startswith("Dialogue:")]
    assert len(dialogues) >= 2
    assert all(ln.count(r"\N") <= 1 for ln in dialogues)


def test_comic_processor_opencv_and_pdf(tmp_path: Path) -> None:
    png_path = tmp_path / "board.png"
    _create_4panel_comic_png(png_path)
    out_png_dir = tmp_path / "out_png"
    res_png = ComicProcessor.process_comic([png_path], out_png_dir, title="Plansza 2x2")
    assert res_png["source_kind"] == "comic"
    assert res_png["panel_count"] == 4
    bboxes = [p["bbox"] for p in res_png["panels"]]
    # Kolejność czytania: góra-lewo, góra-prawo, dół-lewo, dół-prawo
    assert bboxes[0]["x"] < bboxes[1]["x"] and bboxes[0]["y"] < bboxes[2]["y"]
    assert bboxes[2]["x"] < bboxes[3]["x"] and bboxes[1]["y"] < bboxes[3]["y"]
    for panel in res_png["panels"]:
        assert Path(panel["image_path"]).is_file()
        assert isinstance(panel["focus_box"], list) and len(panel["focus_box"]) == 4

    pdf_path = tmp_path / "lesson_comic.pdf"
    _create_comic_pdf(pdf_path)
    out_pdf_dir = tmp_path / "out_pdf"
    res_pdf = ComicProcessor.process_comic([pdf_path], out_pdf_dir, title="Fizyka Komiks")
    assert res_pdf["page_count"] == 1
    assert res_pdf["panel_count"] == 2
    roles = [d["role"] for p in res_pdf["panels"] for d in p["dialogues"]]
    assert "narrator" in roles
    assert "speaker_m" in roles
    assert "speaker_f" in roles
    tts_joined = " ".join(d["tts_text"] for p in res_pdf["panels"] for d in p["dialogues"])
    assert "kilogramów na metr sześcienny" in tts_joined
    assert "ef wu" in tts_joined
    assert "ef ce" in tts_joined


def test_comic_endpoints_and_pipeline_prepare(tmp_path: Path) -> None:
    png_path = tmp_path / "comic_ep.png"
    _create_4panel_comic_png(png_path)

    client = TestClient(app)
    with png_path.open("rb") as fh:
        up_res = client.post(
            "/api/sources/upload-comic",
            files={"files": ("comic_ep.png", fh, "image/png")},
            data={"title": "Test Komiks Endpoint"},
        )
    assert up_res.status_code == 200, up_res.text
    comic_data = up_res.json()
    assert comic_data["source_kind"] == "comic"
    assert len(comic_data["panels"]) == 4

    # Test Notebook Manager import + 1-click prepare
    nb_url = "https://notebooklm.google.com/notebook/test-comic-nb"
    NOTEBOOK_MANAGER_SERVICE.save_cache(
        {
            "notebook_url": nb_url,
            "notebook_id": "test-comic-nb",
            "title": "Fizyka Notatnik",
            "sources": [],
            "chat_history": [],
            "artifacts": [],
            "trashed_artifacts": [],
        }
    )
    with png_path.open("rb") as fh:
        imp_res = client.post(
            "/api/notebook-manager/comics/import",
            data={"notebook_url": nb_url, "title": "Komiks z NM"},
            files={"files": ("comic_ep.png", fh, "image/png")},
        )
    assert imp_res.status_code == 200, imp_res.text
    art = imp_res.json()["artifact"]
    assert art["artifact_type"] == "comic"

    prep_res = client.post(
        "/api/notebook-manager/artifacts/prepare-video-factory",
        json={"notebook_url": nb_url, "artifact_id": art["id"]},
    )
    assert prep_res.status_code == 200, prep_res.text
    prep = prep_res.json()
    assert prep["artifact_type"] == "comic"
    assert len(prep["comic_project"]["panels"]) == 4

    req = StartFactoryRequest(
        topics=["Komiks testowy"],
        source_mode="comic",
        comic_project=comic_data,
        comic_voice_cast={"narrator": "pl-PL-MarekNeural", "speaker_m": "pl-PL-MarekNeural", "speaker_f": "pl-PL-ZofiaNeural"},
    )
    assert req.source_mode == "comic"
    assert req.comic_voice_cast["speaker_f"] == "pl-PL-ZofiaNeural"


def test_ffmpeg_compose_comic_with_focus_and_multi_dialogues(tmp_path: Path) -> None:
    cfg = load_config(PROJECT_ROOT / "config.json")
    composer = FFmpegComposer(cfg)

    img1 = tmp_path / "p1.png"
    img2 = tmp_path / "p2.png"
    cv2.imwrite(str(img1), np.full((600, 800, 3), 180, dtype=np.uint8))
    cv2.imwrite(str(img2), np.full((600, 800, 3), 120, dtype=np.uint8))

    wav1 = tmp_path / "a1.wav"
    wav2 = tmp_path / "a2.wav"
    _write_test_wav(wav1, duration_sec=1.5, freq_hz=440.0)
    _write_test_wav(wav2, duration_sec=1.5, freq_hz=520.0)

    visuals = [
        VisualAsset(
            slide_id="panel_01",
            index=1,
            image_path=str(img1),
            subtitle_text="Narrator: Pierwszy kadr. Uczennica: Druga kwestia.",
            focus_box=[0.1, 0.1, 0.6, 0.5],
            dialogues=[
                {"id": "d1", "role": "narrator", "subtitle_text": "Pierwszy kadr.", "start_offset": 0.0, "end_offset": 0.7},
                {"id": "d2", "role": "speaker_f", "subtitle_text": "Druga kwestia.", "start_offset": 0.9, "end_offset": 1.5},
            ],
        ),
        VisualAsset(
            slide_id="panel_02",
            index=2,
            image_path=str(img2),
            subtitle_text="Nauczyciel: Podsumowanie kadru.",
            focus_box=[0.25, 0.25, 0.5, 0.5],
            dialogues=[
                {"id": "d3", "role": "speaker_m", "subtitle_text": "Podsumowanie kadru.", "start_offset": 0.0, "end_offset": 1.4},
            ],
        ),
    ]
    audios = [
        AudioAsset(slide_id="panel_01", audio_path=str(wav1), duration_sec=1.5, provider_mode="test"),
        AudioAsset(slide_id="panel_02", audio_path=str(wav2), duration_sec=1.5, provider_mode="test"),
    ]
    out_mp4 = tmp_path / "comic_out.mp4"
    work_dir = tmp_path / "work"

    asyncio.run(
        composer.compose(
            visuals=visuals,
            audios=audios,
            output_path=out_mp4,
            work_dir=work_dir,
            aspect_ratio="16:9",
            burn_subtitles=True,
            resume_from_cache=True,
        )
    )
    assert out_mp4.is_file() and out_mp4.stat().st_size > 10000
    probe = composer._probe_media_streams(out_mp4)
    assert probe is not None
    assert probe.get("video_codec") == "h264"
    assert probe.get("pix_fmt") == "yuv420p"
    assert probe.get("audio_codec") == "aac"
    assert str(probe.get("sample_rate")) == "48000"
    assert int(probe.get("channels") or 0) == 2


def test_comic_ui_elements_present() -> None:
    ui_parts = []
    for folder, pat in (("templates", "*.html"), ("static/js", "*.js")):
        for p in (PROJECT_ROOT / folder).rglob(pat):
            ui_parts.append(p.read_text(encoding="utf-8"))
    ui = "\n".join(ui_parts)
    for token in (
        'data-source-mode="comic"',
        "comic-cast-panel",
        "comic-voice-narrator",
        "comic-voice-speaker-m",
        "comic-voice-speaker-f",
        "Wyślij do AI Video Factory (Film wielogłosowy)",
        "comic_cast.js",
        "viewer_comic.js",
    ):
        assert token in ui, f"Brak wymaganego elementu UI: {token}"

    comic_cast_js = (PROJECT_ROOT / "static/js/vf/comic_cast.js").read_text(encoding="utf-8")
    assert "factory-form" in comic_cast_js
    assert "start-factory-btn" in comic_cast_js
    assert "start-form" not in comic_cast_js
