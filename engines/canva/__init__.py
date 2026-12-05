"""
Cel pliku:
    Pakiet integracji Canva Connect REST API (Canva Developers SDK) dla
    AI Video Factory: autoryzacja OAuth 2.0 PKCE, zarządzanie tokenami
    oraz automatyczne wypełnianie szablonów (Autofill) i eksport PNG.

Format danych wejściowych:
    - Zmienne środowiskowe `.env` (`CANVA_CLIENT_ID`, `CANVA_CLIENT_SECRET`,
      `CANVA_REDIRECT_URI`), dane z `Brain` (CSV/XLSX) oraz ID szablonów/projektów.

Format danych wyjściowych:
    - Eksportowane klasy i funkcje: `CanvaClient`, `CanvaApiError`,
      `CanvaAutofillService`, `extract_chart_data_for_canva`, `format_canva_error_message`.

Klucze używane z `config.json`:
    - `canva.*` (`chart_template_id`, `table_template_id`, `thumbnail_template_id`, `is_brand_template`).
"""

from engines.canva.autofill_service import CanvaAutofillService, extract_chart_data_for_canva
from engines.canva.canva_client import CanvaApiError, CanvaClient, format_canva_error_message

__all__ = [
    "CanvaApiError",
    "CanvaAutofillService",
    "CanvaClient",
    "extract_chart_data_for_canva",
    "format_canva_error_message",
]
