"""
Cel pliku:
    Serwis Canva Autofill & Export API: odczyt list szablonów i pól datasetu,
    parsowanie plików `.csv` i `.xlsx` z folderu `Brain` na format danych
    wykresów/tabel Canvy (`extract_chart_data_for_canva`), wgrywanie lokalnych
    klatek wideo (`/v1/asset-uploads`), wypełnianie szablonów (`/v1/autofills`)
    oraz eksport ostrych obrazów PNG (`/v1/exports`) do `output/canva_assets/`.

Format danych wejściowych:
    - Klient `CanvaClient`, identyfikator szablonu/projektu (`brand_template_id`
      lub `design_id`), słownik pól `data_payload` oraz ścieżki `.csv` / `.xlsx`.

Format danych wyjściowych:
    - Słownik z lokalną ścieżką PNG (`png_path`), adresem URL (`png_url`),
      `design_id` oraz bezpośrednim adresem edycji warstw w Canvie (`edit_url`).

Klucze używane z `config.json`:
    - `canva.chart_template_id`, `canva.table_template_id`,
      `canva.thumbnail_template_id`, `canva.is_brand_template`.
"""

from __future__ import annotations

import asyncio
import base64
import csv
import json
import re
import time
from pathlib import Path
from typing import Any

from engines.canva.canva_client import CanvaApiError, CanvaClient


def _coerce_chart_cell(raw_value: Any) -> dict[str, Any]:
    """Konwertuje pojedynczą komórkę tabeli/wykresu na format Canva Autofill (`string` lub `number`)."""
    if raw_value is None:
        return {"type": "string", "value": ""}
    if isinstance(raw_value, bool):
        return {"type": "string", "value": str(raw_value)}
    if isinstance(raw_value, (int, float)):
        return {"type": "number", "value": float(raw_value) if isinstance(raw_value, float) else int(raw_value)}

    text = str(raw_value).strip()
    if not text:
        return {"type": "string", "value": ""}

    numeric_candidate = text.replace("\u00A0", "").replace(" ", "")
    if re.fullmatch(r"-?\d+(?:[.,]\d+)?%?", numeric_candidate):
        is_pct = numeric_candidate.endswith("%")
        cleaned = numeric_candidate[:-1] if is_pct else numeric_candidate
        cleaned = cleaned.replace(",", ".")
        try:
            num = float(cleaned)
            return {"type": "number", "value": int(num) if num.is_integer() else num}
        except ValueError:
            pass
    return {"type": "string", "value": text}


def extract_chart_data_for_canva(file_path: str | Path, max_rows: int = 24, max_cols: int = 8) -> dict[str, Any]:
    """Parsuje arkusz `.csv` lub `.xlsx` na strukturę `chart` oraz `table_text` dla Canva Autofill API."""
    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Brak pliku arkusza do konwersji: {path}")

    ext = path.suffix.lower()
    raw_rows: list[list[Any]] = []

    if ext == ".csv":
        decoded = None
        raw_bytes = path.read_bytes()
        for enc in ("utf-8-sig", "utf-8", "cp1250", "latin-1"):
            try:
                decoded = raw_bytes.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if decoded is None:
            decoded = raw_bytes.decode("utf-8", errors="replace")
        try:
            dialect = csv.Sniffer().sniff(decoded[:2048], delimiters=",;\t")
        except Exception:
            dialect = csv.excel
        reader = csv.reader(decoded.splitlines(), dialect=dialect)
        for row in reader:
            if any(str(cell or "").strip() for cell in row):
                raw_rows.append(list(row[:max_cols]))
            if len(raw_rows) >= max_rows:
                break
    elif ext == ".xlsx":
        import openpyxl

        wb = openpyxl.load_workbook(filename=str(path), read_only=True, data_only=True)
        try:
            ws = wb.active
            for row in ws.iter_rows(values_only=True):
                sliced = list(row[:max_cols])
                if any(cell is not None and str(cell).strip() for cell in sliced):
                    raw_rows.append(sliced)
                if len(raw_rows) >= max_rows:
                    break
        finally:
            wb.close()
    else:
        raise ValueError(f"Nieobsługiwany format arkusza dla Canvy: {ext} (obsługiwane: .csv, .xlsx)")

    if not raw_rows:
        raise ValueError(f"Plik arkusza `{path.name}` nie zawiera żadnych danych tabelarycznych.")

    col_count = max(len(r) for r in raw_rows)
    normalized_rows: list[list[Any]] = [r + [""] * (col_count - len(r)) for r in raw_rows]
    headers = [str(cell if cell is not None else f"Kolumna {idx + 1}").strip() for idx, cell in enumerate(normalized_rows[0])]

    canva_rows: list[dict[str, Any]] = []
    text_lines: list[str] = []
    for r_idx, row in enumerate(normalized_rows):
        cells = [
            {"type": "string", "value": str(c if c is not None else "").strip()} if r_idx == 0 else _coerce_chart_cell(c)
            for c in row
        ]
        canva_rows.append({"cells": cells})
        text_lines.append(" | ".join(str(c if c is not None else "").strip() for c in row))

    return {
        "source_name": path.name,
        "title": path.stem.replace("_", " ").strip() or "Dane wykresu",
        "headers": headers,
        "row_count": len(normalized_rows),
        "chart": {
            "type": "chart",
            "chart_data": {"rows": canva_rows},
        },
        "table_text": {
            "type": "text",
            "text": "\n".join(text_lines),
        },
    }


class CanvaAutofillService:
    """Obsługuje asynchroniczne joby Canva API (upload obrazów, autofill, eksport PNG)."""

    def __init__(
        self,
        client: CanvaClient,
        output_dir: Path,
        poll_interval_sec: float = 1.5,
        timeout_sec: float = 60.0,
    ) -> None:
        self.client = client
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.poll_interval_sec = float(poll_interval_sec)
        self.timeout_sec = float(timeout_sec)

    async def _poll_job(self, status_path: str, action_label: str) -> dict[str, Any]:
        """Polluje asynchroniczny job Canva REST API co 1.5s (domyślnie) z limitem 60s."""
        deadline = time.monotonic() + self.timeout_sec
        while True:
            payload = await self.client.request("GET", status_path)
            job = payload.get("job") if isinstance(payload.get("job"), dict) else payload
            status = str(job.get("status", "")).lower()

            if status == "success":
                return job
            if status in ("failed", "error"):
                err = job.get("error") or {}
                msg = err.get("message") if isinstance(err, dict) else str(err)
                raise CanvaApiError(
                    f"Zadanie Canva ({action_label}) nie powiodło się: {msg or json.dumps(job, ensure_ascii=False)}",
                    status_code=400,
                )
            if time.monotonic() >= deadline:
                raise CanvaApiError(
                    f"Przekroczono limit czasu ({int(self.timeout_sec)}s) oczekiwania na zadanie Canva: {action_label}.",
                    status_code=504,
                    error_code="timeout",
                )
            await asyncio.sleep(self.poll_interval_sec)

    async def list_designs(self, query: str = "") -> list[dict[str, Any]]:
        """Pobiera listę projektów użytkownika (`GET /v1/designs`)."""
        params = {"query": query} if query.strip() else None
        res = await self.client.request("GET", "/v1/designs", params=params)
        return list(res.get("items") or [])

    async def list_brand_templates(self, query: str = "") -> list[dict[str, Any]]:
        """Pobiera listę szablonów marki (`GET /v1/brand-templates`)."""
        params = {"query": query} if query.strip() else None
        res = await self.client.request("GET", "/v1/brand-templates", params=params)
        return list(res.get("items") or [])

    async def get_brand_template_dataset(self, template_id: str) -> dict[str, Any]:
        """Pobiera definicję pól datasetu szablonu marki (`GET /v1/brand-templates/{id}/dataset`)."""
        return await self.client.request("GET", f"/v1/brand-templates/{template_id}/dataset")

    async def get_design(self, design_id: str) -> dict[str, Any]:
        """Pobiera metadane projektu (`GET /v1/designs/{id}`)."""
        return await self.client.request("GET", f"/v1/designs/{design_id}")

    async def upload_local_asset(self, image_path: str | Path, name: str | None = None) -> str:
        """Wgrywa lokalny obraz PNG/JPG przez `POST /v1/asset-uploads` i zwraca `asset_id`."""
        src = Path(image_path)
        if not src.exists() or not src.is_file():
            raise FileNotFoundError(f"Brak lokalnego pliku obrazu do wgrania do Canvy: {src}")

        asset_name = (name or src.stem)[:50] or "video_frame"
        name_b64 = base64.b64encode(asset_name.encode("utf-8")).decode("ascii")
        meta_header = json.dumps({"name_base64": name_b64})

        res = await self.client.request(
            "POST",
            "/v1/asset-uploads",
            content=src.read_bytes(),
            extra_headers={
                "Asset-Upload-Metadata": meta_header,
                "Content-Type": "application/octet-stream",
            },
            timeout=60.0,
        )
        job = res.get("job") if isinstance(res.get("job"), dict) else res
        job_id = str(job.get("id") or "")
        status = str(job.get("status") or "").lower()
        if status != "success":
            if not job_id:
                raise CanvaApiError(f"Nieprawidłowa odpowiedź `/v1/asset-uploads`: {res}", status_code=500)
            job = await self._poll_job(f"/v1/asset-uploads/{job_id}", f"upload zasobu {src.name}")

        asset = job.get("asset") or {}
        asset_id = str(asset.get("id") or "")
        if not asset_id:
            raise CanvaApiError(f"Canva nie zwróciła `asset.id` po wgraniu pliku `{src.name}`.", status_code=500)
        return asset_id

    async def _prepare_autofill_data(self, data_payload: dict[str, Any]) -> dict[str, Any]:
        """Automatycznie wgrywa lokalne pliki obrazów w `data_payload` i zamienia je na `asset_id`."""
        prepared: dict[str, Any] = {}
        for field_name, field_val in (data_payload or {}).items():
            if isinstance(field_val, dict):
                ftype = str(field_val.get("type", "")).lower()
                local_img = field_val.get("local_path") or field_val.get("path")
                if ftype == "image" and local_img and not field_val.get("asset_id"):
                    asset_id = await self.upload_local_asset(local_img, name=f"{field_name}_{Path(local_img).stem}")
                    prepared[field_name] = {"type": "image", "asset_id": asset_id}
                else:
                    prepared[field_name] = field_val
            elif isinstance(field_val, (str, Path)) and Path(str(field_val)).is_file():
                asset_id = await self.upload_local_asset(str(field_val), name=field_name)
                prepared[field_name] = {"type": "image", "asset_id": asset_id}
            else:
                prepared[field_name] = {"type": "text", "text": str(field_val)}
        return prepared

    async def export_design_png(self, design_id: str, filename_prefix: str = "canva") -> Path:
        """Eksportuje wskazany projekt Canvy do wysokiej jakości pliku PNG w `output/canva_assets/`."""
        export_res = await self.client.request(
            "POST",
            "/v1/exports",
            json_body={
                "design_id": design_id,
                "format": {"type": "png"},
            },
        )
        job = export_res.get("job") if isinstance(export_res.get("job"), dict) else export_res
        job_id = str(job.get("id") or "")
        status = str(job.get("status") or "").lower()
        if status != "success":
            if not job_id:
                raise CanvaApiError(f"Nieprawidłowa odpowiedź `/v1/exports`: {export_res}", status_code=500)
            job = await self._poll_job(f"/v1/exports/{job_id}", f"eksport PNG ({design_id})")

        urls = job.get("urls") or []
        if not urls:
            raise CanvaApiError("Canva zakończyła eksport bez adresów pobierania PNG (`urls`).", status_code=500)

        png_bytes = await self.client.download_bytes(str(urls[0]))
        safe_prefix = re.sub(r"[^a-zA-Z0-9_-]+", "_", filename_prefix).strip("_") or "canva"
        safe_id = re.sub(r"[^a-zA-Z0-9_-]+", "_", design_id).strip("_") or "design"
        dest_path = self.output_dir / f"{safe_prefix}_{safe_id}.png"
        dest_path.write_bytes(png_bytes)
        return dest_path

    async def autofill_and_export(
        self,
        target_id: str,
        data_payload: dict[str, Any],
        *,
        is_brand_template: bool = False,
        filename_prefix: str = "canva",
        title: str | None = None,
    ) -> dict[str, Any]:
        """Wypełnia szablon/projekt Canvy danymi, eksportuje PNG i zwraca ścieżkę + `edit_url`."""
        clean_id = (target_id or "").strip()
        if not clean_id:
            raise CanvaApiError("Brak `design_id` / `brand_template_id` dla operacji Canva Autofill.", status_code=400)

        prepared_data = await self._prepare_autofill_data(data_payload)
        body: dict[str, Any] = {"data": prepared_data}
        if is_brand_template:
            body["brand_template_id"] = clean_id
        else:
            body["design_id"] = clean_id
        if title:
            body["title"] = title[:255]

        autofill_res = await self.client.request("POST", "/v1/autofills", json_body=body)
        job = autofill_res.get("job") if isinstance(autofill_res.get("job"), dict) else autofill_res
        job_id = str(job.get("id") or "")
        status = str(job.get("status") or "").lower()
        if status != "success":
            if not job_id:
                raise CanvaApiError(f"Nieprawidłowa odpowiedź `/v1/autofills`: {autofill_res}", status_code=500)
            job = await self._poll_job(f"/v1/autofills/{job_id}", f"autofill ({clean_id})")

        result = job.get("result") or {}
        design = result.get("design") or job.get("design") or {}
        result_design_id = str(design.get("id") or clean_id)
        urls = design.get("urls") or {}
        edit_url = str(urls.get("edit_url") or f"https://www.canva.com/design/{result_design_id}/edit")

        png_path = await self.export_design_png(result_design_id, filename_prefix=filename_prefix)
        return {
            "png_path": str(png_path),
            "png_url": f"/output/canva_assets/{png_path.name}",
            "design_id": result_design_id,
            "edit_url": edit_url,
        }
