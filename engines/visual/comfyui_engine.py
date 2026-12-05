"""
Cel pliku:
    Silnik wizualny łączący się z lokalnym API ComfyUI Desktop (`http://127.0.0.1:8188/prompt`),
    wstrzykujący `flux_prompt` z każdego slajdu `batch.json` do szablonu grafu
    `workflows/flux_workflow_api.json` i pobierający wyrenderowane obrazy PNG.

Format danych wejściowych:
    - `source` (`dict`): struktura `BatchSpec` (`batch.json`) z polem `flux_prompt` dla każdego slajdu.
    - `output_dir` (`Path`): katalog roboczy zapisu obrazów PNG.
    - `aspect_ratio` (`"16:9" | "9:16"`): proporcje generowanych klatek.

Format danych wyjściowych:
    - `list[VisualAsset]`: pobrane obrazy PNG wraz z narracją z `batch.json`.

Klucze używane z `config.json`:
    - `visual.comfyui.api_url`
    - `visual.comfyui.workflow_path`
    - `visual.comfyui.poll_interval_sec`
    - `visual.comfyui.timeout_sec`
"""

from __future__ import annotations

import asyncio
import copy
import json
import random
import time
import uuid
from pathlib import Path
from typing import Any, Callable

import httpx

from engines.base import BaseVisualEngine, BatchSpec, VisualAsset, resolve_dimensions


class ComfyUIVisualEngine(BaseVisualEngine):
    """Generuje ilustracje Flux przez lokalny serwer ComfyUI Desktop API."""

    engine_id = "comfyui_flux"
    display_name = "ComfyUI + Flux"
    description = "Wysyła prompty Flux do lokalnego ComfyUI API (127.0.0.1:8188) z kontrolą statusu online."
    input_type = "batch_json"
    supports_status_check = True
    ui_fields = [
        {"name": "batch_file", "label": "Plik batch.json (z flux_prompt)", "type": "file", "accept": ".json"},
    ]

    def _cfg(self) -> dict[str, Any]:
        return self.config.get("visual", {}).get("comfyui", {})

    def _workflow_path(self) -> Path:
        raw = self._cfg().get("workflow_path", "workflows/flux_workflow_api.json")
        path = Path(raw)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[2] / path
        return path

    async def check_status(self) -> dict[str, Any]:
        """Sprawdza połączenie z lokalnym API ComfyUI (`GET /system_stats`)."""
        api_url = str(self._cfg().get("api_url", "http://127.0.0.1:8188")).rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{api_url}/system_stats")
                resp.raise_for_status()
                stats = resp.json()
                devices = stats.get("devices", [])
                gpu_name = devices[0].get("name", "GPU") if devices else "ComfyUI"
                return {
                    "online": True,
                    "label": f"ComfyUI Online ({gpu_name})",
                    "details": {"api_url": api_url, "gpu": gpu_name},
                }
        except Exception as exc:
            return {
                "online": False,
                "label": "ComfyUI Offline",
                "details": {"api_url": api_url, "error": str(exc)},
            }

    async def render_slides(
        self,
        source: dict[str, Any] | str,
        output_dir: Path,
        aspect_ratio: str = "16:9",
        log_cb: Callable[[str], None] | None = None,
    ) -> list[VisualAsset]:
        """Wysyła każdy `flux_prompt` do ComfyUI i pobiera wynikowy plik PNG."""
        if not isinstance(source, dict):
            raise ValueError("Silnik ComfyUI wymaga danych z pliku batch.json.")

        batch = BatchSpec.model_validate(source)
        cfg = self._cfg()
        api_url = str(cfg.get("api_url", "http://127.0.0.1:8188")).rstrip("/")
        poll_interval = float(cfg.get("poll_interval_sec", 1.5))
        timeout_sec = float(cfg.get("timeout_sec", 180))

        workflow_file = self._workflow_path()
        if not workflow_file.exists():
            raise FileNotFoundError(f"Brak pliku workflow ComfyUI: {workflow_file}")
        base_workflow = json.loads(workflow_file.read_text(encoding="utf-8"))

        # Optymalna rozdzielczość generacji Flux (wielokrotność 64) przed finalnym skalowaniem w FFmpeg
        gen_w, gen_h = (768, 1344) if aspect_ratio == "9:16" else (1344, 768)
        out_w, out_h = resolve_dimensions(aspect_ratio)
        output_dir.mkdir(parents=True, exist_ok=True)
        client_id = str(uuid.uuid4())
        assets: list[VisualAsset] = []

        async with httpx.AsyncClient(timeout=30.0) as client:
            # Szybki test dostępności przed wysłaniem zadań
            try:
                ping = await client.get(f"{api_url}/system_stats", timeout=3.0)
                ping.raise_for_status()
            except Exception as exc:
                raise RuntimeError(
                    f"ComfyUI jest niedostępne pod adresem {api_url}. Uruchom ComfyUI Desktop przed renderowaniem."
                ) from exc

            total = len(batch.slides)
            for idx, slide in enumerate(batch.slides, start=1):
                prompt_text = (
                    slide.flux_prompt
                    or slide.title
                    or slide.resolved_subtitle_text
                    or "minimalist studio illustration"
                )
                workflow = self._prepare_workflow(base_workflow, prompt_text, gen_w, gen_h)

                if log_cb:
                    log_cb(f"[ComfyUI] Wysyłanie slajdu {idx}/{total}: {prompt_text[:65]}...")

                submit_resp = await client.post(
                    f"{api_url}/prompt",
                    json={"prompt": workflow, "client_id": client_id},
                )
                submit_resp.raise_for_status()
                prompt_id = submit_resp.json()["prompt_id"]

                image_meta = await self._wait_for_result(client, api_url, prompt_id, poll_interval, timeout_sec)
                img_resp = await client.get(
                    f"{api_url}/view",
                    params={
                        "filename": image_meta["filename"],
                        "subfolder": image_meta.get("subfolder", ""),
                        "type": image_meta.get("type", "output"),
                    },
                )
                img_resp.raise_for_status()

                png_path = output_dir / f"slide_{idx:03d}.png"
                png_path.write_bytes(img_resp.content)

                assets.append(
                    VisualAsset(
                        slide_id=slide.id,
                        index=idx,
                        image_path=str(png_path),
                        narration=slide.resolved_subtitle_text,
                        subtitle_text=slide.resolved_subtitle_text,
                        tts_text=slide.resolved_tts_text,
                        title=slide.title or slide.id,
                        width=out_w,
                        height=out_h,
                    )
                )
                if log_cb:
                    log_cb(f"[ComfyUI] Pobrano {png_path.name} ({idx}/{total}).")

        return assets

    @staticmethod
    def _prepare_workflow(
        base_workflow: dict[str, Any],
        prompt_text: str,
        width: int,
        height: int,
    ) -> dict[str, Any]:
        wf = copy.deepcopy(base_workflow)
        if "6" in wf and "inputs" in wf["6"]:
            wf["6"]["inputs"]["text"] = prompt_text
        if "5" in wf and "inputs" in wf["5"]:
            wf["5"]["inputs"]["width"] = width
            wf["5"]["inputs"]["height"] = height
        if "3" in wf and "inputs" in wf["3"]:
            wf["3"]["inputs"]["seed"] = random.randint(1, 2**31 - 1)
        return wf

    @staticmethod
    async def _wait_for_result(
        client: httpx.AsyncClient,
        api_url: str,
        prompt_id: str,
        poll_interval: float,
        timeout_sec: float,
    ) -> dict[str, Any]:
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            hist_resp = await client.get(f"{api_url}/history/{prompt_id}")
            hist_resp.raise_for_status()
            history = hist_resp.json()
            if prompt_id in history:
                outputs = history[prompt_id].get("outputs", {})
                for node_output in outputs.values():
                    images = node_output.get("images", [])
                    if images:
                        return images[0]
            await asyncio.sleep(poll_interval)
        raise TimeoutError(f"Przekroczono limit czasu ({timeout_sec}s) oczekiwania na wynik ComfyUI dla prompt_id={prompt_id}.")
