"""
Cel pliku:
    Cienka fasada kompatybilności wstecznej dla `engines.learning_os.notebook_manager`.

Format danych wejściowych:
    Importy z `routers`, `engines.learning_os` i `tests`.

Format danych wyjściowych:
    Re-eksport `NotebookManagerService` oraz publicznych stałych i funkcji pomocniczych.

Klucze używane z `config.json`:
    `visual.notebooklm.*`.
"""

from __future__ import annotations

from engines.learning_os.notebook_manager.cache_store import (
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
from engines.learning_os.notebook_manager.service import NotebookManagerService

__all__ = [
    "CHAT_MODE_PREFIXES",
    "GENERIC_STUDIO_TILE_NAMES",
    "IGNORED_MATERIAL_ICONS",
    "STUDIO_ARTIFACT_TYPES",
    "VISUAL_STYLES_EXPLAINER",
    "NotebookManagerService",
    "apply_tapnote_summaries_to_tree",
    "flatten_mind_map_nodes",
    "infer_artifact_type_from_title",
    "is_valid_artifact_title",
    "notebook_id_from_url",
    "sanitize_studio_options",
]
