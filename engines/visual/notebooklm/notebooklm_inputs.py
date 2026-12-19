"""Cel pliku:
    Odczyt danych wejściowych renderowania NotebookLM.

Format danych wejściowych:
    Temat, adres lub słownik konfiguracji.

Format danych wyjściowych:
    Parametry renderowania i wybór źródeł.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from typing import Any


def parse_render_source(source: dict[str, Any] | str) -> tuple:
    topic = ""
    notebook_url = ""
    notebook_title = ""
    nlm_style = "casino_emerald_gold"
    nlm_brief = ""
    nlm_format = "Presenter Slides"
    nlm_length = "Default"
    nlm_language = "polski"
    source_mode = "auto_research"
    local_context = ""

    if isinstance(source, dict):
        topic = str(source.get("topic") or source.get("project_title") or "").strip()
        notebook_url = str(source.get("notebook_url") or source.get("url") or "").strip()
        notebook_title = str(source.get("notebook_title") or "").strip()
        nlm_style = str(source.get("nlm_style") or nlm_style).strip()
        nlm_brief = str(source.get("nlm_brief") or "").strip()
        nlm_format = str(source.get("nlm_format") or nlm_format).strip()
        nlm_length = str(source.get("nlm_length") or nlm_length).strip()
        nlm_language = str(source.get("nlm_language") or nlm_language).strip()
        source_mode = str(source.get("source_mode") or source_mode).strip()
        local_context = str(source.get("local_context") or "").strip()
        if not topic and notebook_title:
            topic = notebook_title
    else:
        raw_source = str(source).strip()
        if raw_source.startswith("http"):
            notebook_url = raw_source
        else:
            topic = raw_source

    use_local_sources = source_mode == "local_sources" and bool(local_context)
    use_existing_notebook = bool(notebook_url.startswith("http") or notebook_title) and not use_local_sources
    has_topic_to_research = bool(topic and not use_existing_notebook and not use_local_sources)
    if not has_topic_to_research and not use_existing_notebook and not use_local_sources:
        raise ValueError("Podaj temat do wyszukania w NotebookLM albo wybierz istniejący notatnik.")

    return (topic, notebook_url, notebook_title, nlm_style, nlm_brief, nlm_format,
            nlm_length, nlm_language, local_context, use_local_sources,
            use_existing_notebook, has_topic_to_research)
