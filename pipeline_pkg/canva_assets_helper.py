"""
Cel pliku:
    Helpery integracji Canva Autofill w potoku renderowania (slajdy wykresów/tabel
    z arkuszy CSV/XLSX oraz eksport miniatury 16:9).

Format danych wejściowych:
    Konfiguracja `canva.*`, katalogi wyjściowe, listy arkuszy i aktualne `VisualAsset[]`.

Format danych wyjściowych:
    Zaktualizowana lista `VisualAsset` oraz metadane wygenerowanej miniatury w `JobState`.

Klucze używane z `config.json`:
    `canva.chart_template_id`, `canva.table_template_id`, `canva.thumbnail_template_id`, `canva.is_brand_template`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable

from config_loader import resolve_project_path
from engines.base import JobState, VisualAsset, resolve_dimensions
from engines.canva import CanvaAutofillService, CanvaClient, extract_chart_data_for_canva


async def append_canva_chart_slides(
    *,
    base_dir: Path,
    canva_cfg: dict[str, Any],
    output_root: Path,
    visuals_dir: Path,
    visuals: list[VisualAsset],
    state: JobState,
    spreadsheet_paths: list[str] | None,
    topic_label: str,
    topic_idx: int,
    log_cb: Callable[[str], None],
) -> CanvaAutofillService | None:
    """Dodaje slajdy wykresów/tabel z Canvy i zwraca `CanvaAutofillService` do późniejszej miniatury."""
    canva_client = CanvaClient(base_dir)
    if not canva_client.has_tokens():
        log_cb("[Canva API] Pominięto generowanie wykresów/miniatur — konto Canva nie jest połączone.")
        return None

    canva_service = CanvaAutofillService(canva_client, output_root / "canva_assets")
    chart_tpl = str(canva_cfg.get("chart_template_id") or "").strip()
    table_tpl = str(canva_cfg.get("table_template_id") or "").strip()
    is_brand = bool(canva_cfg.get("is_brand_template", False))

    sheet_candidates: list[Path] = [Path(p) for p in (spreadsheet_paths or []) if p and Path(p).is_file()]
    brain_dir = resolve_project_path("Brain")
    if not sheet_candidates and brain_dir.is_dir():
        sheet_candidates = [
            p for p in sorted(brain_dir.rglob("*")) if p.is_file() and p.suffix.lower() in (".csv", ".xlsx")
        ][:2]

    if not sheet_candidates or not (chart_tpl or table_tpl):
        return canva_service

    w_dim, h_dim = resolve_dimensions(state.aspect_ratio)
    for s_idx, sheet_path in enumerate(sheet_candidates[:2], start=1):
        tpl_id = chart_tpl if (chart_tpl and s_idx == 1) else (table_tpl or chart_tpl)
        if not tpl_id:
            continue
        try:
            log_cb(f"[Canva API] Generuję slajd wykresu/tabeli z `{sheet_path.name}`...")
            parsed = extract_chart_data_for_canva(sheet_path)
            data_payload = {
                "title": {"type": "text", "text": parsed["title"]},
                "chart": parsed["chart"],
                "table_text": parsed["table_text"],
            }
            exported = await canva_service.autofill_and_export(
                tpl_id,
                data_payload,
                is_brand_template=is_brand,
                filename_prefix=f"chart_{topic_idx}_{s_idx}",
                title=f"{topic_label} — {parsed['title']}",
            )
            slide_png = visuals_dir / f"canva_slide_{len(visuals) + 1:03d}.png"
            try:
                from PIL import Image, ImageOps

                with Image.open(exported["png_path"]) as im:
                    fitted = ImageOps.fit(im.convert("RGB"), (w_dim, h_dim), method=Image.Resampling.LANCZOS)
                    fitted.save(str(slide_png), format="PNG")
            except Exception:
                slide_png = Path(exported["png_path"])

            chart_summary = f"Dane i wykres z pliku {parsed['title']}: {', '.join(parsed['headers'][:4])}."
            visuals.append(
                VisualAsset(
                    slide_id=f"canva_{s_idx:02d}",
                    index=len(visuals) + 1,
                    image_path=str(slide_png),
                    narration=chart_summary,
                    subtitle_text=chart_summary,
                    tts_text=chart_summary,
                    title=parsed["title"],
                    width=w_dim,
                    height=h_dim,
                )
            )
            state.canva_assets.append(
                {
                    "kind": "chart",
                    "png_url": exported["png_url"],
                    "edit_url": exported["edit_url"],
                    "design_id": exported["design_id"],
                }
            )
            log_cb(f"[Canva API] Dodano ostry slajd PNG z Canvy ({exported['png_url']}).")
        except Exception as canva_exc:
            log_cb(f"[Canva API] Ostrzeżenie przy wykresie `{sheet_path.name}`: {canva_exc}")
    return canva_service


async def generate_canva_thumbnail(
    *,
    canva_service: CanvaAutofillService | None,
    canva_cfg: dict[str, Any],
    visuals: list[VisualAsset],
    project_name: str,
    safe_slug: str,
    output_root: Path,
    out_path: Path,
    state: JobState,
    log_cb: Callable[[str], None],
) -> tuple[str | None, str | None]:
    """Generuje miniaturę 16:9 w Canvie oraz sidecar JSON."""
    if canva_service is None:
        return None, None
    thumb_tpl = str(canva_cfg.get("thumbnail_template_id") or "").strip()
    if not thumb_tpl or not visuals:
        return None, None

    try:
        log_cb("[Canva API] Generuję miniaturę 16:9 przez Autofill API + Export PNG...")
        exported_thumb = await canva_service.autofill_and_export(
            thumb_tpl,
            {
                "title": {"type": "text", "text": project_name},
                "image": {"type": "image", "local_path": visuals[0].image_path},
            },
            is_brand_template=bool(canva_cfg.get("is_brand_template", False)),
            filename_prefix=f"thumb_{safe_slug}",
            title=f"Miniatura: {project_name}",
        )
        thumb_url = exported_thumb["png_url"]
        edit_url = exported_thumb["edit_url"]
        state.canva_thumbnail_url = thumb_url
        state.canva_edit_url = edit_url
        state.canva_assets.append(
            {
                "kind": "thumbnail",
                "png_url": thumb_url,
                "edit_url": edit_url,
                "design_id": exported_thumb["design_id"],
            }
        )
        sidecar_path = output_root / f"{out_path.stem}.canva.json"
        sidecar_path.write_text(
            json.dumps(
                {
                    "thumbnail_url": thumb_url,
                    "thumbnail_path": exported_thumb["png_path"],
                    "canva_edit_url": edit_url,
                    "design_id": exported_thumb["design_id"],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        log_cb(f"[Canva API] Miniatura gotowa: {thumb_url} (Edycja warstw dostępna w podsumowaniu).")
        return thumb_url, edit_url
    except Exception as thumb_exc:
        log_cb(f"[Canva API] Nie udało się wygenerować miniatury: {thumb_exc}")
        return None, None
