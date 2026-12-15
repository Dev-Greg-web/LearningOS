"""
Cel pliku:
    Stałe Studio NotebookLM, katalog stylów wizualnych oraz funkcje normalizacji i sanityzacji metadanych.

Format danych wejściowych:
    Surowe tytuły artefaktów, opcje Studio oraz dane JSON drzewa Mapy Myśli.

Format danych wyjściowych:
    Zwalidowane typy artefaktów, opcje konfiguracji i spłaszczone/uzupełnione węzły drzewa.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import json
import re
from typing import Any

STUDIO_ARTIFACT_TYPES: list[dict[str, str]] = [
    {"id": "audio_overview", "label": "Audio Overview", "icon": "headphones", "nlm_selector_text": "Audio Overview|Podsumowanie audio"},
    {"id": "video_overview", "label": "Video Overview", "icon": "video", "nlm_selector_text": "Video Overview|Podsumowanie wideo"},
    {"id": "report", "label": "Raport", "icon": "file-text", "nlm_selector_text": "Briefing Doc|Study Guide|Raport|Przewodnik|Reports"},
    {"id": "quiz", "label": "Quiz", "icon": "help-circle", "nlm_selector_text": "Quiz"},
    {"id": "slide_deck", "label": "Slide Deck", "icon": "presentation", "nlm_selector_text": "Slide Deck|Prezentacja"},
    {"id": "mind_map", "label": "Mind Map", "icon": "git-branch", "nlm_selector_text": "Mind Map|Mapa myśli"},
    {"id": "flashcards", "label": "Flashcards", "icon": "layers", "nlm_selector_text": "Flashcards|Fiszki"},
    {"id": "infographic", "label": "Infographic", "icon": "bar-chart-2", "nlm_selector_text": "Infographic|Infografika"},
    {"id": "timeline", "label": "Oś czasu", "icon": "clock", "nlm_selector_text": ""},
    {"id": "cause_effect", "label": "Przyczyna → Skutek", "icon": "workflow", "nlm_selector_text": ""},
    {"id": "comic", "label": "Komiks", "icon": "book-open", "nlm_selector_text": "Comic|Komiks"},
]

IGNORED_MATERIAL_ICONS: set[str] = {
    "audio_spark",
    "tablet",
    "videocam",
    "flowchart",
    "auto_tab_group",
    "copy",
    "stacked_bar_chart",
    "more_vert",
    "more_horiz",
    "play_arrow",
    "pause",
    "stop",
    "download",
    "delete",
    "edit",
    "share",
    "refresh",
    "add",
    "close",
    "expand_more",
    "chevron_right",
    "article",
    "quiz",
    "style",
    "headphones",
    "smart_display",
    "summarize",
    "description",
    "account_tree",
    "timeline",
    "hub",
    "menu",
    "check",
    "info",
    "open_in_new",
    "content_copy",
    "podcasts",
    "slideshow",
    "schema",
    "lightbulb",
    "notes",
    "edit_note",
    "fact_check",
    "bar_chart",
    "auto_awesome",
    "graphic_eq",
    "movie",
    "school",
    "psychology",
    "visibility",
    "download_for_offline",
    "more",
    "keep",
    "push_pin",
    "thumb_up",
    "thumb_down",
}

CHAT_MODE_PREFIXES: dict[str, str] = {
    "eli14": "Wytłumacz prosto (jak dla 14-latka), używając jasnych przykładów z tych źródeł: ",
    "facts": "Podaj wyłącznie twarde fakty ze źródeł w zwięzłych punktach (bez lania wody): ",
    "quiz_me": "Odpytaj mnie z tego materiału — zadaj 3 konkretne pytania sprawdzające zrozumienie (bez podawania odpowiedzi od razu): ",
    "contradictions": "Przeanalizuj źródła i wskaż ewentualne sprzeczności, rozbieżności lub różne perspektywy między nimi: ",
}

VISUAL_STYLES_EXPLAINER: tuple[str, ...] = (
    "Auto-select",
    "Custom",
    "Classic",
    "Whiteboard",
    "Kawaii",
    "Anime",
    "Watercolor",
    "Retro Print",
    "Heritage",
    "Papercraft",
)

def _is_english_language(lang: str) -> bool:
    low = str(lang or "").strip().lower()
    return low.startswith("en") or "angiel" in low

def sanitize_studio_options(artifact_type: str, options: dict[str, Any] | None = None) -> dict[str, Any]:
    """Waliduje i normalizuje parametry konfiguratora Studio 1:1 zgodnie z regułami NotebookLM."""
    raw = dict(options or {})
    language = str(raw.get("language") or "polski").strip() or "polski"
    selected_sources = [str(s).strip() for s in (raw.get("selected_sources") or []) if str(s).strip()]
    focus_prompt = str(raw.get("focus_prompt") or "").strip()

    clean: dict[str, Any] = {
        "language": language,
        "selected_sources": selected_sources,
        "focus_prompt": focus_prompt,
    }

    if artifact_type == "audio_overview":
        fmt = str(raw.get("format") or "Deep Dive").strip()
        if fmt not in {"Deep Dive", "Brief", "Critique", "Debate"}:
            fmt = "Deep Dive"
        clean["format"] = fmt
        if fmt == "Brief":
            clean["length"] = None
        else:
            length = str(raw.get("length") or "Default").strip()
            if length not in {"Short", "Default", "Long"}:
                length = "Default"
            if length == "Long" and not _is_english_language(language):
                length = "Default"
            clean["length"] = length
    elif artifact_type == "video_overview":
        fmt = str(raw.get("format") or "Explainer").strip()
        if fmt not in {"Cinematic", "Short", "Explainer"}:
            fmt = "Explainer"
        clean["format"] = fmt
        if fmt == "Cinematic":
            clean["language"] = "English"
            clean["visual_style"] = None
        elif fmt == "Explainer":
            vis = str(raw.get("visual_style") or "Auto-select").strip()
            if vis not in VISUAL_STYLES_EXPLAINER:
                vis = "Auto-select"
            clean["visual_style"] = vis
        else:
            clean["visual_style"] = None
        clean["review_producer_notes"] = bool(raw.get("review_producer_notes", False))
    elif artifact_type == "report":
        rfmt = str(raw.get("report_format") or "Document").strip()
        if rfmt not in {"Interactive", "Document"}:
            rfmt = "Document"
        clean["report_format"] = rfmt
        default_tpl = "Learning Overview" if rfmt == "Interactive" else "Briefing Doc"
        clean["template"] = str(raw.get("template") or default_tpl).strip() or default_tpl
    elif artifact_type == "quiz":
        nq = str(raw.get("num_questions") or "Standard").strip()
        if nq not in {"Fewer", "Standard", "More"}:
            nq = "Standard"
        diff = str(raw.get("difficulty") or "Medium").strip()
        if diff not in {"Easy", "Medium", "Hard"}:
            diff = "Medium"
        inc_img = str(raw.get("include_images") or "Include").strip()
        if inc_img not in {"Include", "Text Only"}:
            inc_img = "Include"
        allowed_qtypes = ["Multiple Choice", "Multiple Select", "Fill in the Blank", "Short Answer"]
        qtypes = [qt for qt in (raw.get("question_types") or []) if qt in allowed_qtypes]
        if not qtypes:
            qtypes = ["Multiple Choice"]
        clean["num_questions"] = nq
        clean["difficulty"] = diff
        clean["include_images"] = inc_img
        clean["question_types"] = qtypes
    elif artifact_type == "slide_deck":
        fmt = str(raw.get("format") or "Detailed Deck").strip()
        if fmt not in {"Detailed Deck", "Presenter Slides"}:
            fmt = "Detailed Deck"
        length = str(raw.get("length") or "Default").strip()
        if length not in {"Short", "Default"}:
            length = "Default"
        clean["format"] = fmt
        clean["length"] = length
        clean["review_outline"] = bool(raw.get("review_outline", False))
    elif artifact_type in {"flashcards", "infographic"}:
        length = str(raw.get("length") or "Default").strip()
        if length not in {"Short", "Default", "Long"}:
            length = "Default"
        if length == "Long" and not _is_english_language(language):
            length = "Default"
        clean["length"] = length
    elif artifact_type == "mind_map":
        clean["hybrid_mode"] = bool(raw.get("hybrid_mode", True))

    return clean

GENERIC_STUDIO_TILE_NAMES: set[str] = {
    "audio overview",
    "video overview",
    "reports",
    "raport",
    "quiz",
    "slide deck",
    "mind map",
    "flashcards",
    "infographic",
    "audio overview slide deck",
}

def is_valid_artifact_title(raw_title: str) -> bool:
    """Odfiltrowuje ligaturowe nazwy ikon Material/Google, wiersze metadat oraz puste nazwy kafelków Studio."""
    txt = str(raw_title or "").strip()
    if len(txt) < 3 or len(txt) > 180:
        return False
    # Brak liter/cyfr (sama interpunkcja / emotki)
    if not re.search(r"[A-Za-z0-9ĄĆĘŁŃÓŚŹŻąćęłńóśźż]", txt):
        return False
    low = txt.lower()
    if low in IGNORED_MATERIAL_ICONS or low in GENERIC_STUDIO_TILE_NAMES:
        return False
    # Nazwy ikon Google w snake_case (np. `auto_tab_group`, `stacked_bar_chart`)
    if re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)+", txt):
        return False
    # Wiersze metadat np. "5 sources · 2m ago", "12 źródeł", "just now", "· 14h ago"
    if re.match(r"^[\d\s·•]*(?:source|sources|źródeł|źródła|źródło)\b", low):
        return False
    if re.search(r"\b\d+\s+(?:source|sources|źródeł|źródła|źródło)\b", low) and ("·" in low or "ago" in low or "temu" in low or len(low) < 40):
        return False
    if re.match(r"^(?:just now|today|yesterday|przed chwilą|dzisiaj|wczoraj|\d+\s*(?:min|sec|h|d|m|s|godz|dni|tyg)\s*(?:ago|temu)?)\b", low):
        return False
    return True

def infer_artifact_type_from_title(title: str, icon_hint: str = "") -> str:
    """Rozpoznaje typ artefaktu na podstawie ikony/klasy DOM obok karty lub tytułu."""
    hint = str(icon_hint or "").lower()
    if any(k in hint for k in ("audio_spark", "podcasts", "headphones", "graphic_eq")):
        return "audio_overview"
    if any(k in hint for k in ("videocam", "movie", "smart_display")):
        return "video_overview"
    if any(k in hint for k in ("tablet", "slideshow", "present_to_all", "co_present")):
        return "slide_deck"
    if any(k in hint for k in ("flowchart", "account_tree", "hub", "schema")):
        return "mind_map"
    if "quiz" in hint:
        return "quiz"
    if any(k in hint for k in ("auto_tab_group", "style", "layers", "cards")):
        return "flashcards"
    if any(k in hint for k in ("stacked_bar_chart", "bar_chart", "insert_chart", "analytics")):
        return "infographic"

    low = str(title or "").lower()
    if "audio" in low or "podcast" in low:
        return "audio_overview"
    if "video" in low or "wideo" in low:
        return "video_overview"
    if "mind map" in low or "mapa myśli" in low:
        return "mind_map"
    if "slide" in low or "prezentac" in low:
        return "slide_deck"
    if "quiz" in low:
        return "quiz"
    if "flashcard" in low or "fiszk" in low:
        return "flashcards"
    if "infographic" in low or "infografik" in low:
        return "infographic"
    if "oś czasu" in low or "timeline" in low:
        return "timeline"
    if "przyczynowo" in low or "cause" in low:
        return "cause_effect"
    return "report"

def notebook_id_from_url(url: str) -> str:
    """Wyciąga bezpieczny identyfikator notatnika z adresu URL NotebookLM."""
    raw = str(url or "").strip()
    m = re.search(r"/notebook/([A-Za-z0-9_-]+)", raw)
    if m:
        return m.group(1)
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", raw).strip("_")
    return slug[:64] or "default_notebook"

def _extract_json_block(raw_text: str) -> Any:
    """Wyciąga pierwszy poprawny obiekt lub tablicę JSON z odpowiedzi tekstowej."""
    text = str(raw_text or "").strip()
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.I)
    if fenced:
        text = fenced.group(1).strip()
    for start_ch, end_ch in (("{", "}"), ("[", "]")):
        s_idx = text.find(start_ch)
        e_idx = text.rfind(end_ch)
        if s_idx != -1 and e_idx > s_idx:
            candidate = text[s_idx : e_idx + 1]
            try:
                return json.loads(candidate)
            except Exception:
                continue
    return json.loads(text)

def flatten_mind_map_nodes(node: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Spłaszcza drzewo węzłów mapy myśli do listy referencji słowników."""
    if not isinstance(node, dict):
        return []
    out = [node]
    for child in node.get("children") or []:
        out.extend(flatten_mind_map_nodes(child))
    return out

def apply_tapnote_summaries_to_tree(tree: dict[str, Any], raw_reply: str) -> dict[str, Any]:
    """Dopisuje zwięzłe 2-3 zdaniowe opisy TapNote (`summary`) do węzłów mapy myśli."""
    try:
        parsed = _extract_json_block(raw_reply)
    except Exception:
        parsed = {}

    summaries_by_key: dict[str, str] = {}
    if isinstance(parsed, dict):
        items = parsed.get("nodes") if isinstance(parsed.get("nodes"), list) else None
        if items is not None:
            for it in items:
                if isinstance(it, dict):
                    nid = str(it.get("id") or "").strip()
                    lbl = str(it.get("label") or "").strip().lower()
                    sm = str(it.get("summary") or "").strip()
                    if nid and sm:
                        summaries_by_key[nid] = sm
                    if lbl and sm:
                        summaries_by_key[lbl] = sm
        else:
            for k, v in parsed.items():
                if isinstance(v, str) and v.strip():
                    summaries_by_key[str(k).strip()] = v.strip()
                    summaries_by_key[str(k).strip().lower()] = v.strip()
    elif isinstance(parsed, list):
        for it in parsed:
            if isinstance(it, dict):
                nid = str(it.get("id") or "").strip()
                lbl = str(it.get("label") or "").strip().lower()
                sm = str(it.get("summary") or "").strip()
                if nid and sm:
                    summaries_by_key[nid] = sm
                if lbl and sm:
                    summaries_by_key[lbl] = sm

    for node in flatten_mind_map_nodes(tree):
        nid = str(node.get("id") or "").strip()
        lbl = str(node.get("label") or "").strip().lower()
        found = summaries_by_key.get(nid) or summaries_by_key.get(lbl)
        if found:
            node["summary"] = found
        node.setdefault("status", "new")
        node.setdefault("icon", "💡")
        node.setdefault("color", "amber")
    return tree

def _summarize_2_3_sentences(text: str) -> str:
    """Tworzy zwięzłe 2-3 zdaniowe podsumowanie z tekstu odpowiedzi."""
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return ""
    sentences = re.split(r"(?<=[.!?])\s+", clean)
    return " ".join(sentences[:3]).strip()[:420]

