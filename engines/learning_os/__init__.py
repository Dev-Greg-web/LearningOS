"""
Cel pliku:
    Pakiet usług Learning OS udostępniający backend dla aktywnych modułów
    **Desk Dash** (zarządzanie i walidacja zestawów JSON oraz konfiguracja aplikacji)
    oraz **Canva Bulk Create** (parsowanie 30 zagadek do 30 osobnych klipów,
    eksport CSV, podpinanie wideo i kolejka publikacji na YouTube).

Format danych wejściowych:
    - Katalog bazowy aplikacji (`BASE_DIR`), konfiguracja z `config.json`
      oraz dane JSON / tekstowe z interfejsu Learning OS.

Format danych wyjściowych:
    - Klasy usługowe `DeskDashService`, `CanvaBulkService` oraz stałe workflow
      `CANVA_BULK_TEMPLATE_URL` i `DEFAULT_RIDDLES_PROMPT`.

Klucze używane z `config.json`:
    - `learning_os.desk_dash.*`, `gemini_web.cdp_url`, `paths.output_dir`.
"""

from engines.learning_os.canva_bulk_service import (
    CANVA_BULK_TEMPLATE_URL,
    DEFAULT_RIDDLES_PROMPT,
    CanvaBulkService,
    compute_next_18_00_slot,
)
from engines.learning_os.desk_dash_service import DeskDashService
from engines.learning_os.notebook_manager_service import (
    STUDIO_ARTIFACT_TYPES,
    NotebookManagerService,
    apply_tapnote_summaries_to_tree,
    is_valid_artifact_title,
    sanitize_studio_options,
)

__all__ = [
    "CANVA_BULK_TEMPLATE_URL",
    "DEFAULT_RIDDLES_PROMPT",
    "STUDIO_ARTIFACT_TYPES",
    "CanvaBulkService",
    "DeskDashService",
    "NotebookManagerService",
    "apply_tapnote_summaries_to_tree",
    "compute_next_18_00_slot",
    "is_valid_artifact_title",
    "sanitize_studio_options",
]
