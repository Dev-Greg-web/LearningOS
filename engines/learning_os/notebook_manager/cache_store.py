"""
Cel pliku:
    Zarządzanie trwałym cache notatników JSON oraz koszem artefaktów Notebook Managera.

Format danych wejściowych:
    Adres URL notatnika, identyfikator artefaktu oraz dane cache do zapisu.

Format danych wyjściowych:
    Oczyszczony stan cache notatnika zapisany na dysku JSON.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from engines.learning_os.notebook_manager.constants import (  # noqa: F401
    CHAT_MODE_PREFIXES,
    GENERIC_STUDIO_TILE_NAMES,
    IGNORED_MATERIAL_ICONS,
    STUDIO_ARTIFACT_TYPES,
    VISUAL_STYLES_EXPLAINER,
    _extract_json_block,
    _is_english_language,
    _summarize_2_3_sentences,
    apply_tapnote_summaries_to_tree,
    flatten_mind_map_nodes,
    infer_artifact_type_from_title,
    is_valid_artifact_title,
    notebook_id_from_url,
    sanitize_studio_options,
)

class NotebookCacheStoreMixin:
    """Obsługa lokalnego cache JSON oraz kosza artefaktów Notebook Managera."""

    def _cache_file(self, notebook_id: str, user_id: int | None = None) -> Path:
        safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", notebook_id).strip("_") or "default_notebook"
        if user_id is not None:
            return self.cache_dir / f"u{int(user_id)}_{safe_id}.json"
        return self.cache_dir / f"{safe_id}.json"

    def load_cache(self, notebook_url: str, user_id: int | None = None) -> dict[str, Any]:
        """Wczytuje lokalny cache notatnika z izolacją per `user_id` i bezpiecznym fallbackiem do starego pliku."""
        nb_id = notebook_id_from_url(notebook_url)
        path = self._cache_file(nb_id, user_id=user_id)
        if user_id is not None and not path.exists():
            legacy_path = self._cache_file(nb_id, user_id=None)
            if legacy_path.exists():
                path = legacy_path
        default_state: dict[str, Any] = {
            "notebook_id": nb_id,
            "notebook_url": notebook_url,
            "title": "Notatnik NotebookLM",
            "sources": [],
            "chat_history": [],
            "artifacts": [],
            "trash": [],
            "mind_map": None,
            "updated_at": "",
        }
        if user_id is not None:
            default_state["user_id"] = int(user_id)
        if not path.exists():
            return default_state
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                merged = {**default_state, **data}
                if user_id is not None:
                    merged["user_id"] = int(user_id)
                raw_arts = merged.get("artifacts") or []
                cleaned_arts = []
                dirty_removed = False
                for art in raw_arts:
                    if not isinstance(art, dict):
                        dirty_removed = True
                        continue
                    title_str = str(art.get("title") or "").strip()
                    origin = art.get("source_origin") or ("NotebookLM" if art.get("type") == "studio" else "")
                    if not is_valid_artifact_title(title_str):
                        dirty_removed = True
                        continue
                    if title_str == "Mind Map (Tryb TapNote)":
                        art["title"] = "Mind Map"
                        dirty_removed = True
                    if not art.get("source_origin") and origin:
                        art["source_origin"] = origin
                    cleaned_arts.append(art)
                merged["artifacts"] = cleaned_arts
                if dirty_removed:
                    try:
                        path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
                    except Exception:
                        pass
                return merged
        except Exception:
            pass
        return default_state

    def save_cache(self, state: dict[str, Any], user_id: int | None = None) -> dict[str, Any]:
        """Zapisuje lokalny cache notatnika w JSON po twardym odfiltrowaniu śmieci z listy artefaktów."""
        nb_url = str(state.get("notebook_url") or "")
        nb_id = str(state.get("notebook_id") or notebook_id_from_url(nb_url))
        resolved_uid = user_id if user_id is not None else state.get("user_id")
        uid_int = int(resolved_uid) if resolved_uid is not None else None
        state["notebook_id"] = nb_id
        if uid_int is not None:
            state["user_id"] = uid_int
        state["updated_at"] = datetime.now().isoformat(timespec="seconds")
        raw_arts = state.get("artifacts") or []
        state["artifacts"] = [
            a for a in raw_arts
            if isinstance(a, dict) and is_valid_artifact_title(str(a.get("title") or ""))
        ]
        path = self._cache_file(nb_id, user_id=uid_int)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        return state

    @staticmethod
    def _normalize_notebook_url(notebook_url_or_id: str) -> str:
        raw = str(notebook_url_or_id or "").strip()
        if not raw:
            raise ValueError("Podaj adres URL lub ID notatnika NotebookLM.")
        if raw.startswith("http://") or raw.startswith("https://"):
            return raw
        return f"https://notebooklm.google.com/notebook/{raw.lstrip('/')}"

    def trash_artifact(self, notebook_url: str, artifact_id: str) -> dict[str, Any]:
        """Przenosi artefakt do trwałego kosza w cache notatnika."""
        state = self.load_cache(notebook_url)
        arts = state.get("artifacts") or []
        target = next((a for a in arts if a.get("id") == artifact_id), None)
        if not target:
            raise KeyError(f"Nie znaleziono artefaktu '{artifact_id}'.")
        state["artifacts"] = [a for a in arts if a.get("id") != artifact_id]
        state.setdefault("trash", []).insert(0, target)
        return self.save_cache(state)

    def restore_artifact(self, notebook_url: str, artifact_id: str) -> dict[str, Any]:
        """Przywraca artefakt z kosza na listę aktywnych artefaktów."""
        state = self.load_cache(notebook_url)
        trash = state.get("trash") or []
        target = next((a for a in trash if a.get("id") == artifact_id), None)
        if not target:
            raise KeyError(f"Nie znaleziono artefaktu '{artifact_id}' w koszu.")
        state["trash"] = [a for a in trash if a.get("id") != artifact_id]
        state.setdefault("artifacts", []).insert(0, target)
        return self.save_cache(state)

    def delete_artifact_permanently(self, notebook_url: str, artifact_id: str) -> dict[str, Any]:
        """Usuwa artefakt trwale z kosza (oraz opcjonalny plik lokalny w media_dir)."""
        state = self.load_cache(notebook_url)
        trash = state.get("trash") or []
        target = next((a for a in trash if a.get("id") == artifact_id), None)
        if not target:
            raise KeyError(f"Nie znaleziono artefaktu '{artifact_id}' w koszu.")
        media_url = str(target.get("media_url") or "")
        if media_url:
            p = (self.media_dir / Path(media_url).name).resolve()
            if p.parent == self.media_dir.resolve() and p.is_file():
                try:
                    p.unlink()
                except Exception:
                    pass
        state["trash"] = [a for a in trash if a.get("id") != artifact_id]
        return self.save_cache(state)

    def empty_trash(self, notebook_url: str) -> dict[str, Any]:
        """Opróżnia trwale cały kosz artefaktów dla danego notatnika."""
        state = self.load_cache(notebook_url)
        for target in state.get("trash") or []:
            media_url = str(target.get("media_url") or "")
            if media_url:
                p = (self.media_dir / Path(media_url).name).resolve()
                if p.parent == self.media_dir.resolve() and p.is_file():
                    try:
                        p.unlink()
                    except Exception:
                        pass
        state["trash"] = []
        return self.save_cache(state)
