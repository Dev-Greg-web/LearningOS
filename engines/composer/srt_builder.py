"""
Cel pliku:
    Generowanie plików `.srt`, dzielenie narracji, escapowanie ścieżek i walidacja segmentów FFmpeg.

Format danych wejściowych:
    Listy `VisualAsset` i `AudioAsset` oraz docelowa ścieżka pliku `.srt`.

Format danych wyjściowych:
    Zapisany plik napisów `.srt` oraz zweryfikowane segmenty tymczasowe.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import shutil
from typing import Any
from engines.transition_timing import transition_overlap

import subprocess
import textwrap
from pathlib import Path

from engines.base import AudioAsset, VisualAsset
from engines.subtitles.models import wrap_caption_two_lines


class FFmpegSrtBuilderMixin:
    """Tworzenie plików `.srt` i walidacja segmentów wideo przed konkatenacją."""

    @staticmethod
    def format_srt_timestamp(seconds: float) -> str:
        """Formatuje sekundy do znacznika czasu SRT (`HH:MM:SS,mmm`)."""
        ms_total = max(0, int(round(seconds * 1000)))
        hours = ms_total // 3_600_000
        minutes = (ms_total % 3_600_000) // 60_000
        secs = (ms_total % 60_000) // 1000
        millis = ms_total % 1000
        return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

    @staticmethod
    def _split_narration_segments(text: str, max_words_per_cue: int = 7) -> list[str]:
        """Dzieli narrację na krótkie, czytelne segmenty po max 6-8 słów (1-2 krótkie linie)."""
        words = [w for w in (text or "").strip().split() if w]
        if not words:
            return []
        segments: list[str] = []
        for idx in range(0, len(words), max_words_per_cue):
            chunk = words[idx : idx + max_words_per_cue]
            if len(chunk) > 4:
                mid = (len(chunk) + 1) // 2
                segments.append(" ".join(chunk[:mid]) + "\n" + " ".join(chunk[mid:]))
            else:
                segments.append(" ".join(chunk))
        return segments

    def build_srt(
        self,
        visuals: list[VisualAsset],
        audios: list[AudioAsset],
        srt_path: Path,
        aspect_ratio: str = "16:9",
        transitions: dict[str, Any] | None = None,
    ) -> Path:
        """Generuje plik napisów `.srt` z krótkimi segmentami (max 7 słów) zsynchronizowanymi z audio."""
        entries: list[str] = []
        cursor = 0.0
        cue_idx = 1

        for slide_idx, (visual, audio) in enumerate(zip(visuals, audios)):
            dur = max(1.0, float(audio.duration_sec))
            overlap = transition_overlap(transitions, slide_idx, 30) if slide_idx < len(visuals) - 1 else 0.0
            visible_dur = max(0.1, dur - overlap)

            timed_dialogues = [
                d for d in (getattr(visual, "dialogues", None) or [])
                if isinstance(d, dict)
                and d.get("start_offset") is not None
                and d.get("end_offset") is not None
                and str(d.get("subtitle_text") or d.get("text") or "").strip()
            ]
            if timed_dialogues:
                for dlg in timed_dialogues:
                    d_text = str(dlg.get("subtitle_text") or dlg.get("text") or "")
                    d_segs = wrap_caption_two_lines(d_text, max_chars=42, line_sep="\n")
                    if not d_segs:
                        continue
                    u_start = cursor + max(0.0, float(dlg["start_offset"]))
                    u_end = min(cursor + visible_dur, cursor + max(float(dlg["start_offset"]) + 0.25, float(dlg["end_offset"])))
                    u_span = max(0.2, u_end - u_start)
                    weights = [max(1, len(s.replace("\n", " "))) for s in d_segs]
                    tot_w = sum(weights)
                    s_start = u_start
                    for i, (seg_text, w) in enumerate(zip(d_segs, weights)):
                        s_end = u_end if i == len(d_segs) - 1 else s_start + u_span * (w / tot_w)
                        entries.append(f"{cue_idx}\n{self.format_srt_timestamp(s_start)} --> {self.format_srt_timestamp(s_end)}\n{seg_text}\n")
                        cue_idx += 1
                        s_start = s_end
                cursor += visible_dur
                continue

            text = visual.get_subtitle_text()
            segments = self._split_narration_segments(text, max_words_per_cue=7)
            if segments:
                usable_start = cursor + 0.08
                usable_end = max(usable_start + 0.2, cursor + visible_dur - 0.08)
                usable_span = usable_end - usable_start
                weights = [max(1, len(seg.replace("\n", " "))) for seg in segments]
                total_weight = sum(weights)

                seg_start = usable_start
                for i, (seg_text, w) in enumerate(zip(segments, weights)):
                    if i == len(segments) - 1:
                        seg_end = usable_end
                    else:
                        seg_end = seg_start + usable_span * (w / total_weight)
                    start_ts = self.format_srt_timestamp(seg_start)
                    end_ts = self.format_srt_timestamp(seg_end)
                    entries.append(f"{cue_idx}\n{start_ts} --> {end_ts}\n{seg_text}\n")
                    cue_idx += 1
                    seg_start = seg_end
            cursor += visible_dur

        srt_path.write_text("\n".join(entries), encoding="utf-8")
        return srt_path

    @staticmethod
    def escape_ffmpeg_filter_path(path: Path) -> str:
        """Escapuje ścieżkę (szczególnie Windowsową z literą dysku `C:/...`) pod filtr FFmpeg `ass=`."""
        raw = str(path.resolve()).replace("\\", "/")
        raw = raw.replace(":", "\\:").replace("'", "\\'")
        return raw

    @staticmethod
    def _is_valid_segment(seg_path: Path) -> bool:
        """Sprawdza, czy istniejący segment MP4 ma poprawny rozmiar (> 10 KB) i czytelny strumień."""
        if not seg_path.exists() or not seg_path.is_file():
            return False
        if seg_path.stat().st_size <= 10240:
            return False
        ffprobe_bin = shutil.which("ffprobe")
        if ffprobe_bin:
            try:
                res = subprocess.run(
                    [
                        ffprobe_bin,
                        "-v",
                        "error",
                        "-show_entries",
                        "format=duration",
                        "-of",
                        "default=noprint_wrappers=1:nokey=1",
                        str(seg_path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=8,
                )
                if res.returncode != 0 or float((res.stdout or "0").strip() or "0") <= 0.1:
                    return False
            except Exception:
                return False
        return True
