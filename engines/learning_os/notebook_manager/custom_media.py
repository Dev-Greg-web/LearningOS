from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path
from typing import Any

from engines.audio.voicestudio_engine import VoiceStudioAudioEngine
from engines.composer.universal_media import ensure_universal_mp4


class NotebookCustomMediaMixin:
    async def ensure_custom_media(self, notebook_url: str, artifact_id: str) -> dict[str, Any]:
        """Syntezuje lokalne audio (VoiceStudio/TTS) lub klip MP4 dla `audio_overview` / `video_overview` w trybie własnym."""
        state = self.load_cache(notebook_url)
        art = next((a for a in state.get("artifacts", []) if a.get("id") == artifact_id), None)
        if not art:
            return state
        kind = art.get("artifact_type")
        if kind not in ("audio_overview", "video_overview"):
            return state

        payload = art.get("payload") or {}
        if kind == "audio_overview":
            segs = payload.get("segments") or []
            narration = " ".join(str(s.get("text") or "") for s in segs).strip() or str(payload.get("script") or art.get("title") or "")
        else:
            scenes = payload.get("scenes") or []
            narration = " ".join(str(sc.get("narration") or "") for sc in scenes).strip() or str(payload.get("summary") or art.get("title") or "")
        narration = narration[:1400].strip() or "Podsumowanie notatnika Learning OS."

        cfg = self._get_config()
        tts = VoiceStudioAudioEngine(cfg)
        wav_path = self.media_dir / f"{artifact_id}.wav"
        try:
            asset = await tts.synthesize(text=narration, output_path=wav_path)
            actual_audio = Path(asset.audio_path)
            payload["duration_sec"] = round(float(asset.duration_sec), 2)
            payload["tts_provider"] = asset.provider_mode
        except Exception as exc:
            raise RuntimeError(f"Synteza audio nie powiodła się: {exc}") from exc

        if kind == "audio_overview" and actual_audio and actual_audio.exists():
            ffmpeg_bin = shutil.which("ffmpeg")
            if ffmpeg_bin:
                normalized_audio = self.media_dir / f"{artifact_id}_48k_stereo.wav"
                try:
                    await asyncio.to_thread(
                        subprocess.run,
                        [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error", "-i", str(actual_audio),
                         "-vn", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(normalized_audio)],
                        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60,
                    )
                    actual_audio = normalized_audio
                except Exception:
                    pass
            art["media_url"] = f"/api/notebook-manager/media/{actual_audio.name}"
        elif kind == "video_overview" and actual_audio and actual_audio.exists():
            mp4_path = self.media_dir / f"{artifact_id}.mp4"
            ffmpeg_bin = shutil.which("ffmpeg")
            if ffmpeg_bin:
                try:
                    from PIL import Image, ImageDraw
                    slide_png = self.media_dir / f"{artifact_id}_slide.png"
                    img = Image.new("RGB", (1280, 720), color=(11, 14, 20))
                    draw = ImageDraw.Draw(img)
                    draw.rectangle([48, 48, 1232, 672], outline=(245, 158, 11), width=3)
                    draw.text((88, 96), str(art.get("title") or "Video Overview")[:70], fill=(245, 158, 11))
                    wrapped = [narration[i : i + 72] for i in range(0, min(len(narration), 500), 72)]
                    for idx_ln, ln in enumerate(wrapped[:8]):
                        draw.text((88, 175 + idx_ln * 46), ln, fill=(226, 232, 240))
                    img.save(slide_png)

                    cmd = [
                        ffmpeg_bin,
                        "-y",
                        "-loop",
                        "1",
                        "-i",
                        str(slide_png),
                        "-i",
                        str(actual_audio),
                        "-c:v",
                        "libx264",
                        "-tune",
                        "stillimage",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "192k",
                        "-profile:a", "aac_low",
                        "-ar", "48000",
                        "-ac", "2",
                        "-r", "30",
                        "-pix_fmt",
                        "yuv420p",
                        "-movflags", "+faststart",
                        "-shortest",
                        str(mp4_path),
                    ]
                    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45)
                    if mp4_path.exists():
                        await asyncio.to_thread(ensure_universal_mp4, mp4_path, mp4_path)
                        art["media_url"] = f"/api/notebook-manager/media/{mp4_path.name}"
                except Exception as exc:
                    raise RuntimeError(f"Renderowanie wideo nie powiodło się: {exc}") from exc
            else:
                raise RuntimeError("Brak ffmpeg potrzebnego do utworzenia pliku MP4.")

        art["payload"] = payload
        return self.save_cache(state)
