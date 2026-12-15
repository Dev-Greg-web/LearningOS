"""
Cel pliku:
    Kompozytor wideo `FFmpegComposer` oparty o `ffmpeg` (H.264/NVENC, Ken Burns, przejścia, napisy i miks muzyki).

Format danych wejściowych:
    `visuals`, `audios`, `output_path`, `work_dir`, `aspect_ratio`, `burn_subtitles`, `music_path`.

Format danych wyjściowych:
    Uniwersalny plik wynikowy `.mp4` oraz pomocniczy plik `subtitles.srt`.

Klucze używane z `config.json`:
    `composer.*`.
"""

from __future__ import annotations

from typing import Any

from engines.composer.audio_mixer import FFmpegAudioMixerMixin
from engines.composer.srt_builder import FFmpegSrtBuilderMixin
from engines.composer.transitions_renderer import FFmpegTransitionsMixin
from engines.composer.video_composer import FFmpegVideoComposerMixin
from engines.composer.smart_transitions import resolve_smart_transitions


class FFmpegComposer(
    FFmpegVideoComposerMixin,
    FFmpegTransitionsMixin,
    FFmpegSrtBuilderMixin,
    FFmpegAudioMixerMixin,
):
    """Montuje finalny film `.mp4` z PNG, plików audio WAV, napisów i muzyki."""

    _nvenc_cached: bool | None = None
    TRANSITION_XFADE_MAP: dict[str, str] = {
        "cross_dissolve": "fade",
        "dip_to_black": "fadeblack",
        "dip_to_white": "fadewhite",
        "brand_color_dip": "fadeblack",
        "additive_dissolve": "fade",
        "luma_fade": "fadegrays",
        "subtle_light_leak": "fade",
        "smooth_push": "smoothleft",
        "vertical_push": "slideup",
        "slide_over": "coverleft",
        "uncover": "revealleft",
        "parallax_slide": "smoothleft",
        "card_deck": "slideleft",
        "squeeze_slide": "squeezeh",
        "whip_pan": "slideleft",
        "soft_linear_wipe": "wipeleft",
        "diagonal_soft_wipe": "diagtl",
        "split_reveal": "horzopen",
        "radial_reveal": "circleopen",
        "subtle_zoom_dissolve": "zoomin",
        "zoom_out_reveal": "fade",
        "blur_dissolve": "hblur",
        "directional_blur": "fade",
        "micro_tilt": "fade",
        "clean_rgb_glitch": "fade",
    }

    def __init__(self, config: dict[str, Any]) -> None:
        self.config = config

    def _cfg(self) -> dict[str, Any]:
        return self.config.get("composer", {})
