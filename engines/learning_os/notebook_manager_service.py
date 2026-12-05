"""
Cel pliku:
    Serwis backendowy modułu **Notebook Manager v4.0** w Learning OS:
    automatyzacja Google NotebookLM przez Playwright (`chrome_nlm_profile`),
    wybór trybu generowania (**NotebookLM** vs **Wersja własna** + tryb hybrydowy
    **Przerobiony z NLM**), obsługa 10 artefaktów Studio (8 bazowych + Oś czasu +
    Schemat przyczynowo-skutkowy), odfiltrowywanie ikon Material/Google z DOM,
    interaktywna mapa myśli TapNote z pełną edycją węzłów i statusami nauki,
    Chat Bridge v4.0 (tryby odpowiedzi, klikalne cytowania, przypinanie notatek)
    oraz 1-Click Pipeline do **AI Video Factory** i **Desk Dash**.

Format danych wejściowych:
    - Temat badawczy, pliki/foldery/linki źródłowe, `notebook_url`, prompt czatu
      z opcjonalnym trybem (`mode_chip`), typ i tryb generatora Studio, operacje
      CRUD na węzłach mapy myśli oraz żądania 1-Click Pipeline.

Format danych wyjściowych:
    - Znormalizowany stan notatnika (`notebook_url`, `title`, `sources`,
      `chat_history`, `artifacts`, `mind_map`), zadania Studio, skonwertowane
      dane dla Desk Dash / AI Video Factory oraz cache JSON.

Klucze używane z `config.json`:
    - `visual.notebooklm.profile_dir`
    - `visual.notebooklm.timeout_ms`
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from playwright.async_api import async_playwright

from config_loader import load_config
from engines.audio.voicestudio_engine import VoiceStudioAudioEngine
from engines.gemini_web_bot import CHROME_PROFILE_LOCK, launch_visible_chrome
from engines.visual.notebooklm_engine import NotebookLMVisualEngine, close_open_dropdowns
from engines.composer.universal_media import ensure_universal_mp4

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


class NotebookManagerService:
    """Zarządza mostem Playwright NotebookLM, 3-kolumnowym Studio v4.0 i cache TapNote."""

    def __init__(self, base_dir: Path, config: dict[str, Any] | None = None) -> None:
        self.base_dir = Path(base_dir)
        self.config_path = self.base_dir / "config.json"
        self.cache_dir = self.base_dir / "temp" / "notebook_manager_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.media_dir = self.base_dir / "temp" / "notebook_manager_media"
        self.media_dir.mkdir(parents=True, exist_ok=True)
        self._config = config
        self._studio_tasks: dict[str, dict[str, Any]] = {}

    def _get_config(self) -> dict[str, Any]:
        return load_config(self.config_path) if self.config_path.exists() else (self._config or {})

    def _nlm_engine(self) -> NotebookLMVisualEngine:
        return NotebookLMVisualEngine(self._get_config())

    def _cache_file(self, notebook_id: str) -> Path:
        safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", notebook_id).strip("_") or "default_notebook"
        return self.cache_dir / f"{safe_id}.json"

    def load_cache(self, notebook_url: str) -> dict[str, Any]:
        """Wczytuje lokalny cache notatnika."""
        nb_id = notebook_id_from_url(notebook_url)
        path = self._cache_file(nb_id)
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
        if not path.exists():
            return default_state
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                merged = {**default_state, **data}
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

    def save_cache(self, state: dict[str, Any]) -> dict[str, Any]:
        """Zapisuje lokalny cache notatnika w JSON po twardym odfiltrowaniu śmieci z listy artefaktów."""
        nb_url = str(state.get("notebook_url") or "")
        nb_id = str(state.get("notebook_id") or notebook_id_from_url(nb_url))
        state["notebook_id"] = nb_id
        state["updated_at"] = datetime.now().isoformat(timespec="seconds")
        raw_arts = state.get("artifacts") or []
        state["artifacts"] = [
            a for a in raw_arts
            if isinstance(a, dict) and is_valid_artifact_title(str(a.get("title") or ""))
        ]
        path = self._cache_file(nb_id)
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

    async def _scrape_notebook_workspace(self, page: Any, notebook_url: str, fallback_title: str = "") -> dict[str, Any]:
        """Odczytuje tytuł, listę źródeł oraz przefiltrowane artefakty Studio (bez nazw ikon Material)."""
        await page.wait_for_timeout(1200)
        scraped = await page.evaluate(
            """() => {
                const titleEl = document.querySelector('input[aria-label*="title" i], input[aria-label*="tytuł" i], h1, .notebook-title');
                const title = titleEl ? (titleEl.value || titleEl.textContent || '').trim() : '';

                const sources = [];
                const seenSrc = new Set();
                document.querySelectorAll('.source-title, [class*="source-title"], [data-testid*="source-name"], .source-item-title').forEach((el, idx) => {
                    const txt = (el.textContent || '').trim();
                    if (txt && txt.length < 180 && !seenSrc.has(txt)) {
                        seenSrc.add(txt);
                        const row = el.closest('[role="listitem"], .source-item, mat-list-item, div');
                        const chk = row ? row.querySelector('input[type="checkbox"], [role="checkbox"]') : null;
                        const selected = chk ? (chk.checked !== undefined ? Boolean(chk.checked) : chk.getAttribute('aria-checked') !== 'false') : true;
                        sources.push({ id: `src_${idx + 1}`, title: txt, selected, kind: 'NLM Source', snippet: '' });
                    }
                });

                const artifacts = [];
                const seenArt = new Set();
                const isMetaLine = (ln) => /^(\\d+\\s*(source|sources|źródeł|źródła|źródło)|just now|today|yesterday|\\d+\\s*(min|sec|h|d|m|s|godz|dni)\\s*(ago|temu)?)/i.test(ln) || /\\b(sources?|źródeł)\\b.*[·•]/i.test(ln);
                document.querySelectorAll('[class*="artifact"], [data-testid*="artifact"], .studio-card, .generated-item').forEach((el) => {
                    const iconTokens = Array.from(el.querySelectorAll('mat-icon, .google-symbols, .material-icons, .material-symbols-outlined, .material-symbols-rounded, .material-symbols-sharp'))
                        .map(n => (n.textContent || n.getAttribute('aria-label') || '').trim())
                        .filter(Boolean);
                    const iconHint = [el.className || '', ...iconTokens].join(' ');
                    const clone = el.cloneNode(true);
                    clone.querySelectorAll('mat-icon, .google-symbols, .material-icons, .material-symbols-outlined, .material-symbols-rounded, .material-symbols-sharp, svg, button[aria-label*="more" i], [aria-hidden="true"]').forEach(n => n.remove());
                    const lines = (clone.innerText || clone.textContent || '')
                        .split('\\n')
                        .map(s => s.trim())
                        .filter(Boolean);
                    let pickedTitle = '';
                    let pickedMeta = '';
                    for (const line of lines) {
                        if (isMetaLine(line)) {
                            if (!pickedMeta) pickedMeta = line;
                            continue;
                        }
                        if (!pickedTitle && line.length >= 3 && line.length < 180) {
                            pickedTitle = line;
                        }
                    }
                    if (pickedTitle && !seenArt.has(pickedTitle)) {
                        seenArt.add(pickedTitle);
                        artifacts.push({ title: pickedTitle, meta: pickedMeta, icon_hint: iconHint });
                    }
                });

                return { title, sources, artifacts };
            }"""
        )

        cached = self.load_cache(notebook_url)
        cached["notebook_url"] = notebook_url
        cached["notebook_id"] = notebook_id_from_url(notebook_url)
        scraped_title = str(scraped.get("title") or "").strip()
        if scraped_title:
            cached["title"] = scraped_title
        elif fallback_title:
            cached["title"] = fallback_title

        if scraped.get("sources"):
            existing_by_title = {s.get("title"): s for s in cached.get("sources", [])}
            merged_sources = list(scraped["sources"])
            for s in cached.get("sources", []):
                if s.get("kind") == "Przypięta notatka" and s.get("title") not in {m["title"] for m in merged_sources}:
                    merged_sources.append(s)
                elif s.get("title") in existing_by_title and s.get("snippet"):
                    for m in merged_sources:
                        if m.get("title") == s.get("title"):
                            m["snippet"] = s["snippet"]
            cached["sources"] = merged_sources

        # Zachowaj własne / przerobione artefakty oraz przefiltrowane artefakty z NLM (nadpisując tymczasowe 'Generating...')
        def _is_temp_gen(t: str) -> bool:
            return bool(re.match(r"^(?:generating|generowanie|tworzenie|loading)\b", str(t or "").strip(), re.I))

        custom_or_remixed = [
            a for a in cached.get("artifacts", []) if a.get("source_origin") in ("Własny", "Przerobiony z NLM")
        ]
        nlm_filtered: list[dict[str, Any]] = []
        scraped_types_present: set[str] = set()
        for idx, raw_item in enumerate(scraped.get("artifacts") or [], start=1):
            raw_name = raw_item.get("title", "") if isinstance(raw_item, dict) else str(raw_item or "")
            raw_meta = raw_item.get("meta", "") if isinstance(raw_item, dict) else ""
            raw_hint = raw_item.get("icon_hint", "") if isinstance(raw_item, dict) else ""
            if not is_valid_artifact_title(raw_name):
                continue
            art_type = infer_artifact_type_from_title(raw_name, icon_hint=raw_hint)
            scraped_types_present.add(art_type)
            existing = next((a for a in cached.get("artifacts", []) if a.get("title") == raw_name), None)
            if not existing and not _is_temp_gen(raw_name):
                placeholder = next(
                    (
                        a for a in cached.get("artifacts", [])
                        if a.get("source_origin") == "NotebookLM"
                        and a.get("artifact_type") == art_type
                        and _is_temp_gen(str(a.get("title") or ""))
                    ),
                    None,
                )
                if placeholder:
                    placeholder["title"] = raw_name
                    placeholder["status"] = "Gotowy"
                    existing = placeholder
            if existing:
                if raw_meta:
                    existing["meta"] = raw_meta
                nlm_filtered.append(existing)
            else:
                nlm_filtered.append(
                    {
                        "id": f"nlm_art_{idx}",
                        "title": raw_name,
                        "meta": raw_meta,
                        "artifact_type": art_type,
                        "source_origin": "NotebookLM",
                        "status": "Gotowy",
                        "created_at": datetime.now().strftime("%H:%M"),
                        "payload": {},
                    }
                )
        if nlm_filtered or custom_or_remixed:
            seen_titles = {a["title"] for a in custom_or_remixed}
            final_nlm = [
                a for a in nlm_filtered
                if a["title"] not in seen_titles
                and not (_is_temp_gen(str(a.get("title") or "")) and any(not _is_temp_gen(str(o.get("title") or "")) and o.get("artifact_type") == a.get("artifact_type") for o in nlm_filtered))
            ]
            cached["artifacts"] = custom_or_remixed + final_nlm
        return self.save_cache(cached)

    async def create_from_topic(self, topic: str) -> dict[str, Any]:
        """Ścieżka 1: Tworzy nowy notatnik z tematu i uruchamia Fast Research (Discover / Web search)."""
        clean_topic = str(topic or "").strip()
        if not clean_topic:
            raise ValueError("Podaj temat do wyszukania źródeł w NotebookLM.")

        engine = self._nlm_engine()
        profile_dir = engine._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    await page.goto("https://notebooklm.google.com/", wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(2500)
                    if "accounts.google.com" in page.url.lower():
                        raise RuntimeError("Brak aktywnej sesji Google w NotebookLM. Otwórz okno bota i zaloguj się.")
                    await engine._create_notebook_and_fast_research(page, clean_topic)
                    await engine._rename_notebook(page, clean_topic)
                    return await self._scrape_notebook_workspace(page, page.url, fallback_title=clean_topic)
                finally:
                    await context.close()

    async def create_from_sources(
        self,
        title: str,
        urls: list[str] | None = None,
        pasted_texts: list[dict[str, str]] | None = None,
        file_paths: list[str] | None = None,
    ) -> dict[str, Any]:
        """Ścieżka 2: Tworzy nowy notatnik i dodaje własne źródła."""
        clean_title = str(title or "Moje źródła — Learning OS").strip()
        clean_urls = [u.strip() for u in (urls or []) if u and u.strip()]
        clean_texts = [t for t in (pasted_texts or []) if str(t.get("content") or "").strip()]
        clean_files = [str(Path(fp)) for fp in (file_paths or []) if fp and Path(fp).is_file()]

        if not (clean_urls or clean_texts or clean_files):
            raise ValueError("Dodaj co najmniej jedno źródło: plik, folder lokalny lub link WWW/YouTube.")

        engine = self._nlm_engine()
        profile_dir = engine._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    await page.goto("https://notebooklm.google.com/", wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(2500)
                    if "accounts.google.com" in page.url.lower():
                        raise RuntimeError("Brak aktywnej sesji Google w NotebookLM. Otwórz okno bota i zaloguj się.")

                    combined_text = "\n\n".join(
                        f"=== {t.get('title', 'Źródło')} ===\n{t.get('content', '')}" for t in clean_texts
                    ).strip()
                    if combined_text:
                        await engine._create_notebook_from_pasted_text(page, clean_title, combined_text)
                    else:
                        create_btn = page.get_by_role(
                            "button",
                            name=re.compile(r"utwórz\s*nowy|create\s*new|new\s*notebook|nowy\s*notatnik", re.I),
                        ).first
                        await create_btn.wait_for(state="visible", timeout=30000)
                        await create_btn.click()
                        await page.wait_for_timeout(2000)

                    for fp in clean_files:
                        await self._add_file_on_page(page, Path(fp))
                    for url in clean_urls:
                        await self._add_url_on_page(page, url)

                    await engine._rename_notebook(page, clean_title)
                    return await self._scrape_notebook_workspace(page, page.url, fallback_title=clean_title)
                finally:
                    await context.close()

    async def open_existing_notebook(self, notebook_url_or_id: str, title: str | None = None) -> dict[str, Any]:
        """Ścieżka 3: Otwiera istniejący notatnik z konta Google i pobiera źródła oraz artefakty."""
        nb_url = self._normalize_notebook_url(notebook_url_or_id)
        engine = self._nlm_engine()
        profile_dir = engine._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    await page.goto(nb_url, wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(3000)
                    if "accounts.google.com" in page.url.lower():
                        raise RuntimeError("Brak aktywnej sesji Google w NotebookLM. Otwórz okno bota i zaloguj się.")
                    return await self._scrape_notebook_workspace(page, nb_url, fallback_title=title or "")
                finally:
                    await context.close()

    async def _open_add_source_modal(self, page: Any) -> None:
        add_btn = page.locator(
            'button:has-text("Add source"), button:has-text("Dodaj źródło"), '
            'button[aria-label*="Add source" i], button[aria-label*="Dodaj źródło" i]'
        ).first
        if await add_btn.count() > 0 and await add_btn.is_visible():
            await add_btn.click()
            await page.wait_for_timeout(1000)

    async def _add_url_on_page(self, page: Any, url: str) -> None:
        await self._open_add_source_modal(page)
        is_yt = "youtube.com" in url.lower() or "youtu.be" in url.lower()
        chip_sel = (
            'button:has-text("YouTube"), [role="button"]:has-text("YouTube")'
            if is_yt
            else 'button:has-text("Website"), button:has-text("Witryna"), [role="button"]:has-text("Website")'
        )
        chip = page.locator(chip_sel).first
        if await chip.count() > 0 and await chip.is_visible():
            await chip.click()
            await page.wait_for_timeout(600)
        inp = page.locator('mat-dialog-container input, mat-dialog-container textarea, [role="dialog"] input').first
        await inp.wait_for(state="visible", timeout=10000)
        await inp.fill(url)
        insert_btn = page.locator('mat-dialog-container button:has-text("Insert"), mat-dialog-container button:has-text("Wstaw")').last
        await insert_btn.click()
        await page.wait_for_timeout(2500)

    async def _add_file_on_page(self, page: Any, file_path: Path) -> None:
        await self._open_add_source_modal(page)
        file_input = page.locator('input[type="file"]').first
        await file_input.set_input_files(str(file_path))
        await page.wait_for_timeout(3500)

    async def add_source_to_notebook(
        self,
        notebook_url: str,
        source_type: str,
        value: str,
        title: str | None = None,
    ) -> dict[str, Any]:
        """Dodaje nowe źródło do aktywnego notatnika."""
        nb_url = self._normalize_notebook_url(notebook_url)
        engine = self._nlm_engine()
        profile_dir = engine._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    await page.goto(nb_url, wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(2500)
                    if source_type == "file":
                        await self._add_file_on_page(page, Path(value))
                    elif source_type == "url":
                        await self._add_url_on_page(page, value)
                    else:
                        await self._open_add_source_modal(page)
                        copied_chip = page.locator('button:has-text("Copied text"), button:has-text("Skopiowany tekst")').first
                        if await copied_chip.count() > 0:
                            await copied_chip.click()
                            await page.wait_for_timeout(600)
                        area = page.locator('mat-dialog-container textarea, [role="dialog"] textarea').last
                        await area.wait_for(state="visible", timeout=10000)
                        await area.fill(value)
                        ins = page.locator('mat-dialog-container button:has-text("Insert"), mat-dialog-container button:has-text("Wstaw")').last
                        await ins.click()
                        await page.wait_for_timeout(2500)

                    return await self._scrape_notebook_workspace(page, nb_url, fallback_title=title or "")
                finally:
                    await context.close()

    def toggle_source(self, notebook_url: str, source_id: str, selected: bool) -> dict[str, Any]:
        """Przełącza zaznaczenie źródła w cache notatnika."""
        state = self.load_cache(notebook_url)
        for src in state.get("sources", []):
            if src.get("id") == source_id or src.get("title") == source_id:
                src["selected"] = bool(selected)
        return self.save_cache(state)

    def pin_chat_reply_as_source(self, notebook_url: str, reply_text: str, title: str | None = None) -> dict[str, Any]:
        """Przypina odpowiedź asystenta z czatu jako nową notatkę/źródło w aktywnym notatniku."""
        clean_text = str(reply_text or "").strip()
        if not clean_text:
            raise ValueError("Treść odpowiedzi do przypięcia jest pusta.")
        state = self.load_cache(notebook_url)
        src_title = str(title or "").strip() or f"Notatka: {clean_text[:48].rstrip()}..."
        state.setdefault("sources", []).append(
            {
                "id": f"note_{uuid.uuid4().hex[:6]}",
                "title": src_title,
                "selected": True,
                "kind": "Przypięta notatka",
                "snippet": clean_text,
            }
        )
        return self.save_cache(state)

    def add_chat_reply_as_mindmap_node(
        self,
        notebook_url: str,
        reply_text: str,
        label: str | None = None,
        parent_id: str = "root",
    ) -> dict[str, Any]:
        """Tworzy nowy kafelek na mapie myśli TapNote na podstawie odpowiedzi z czatu."""
        clean_text = str(reply_text or "").strip()
        if not clean_text:
            raise ValueError("Brak treści odpowiedzi do dodania na mapę myśli.")
        summary = _summarize_2_3_sentences(clean_text)
        node_label = str(label or "").strip() or clean_text.split("\n")[0][:60].strip(" .:-") or "Nowa notatka"
        return self.add_mind_map_node(
            notebook_url=notebook_url,
            parent_id=parent_id,
            label=node_label,
            icon="📌",
            summary=summary,
            color="cyan",
        )

    async def send_chat_message(
        self,
        notebook_url: str,
        prompt: str,
        mode_chip: str | None = None,
    ) -> dict[str, Any]:
        """Wysyła prompt (z opcjonalną pigułką trybu) przez Playwright do NLM i zwraca odpowiedź z cytowaniami."""
        clean_prompt = str(prompt or "").strip()
        if not clean_prompt:
            raise ValueError("Wpisz pytanie do wysłania w czacie NotebookLM.")
        prefix = CHAT_MODE_PREFIXES.get(str(mode_chip or "").strip(), "")
        full_prompt = f"{prefix}{clean_prompt}" if prefix else clean_prompt
        nb_url = self._normalize_notebook_url(notebook_url)

        engine = self._nlm_engine()
        profile_dir = engine._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir)
                page = await context.new_page()
                await page.bring_to_front()
                try:
                    await page.goto(nb_url, wait_until="domcontentloaded", timeout=60000)
                    await page.wait_for_timeout(2500)
                    reply_text = await engine._send_chat_and_read_clean_reply(page, full_prompt, wait_sec=75.0)
                    citations: list[dict[str, Any]] = await page.evaluate(
                        """() => {
                            const nodes = Array.from(document.querySelectorAll('.message-content, [data-testid*="response"], article'));
                            if (!nodes.length) return [];
                            const last = nodes[nodes.length - 1];
                            return Array.from(last.querySelectorAll('button.citation-marker, [class*="citation"]'))
                                .slice(0, 12)
                                .map((el, idx) => ({
                                    num: idx + 1,
                                    label: (el.getAttribute('aria-label') || el.textContent || `[${idx + 1}]`).trim(),
                                    snippet: (el.getAttribute('title') || el.getAttribute('aria-label') || '').trim(),
                                }));
                        }"""
                    )
                finally:
                    await context.close()

        state = self.load_cache(nb_url)
        sources = state.get("sources", [])
        for idx, cite in enumerate(citations):
            if isinstance(cite, dict) and sources:
                matched = sources[idx % len(sources)]
                cite["source_id"] = matched.get("id", "")
                cite["source_title"] = matched.get("title", "")

        now_ts = datetime.now().strftime("%H:%M")
        state.setdefault("chat_history", []).extend(
            [
                {"role": "user", "text": clean_prompt, "mode_chip": mode_chip or "", "citations": [], "timestamp": now_ts},
                {
                    "role": "assistant",
                    "text": reply_text or "NotebookLM nie zwrócił odpowiedzi tekstowej.",
                    "citations": citations,
                    "timestamp": now_ts,
                },
            ]
        )
        return self.save_cache(state)

    def get_suggested_report_templates(self, notebook_url: str) -> list[dict[str, str]]:
        """Zwraca sugerowane szablony raportów dopasowane do tematu i źródeł notatnika."""
        nb_url = self._normalize_notebook_url(notebook_url)
        state = self.load_cache(nb_url)
        cached_tpls = state.get("suggested_report_templates")
        if isinstance(cached_tpls, list) and cached_tpls:
            return cached_tpls
        nb_title = str(state.get("title") or "Notatnik").strip()
        return [
            {
                "id": "tpl_exec",
                "title": "Executive Overview",
                "description": f"Zwięzłe podsumowanie wykonawcze najważniejszych tez z „{nb_title}”.",
                "prompt": f"Prepare an executive summary of '{nb_title}' focusing on main conclusions and key evidence.",
            },
            {
                "id": "tpl_glossary",
                "title": "Glossary & Core Concepts",
                "description": f"Słownik kluczowych pojęć, definicji i dat dotyczących „{nb_title}”.",
                "prompt": f"Create a structured glossary of key concepts, definitions, and milestones from '{nb_title}'.",
            },
            {
                "id": "tpl_exam",
                "title": "Exam Prep Sheet",
                "description": "Arkusz powtórkowy przed egzaminem: najczęstsze pułapki, porównania i pewniaki.",
                "prompt": f"Build a high-yield exam prep study sheet for '{nb_title}' highlighting contrasts and common pitfalls.",
            },
            {
                "id": "tpl_critical",
                "title": "Critical Analysis",
                "description": "Analiza argumentów za i przeciw, luk w dowodach oraz kontekstu.",
                "prompt": f"Write a critical analysis examining strengths, weaknesses, and competing viewpoints in '{nb_title}'.",
            },
        ]

    def _build_custom_artifact(
        self,
        state: dict[str, Any],
        artifact_type: str,
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Generuje lokalną ('Wersja własna') strukturę artefaktu na bazie źródeł, opcji i historii czatu."""
        opts = sanitize_studio_options(artifact_type, options)
        nb_title = str(state.get("title") or "Notatnik")
        all_selected = [s for s in state.get("sources", []) if s.get("selected", True)]
        chosen_ids = set(opts.get("selected_sources") or [])
        sources = [s for s in all_selected if not chosen_ids or s.get("id") in chosen_ids or s.get("title") in chosen_ids]
        if not sources:
            sources = all_selected

        chat_msgs = [m for m in state.get("chat_history", []) if m.get("role") == "assistant"]
        context_lines: list[str] = []
        if opts.get("focus_prompt"):
            context_lines.append(f"Fokus: {opts['focus_prompt']}.")
        for s in sources:
            title_s = str(s.get("title") or "").strip()
            snip = str(s.get("snippet") or "").strip()
            context_lines.append(f"{title_s}: {snip}" if snip else title_s)
        for m in chat_msgs[-4:]:
            context_lines.append(str(m.get("text") or "").strip())
        combined = " ".join(context_lines).strip() or f"Kluczowe zagadnienia z notatnika {nb_title}."
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", combined) if len(s.strip()) > 10]
        if not sentences:
            sentences = [
                f"Główny temat: {nb_title}.",
                "Zebrane źródła prezentują kluczowe zjawiska, definicje oraz wnioski praktyczne.",
                "Materiał nadaje się do powtórek interwałowych oraz dalszego opracowania.",
            ]

        meta = next((a for a in STUDIO_ARTIFACT_TYPES if a["id"] == artifact_type), None)
        label = meta["label"] if meta else artifact_type
        art_id = f"custom_{artifact_type}_{uuid.uuid4().hex[:6]}"
        payload: dict[str, Any] = {}

        if artifact_type == "audio_overview":
            payload = {
                "format": opts.get("format", "Deep Dive"),
                "language": opts.get("language", "polski"),
                "length": opts.get("length"),
                "script": "\n\n".join(f"Prowadzący: {s}" for s in sentences[:6]),
                "segments": [{"speaker": "Lektor A" if i % 2 == 0 else "Lektor B", "text": s} for i, s in enumerate(sentences[:6])],
            }
        elif artifact_type == "video_overview":
            payload = {
                "format": opts.get("format", "Explainer"),
                "visual_style": opts.get("visual_style"),
                "language": opts.get("language", "polski"),
                "summary": " ".join(sentences[:3]),
                "scenes": [
                    {"title": f"Scena {i + 1}", "narration": s, "visual_cue": f"Styl {opts.get('visual_style') or 'Cinematic'} · Plansza #{i + 1}"}
                    for i, s in enumerate(sentences[:5])
                ],
            }
        elif artifact_type == "slide_deck":
            n_slides = 4 if opts.get("length") == "Short" else 6
            payload = {
                "format": opts.get("format", "Detailed Deck"),
                "slides": [
                    {
                        "index": i + 1,
                        "title": f"Slajd {i + 1}: {s[:42]}...",
                        "subtitle_text": s,
                        "tts_text": s,
                        "bullets": [s],
                    }
                    for i, s in enumerate([sentences[idx % len(sentences)] for idx in range(n_slides)])
                ]
            }
        elif artifact_type == "quiz":
            q_count_map = {"Fewer": 3, "Standard": 5, "More": 8}
            q_count = q_count_map.get(str(opts.get("num_questions") or "Standard"), 5)
            q_types = opts.get("question_types") or ["Multiple Choice"]
            payload = {
                "difficulty": opts.get("difficulty", "Medium"),
                "include_images": opts.get("include_images", "Include"),
                "question_types": q_types,
                "questions": [
                    {
                        "id": f"q{i + 1}",
                        "type": q_types[i % len(q_types)],
                        "question": f"[{opts.get('difficulty', 'Medium')}] Które stwierdzenie najlepiej oddaje wniosek #{i + 1} z notatnika „{nb_title}”?",
                        "options": [sentences[i % len(sentences)][:110], "Informacja niezgodna ze źródłami", "Brak związku z tematem"],
                        "correctIndex": 0,
                        "explanation": sentences[i % len(sentences)],
                    }
                    for i in range(q_count)
                ],
            }
        elif artifact_type == "flashcards":
            f_count = 4 if opts.get("length") == "Short" else (10 if opts.get("length") == "Long" else 6)
            payload = {
                "cards": [
                    {"front": f"Zagadnienie #{i + 1} ({nb_title})", "back": sentences[i % len(sentences)]}
                    for i in range(f_count)
                ]
            }
        elif artifact_type == "timeline":
            payload = {
                "events": [
                    {
                        "date": f"Etap {i + 1}",
                        "date_or_stage": f"Etap {i + 1}",
                        "title": s[:52] + ("..." if len(s) > 52 else ""),
                        "summary": s,
                        "description": s,
                        "tag": (sources[i % len(sources)].get("title", "Źródło")[:24] if sources else "Chronologia"),
                    }
                    for i, s in enumerate(sentences[:6])
                ]
            }
        elif artifact_type == "cause_effect":
            payload = {
                "chains": [
                    {
                        "cause": sentences[i % len(sentences)],
                        "event": f"Zjawisko kluczowe #{i + 1} ({nb_title})",
                        "effect": sentences[(i + 1) % len(sentences)],
                        "details": f"{sentences[i % len(sentences)]} W rezultacie: {sentences[(i + 1) % len(sentences)]}",
                        "category": (sources[i % len(sources)].get("title", "Analiza")[:24] if sources else "Mechanizm"),
                    }
                    for i in range(min(4, max(2, len(sentences))))
                ]
            }
        elif artifact_type == "infographic":
            payload = {
                "headline": nb_title,
                "stats": [
                    {"label": "Źródła", "value": str(len(sources) or 1), "detail": "Wybrane materiały"},
                    {"label": "Kluczowe tezy", "value": str(len(sentences[:5])), "detail": "Wyodrębnione punkty"},
                ],
                "takeaways": sentences[:5],
            }
        elif artifact_type == "mind_map":
            branch_palette = ["amber", "emerald", "violet", "cyan"]
            branch_icons = ["📌", "📘", "⚡", "🔍"]
            children = []
            for i, s in enumerate(sentences[:4]):
                children.append(
                    {
                        "id": f"n_{i + 1}",
                        "label": s[:40] + ("..." if len(s) > 40 else ""),
                        "icon": branch_icons[i % len(branch_icons)],
                        "color": branch_palette[i % len(branch_palette)],
                        "status": "new",
                        "summary": s,
                        "custom": True,
                        "children": [
                            {
                                "id": f"n_{i + 1}_1",
                                "label": f"Kontekst i przykłady #{i + 1}",
                                "icon": "✨",
                                "color": branch_palette[i % len(branch_palette)],
                                "status": "new",
                                "summary": f"Rozwinięcie zagadnienia na podstawie źródeł: {s}",
                                "custom": True,
                                "children": [],
                            }
                        ],
                    }
                )
            root_tree = {
                "id": "root",
                "label": nb_title,
                "icon": "🧠",
                "color": "amber",
                "status": "new",
                "summary": " ".join(sentences[:2]),
                "children": children,
            }
            state["mind_map"] = root_tree
            payload = {"node_count": len(flatten_mind_map_nodes(root_tree))}
        else:
            tpl_name = opts.get("template") or "Raport"
            rfmt = opts.get("report_format") or "Document"
            payload = {
                "report_format": rfmt,
                "template": tpl_name,
                "markdown": f"# {tpl_name}: {nb_title} ({rfmt})\n\n" + "\n".join(f"- {s}" for s in sentences[:8]),
                "sections": [{"heading": f"{tpl_name} — {nb_title}", "bullets": sentences[:8]}],
            }

        artifact = {
            "id": art_id,
            "title": f"{label} — {nb_title[:40]}",
            "meta": f"{len(sources)} sources · własny",
            "artifact_type": artifact_type,
            "source_origin": "Własny",
            "status": "Gotowy",
            "created_at": datetime.now().strftime("%H:%M"),
            "options": opts,
            "payload": payload,
        }
        state.setdefault("artifacts", []).insert(0, artifact)
        return artifact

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
        except Exception:
            actual_audio = None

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
                except Exception:
                    art["media_url"] = f"/api/notebook-manager/media/{actual_audio.name}"
            else:
                art["media_url"] = f"/api/notebook-manager/media/{actual_audio.name}"

        art["payload"] = payload
        return self.save_cache(state)

    def start_studio_generation(
        self,
        notebook_url: str,
        artifact_type: str,
        mode: str = "notebooklm",
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Uruchamia generowanie artefaktu Studio w trybie `notebooklm` lub `custom` ('Wersja własna')."""
        valid_ids = {a["id"] for a in STUDIO_ARTIFACT_TYPES}
        if artifact_type not in valid_ids:
            raise ValueError(f"Nieznany typ artefaktu Studio: {artifact_type}")
        nb_url = self._normalize_notebook_url(notebook_url)
        clean_mode = "custom" if (mode == "custom" or artifact_type in ("timeline", "cause_effect")) else "notebooklm"
        clean_opts = sanitize_studio_options(artifact_type, options)

        task_id = f"nlm_studio_{uuid.uuid4().hex[:8]}"
        if clean_mode == "custom":
            state = self.load_cache(nb_url)
            art = self._build_custom_artifact(state, artifact_type, options=clean_opts)
            self.save_cache(state)
            task_info = {
                "task_id": task_id,
                "notebook_url": nb_url,
                "artifact_type": artifact_type,
                "mode": "custom",
                "options": clean_opts,
                "status": "completed",
                "progress": 100,
                "message": f"Wygenerowano lokalną wersję własną: {art['title']}",
                "state": state,
            }
            self._studio_tasks[task_id] = task_info
            return dict(task_info)

        task_info = {
            "task_id": task_id,
            "notebook_url": nb_url,
            "artifact_type": artifact_type,
            "mode": "notebooklm",
            "options": clean_opts,
            "status": "running",
            "progress": 10,
            "message": f"Uruchamianie generatora {artifact_type} w NotebookLM...",
            "state": None,
        }
        self._studio_tasks[task_id] = task_info
        asyncio.create_task(self._run_studio_generation(task_id, nb_url, artifact_type, options=clean_opts))
        return dict(task_info)

    def get_studio_task(self, task_id: str) -> dict[str, Any]:
        """Zwraca status zadania generowania artefaktu Studio."""
        if task_id not in self._studio_tasks:
            raise KeyError(f"Nie znaleziono zadania Studio '{task_id}'.")
        return dict(self._studio_tasks[task_id])

    async def _click_dialog_option(self, page: Any, text_value: str | None) -> bool:
        """Klika opcję/pigułkę/przycisk o podanej etykiecie wewnątrz otwartego modalu Studio NLM."""
        val = str(text_value or "").strip()
        if not val:
            return False
        dlg = page.locator('mat-dialog-container, [role="dialog"]').last
        if await dlg.count() == 0:
            return False
        pat = re.compile(rf"^\s*{re.escape(val)}\s*$", re.I)
        for loc in (
            dlg.get_by_role("button", name=pat).first,
            dlg.get_by_role("radio", name=pat).first,
            dlg.get_by_role("option", name=pat).first,
            dlg.locator(f'button:has-text("{val}"), [role="button"]:has-text("{val}"), mat-chip:has-text("{val}"), label:has-text("{val}")').first,
        ):
            try:
                if await loc.count() > 0 and await loc.is_visible():
                    await loc.click()
                    await page.wait_for_timeout(250)
                    return True
            except Exception:
                continue
        return False

    @staticmethod
    async def _get_or_open_notebook_page(context: Any, nb_url: str) -> Any:
        """Zwraca istniejącą kartę Playwright z tym samym notatnikiem (bez przeładowywania), albo otwiera nową."""
        nb_id = notebook_id_from_url(nb_url)
        for existing in list(getattr(context, "pages", []) or []):
            try:
                cur_url = str(existing.url or "")
                if nb_id and nb_id in cur_url:
                    await existing.bring_to_front()
                    return existing
            except Exception:
                continue
        page = await context.new_page()
        await page.bring_to_front()
        await page.goto(nb_url, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(2500)
        return page

    async def _apply_studio_dialog_options(self, page: Any, artifact_type: str, clean_opts: dict[str, Any]) -> bool:
        """Wypełnia otwarte okno konfiguracji Studio w NotebookLM i niezawodnie klika `Generate now` (ZERO czatu i ZERO Escape)."""
        dlg = page.locator('[role="dialog"], mat-dialog-container, .cdk-overlay-pane:has(button)').last
        if await dlg.count() == 0 or not await dlg.is_visible():
            return False

        # 1. Wybór formatu / szablonu / poziomu trudności / długości / stylu
        for key in ("format", "report_format", "template", "visual_style", "num_questions", "difficulty", "include_images", "length"):
            val = clean_opts.get(key)
            if val:
                await self._click_dialog_option(page, str(val))

        for qt in clean_opts.get("question_types") or []:
            await self._click_dialog_option(page, str(qt))

        # 2. Język (bez zamykania modala)
        lang = str(clean_opts.get("language") or "").strip()
        if lang:
            lang_sel = dlg.locator('mat-select, select, [role="combobox"]').first
            try:
                if await lang_sel.count() > 0 and await lang_sel.is_visible():
                    await lang_sel.click()
                    await page.wait_for_timeout(300)
                    opt = page.locator(f'mat-option:has-text("{lang}"), [role="option"]:has-text("{lang}")').first
                    if await opt.count() > 0 and await opt.is_visible():
                        await opt.click()
                        await page.wait_for_timeout(250)
                    else:
                        backdrop = page.locator('.cdk-overlay-backdrop').last
                        if await backdrop.count() > 0 and await backdrop.is_visible():
                            await backdrop.click()
                            await page.wait_for_timeout(200)
            except Exception:
                pass

        # 3. Pole opisu / tematu (fill + zdarzenia input/change dla Angular, aby odblokować Generate now)
        focus_txt = str(clean_opts.get("focus_prompt") or "").strip()
        if focus_txt:
            dlg_area = dlg.locator("textarea, input[type='text']").last
            try:
                if await dlg_area.count() > 0 and await dlg_area.is_visible():
                    await dlg_area.fill(focus_txt)
                    await dlg_area.evaluate(
                        """(el) => {
                            el.dispatchEvent(new Event('input', { bubbles: true }));
                            el.dispatchEvent(new Event('change', { bubbles: true }));
                        }"""
                    )
                    await page.wait_for_timeout(250)
            except Exception:
                pass

        # 4. 3-poziomowa lokalizacja i niezawodne kliknięcie przycisku Generate now (bez X / Generate later)
        candidates = [
            dlg.get_by_role("button", name=re.compile(r"^(?!.*later).*(Generate now|Generuj teraz|Generate)", re.I)).last,
            dlg.locator("button:has-text('Generate now'), button:has-text('Generuj teraz')").last,
            dlg.locator("mat-dialog-actions button:not([disabled]), [role='dialog'] footer button:not([disabled])").last,
        ]
        for gen_btn in candidates:
            try:
                if await gen_btn.count() == 0:
                    continue
                await gen_btn.wait_for(state="visible", timeout=3000)
                btn_txt = (await gen_btn.inner_text() or "").strip().lower()
                if btn_txt in ("x", "×", "close", "zamknij") or "later" in btn_txt or "później" in btn_txt:
                    continue
                for _ in range(10):
                    if not await gen_btn.is_disabled():
                        break
                    await page.wait_for_timeout(200)
                if await gen_btn.is_disabled():
                    continue
                try:
                    await gen_btn.click(timeout=3000)
                except Exception:
                    try:
                        await gen_btn.dispatch_event("click")
                    except Exception:
                        await gen_btn.evaluate("el => el.click()")
                try:
                    await dlg.wait_for(state="hidden", timeout=8000)
                except Exception:
                    await page.wait_for_timeout(1200)
                return True
            except Exception:
                continue
        return False

    async def _wait_for_studio_artifact_ready(
        self,
        page: Any,
        task: dict[str, Any],
        before_titles: set[str],
        timeout_sec: float = 150.0,
    ) -> str | None:
        """Monitoruje panel Studio w NotebookLM aż pojawi się nowy/gotowy artefakt (bez dotykania czatu)."""
        elapsed = 0.0
        step = 2.5
        while elapsed < timeout_sec:
            status_info = await page.evaluate(
                """() => {
                    const busy = Boolean(document.querySelector('mat-spinner, [role="progressbar"], .loading-spinner, [class*="generating"]'));
                    const titles = [];
                    document.querySelectorAll('[class*="artifact"], [data-testid*="artifact"], .studio-card, .generated-item').forEach((el) => {
                        const clone = el.cloneNode(true);
                        clone.querySelectorAll('mat-icon, .google-symbols, .material-icons, .material-symbols-outlined, svg, button[aria-label*="more" i]').forEach(n => n.remove());
                        const lines = (clone.innerText || clone.textContent || '').split('\\n').map(s => s.trim()).filter(Boolean);
                        if (lines.length) titles.push(lines[0]);
                    });
                    return { busy, titles };
                }"""
            )
            valid_now = [t for t in (status_info.get("titles") or []) if is_valid_artifact_title(t)]
            new_titles = [t for t in valid_now if t not in before_titles]
            if new_titles and not status_info.get("busy"):
                return new_titles[0]
            if elapsed >= 8.0 and not status_info.get("busy") and valid_now:
                return new_titles[0] if new_titles else valid_now[0]

            pct = min(85, 50 + int((elapsed / timeout_sec) * 35))
            task["progress"] = pct
            task["message"] = "Generowanie w Studio NLM..."
            await page.wait_for_timeout(int(step * 1000))
            elapsed += step
        return None

    @staticmethod
    def _build_mind_map_tree_from_coords(items: list[dict[str, Any]], fallback_title: str = "Mind Map") -> dict[str, Any]:
        """Rekonstruuje hierarchię rodzic -> dziecko na podstawie współrzędnych (x, y) z widoku SVG/DOM w NLM."""
        clean_items: list[dict[str, Any]] = []
        seen: set[str] = set()
        for it in items or []:
            lbl = str(it.get("label") or "").strip()
            if not lbl or len(lbl) < 2 or lbl in seen or lbl in {"+", "-", "−", ">", "<"}:
                continue
            seen.add(lbl)
            clean_items.append({"label": lbl, "x": float(it.get("x", 0.0)), "y": float(it.get("y", 0.0))})

        if not clean_items:
            return {
                "id": "root",
                "label": fallback_title,
                "icon": "🧠",
                "color": "amber",
                "status": "new",
                "summary": "",
                "children": [],
            }

        clean_items.sort(key=lambda i: (i["x"], i["y"]))
        columns: list[list[dict[str, Any]]] = []
        for it in clean_items:
            if not columns or abs(it["x"] - columns[-1][0]["x"]) > 75.0:
                columns.append([it])
            else:
                columns[-1].append(it)

        palette = ["amber", "emerald", "violet", "cyan", "rose", "sky"]
        icons = ["📌", "📘", "⚡", "🔍", "🧩", "✨"]
        root_raw = columns[0][0]
        root_node: dict[str, Any] = {
            "id": "root",
            "label": root_raw["label"],
            "icon": "🧠",
            "color": "amber",
            "status": "new",
            "summary": "",
            "_y": root_raw["y"],
            "children": [],
        }

        prev_col_nodes = [root_node]
        node_seq = 0
        for col_idx, col in enumerate(columns[1:], start=1):
            cur_col_nodes: list[dict[str, Any]] = []
            for row_idx, item in enumerate(sorted(col, key=lambda r: r["y"])):
                node_seq += 1
                parent = min(prev_col_nodes, key=lambda p: abs(p.get("_y", 0.0) - item["y"]))
                branch_color = palette[row_idx % len(palette)] if col_idx == 1 else parent.get("color", "cyan")
                new_node: dict[str, Any] = {
                    "id": f"nlm_n_{node_seq}",
                    "label": item["label"],
                    "icon": icons[node_seq % len(icons)],
                    "color": branch_color,
                    "status": "new",
                    "summary": "",
                    "_y": item["y"],
                    "children": [],
                }
                parent.setdefault("children", []).append(new_node)
                cur_col_nodes.append(new_node)
            if cur_col_nodes:
                prev_col_nodes = cur_col_nodes

        for n in flatten_mind_map_nodes(root_node):
            n.pop("_y", None)
        return root_node

    async def _download_or_extract_studio_artifact(
        self,
        page: Any,
        artifact_type: str,
        target_title: str | None,
    ) -> tuple[str | None, dict[str, Any]]:
        """Pobiera plik (.wav/.mp3/.mp4/.pdf/.png) lub strukturę DOM gotowego artefaktu z panelu Studio NLM."""
        media_url: str | None = None
        payload: dict[str, Any] = {}

        cards = page.locator('[class*="artifact"], [data-testid*="artifact"], .studio-card, .generated-item')
        target_card = cards.first
        if target_title:
            named = page.locator(f'[class*="artifact"]:has-text("{target_title}"), .studio-card:has-text("{target_title}")').first
            if await named.count() > 0:
                target_card = named

        # 1. Próba pobrania pliku (Audio, Video, Slide Deck, Infographic) przez menu more_vert -> Download
        if artifact_type in ("audio_overview", "video_overview", "slide_deck", "infographic") and await target_card.count() > 0:
            try:
                more_btn = target_card.locator('button[aria-label*="more" i], button:has-text("more_vert")').last
                if await more_btn.count() > 0 and await more_btn.is_visible():
                    await more_btn.click()
                    await page.wait_for_timeout(350)
                    dl_item = page.locator('[role="menuitem"]:has-text("Download"), [role="menuitem"]:has-text("Pobierz"), button:has-text("Download")').first
                    if await dl_item.count() > 0 and await dl_item.is_visible():
                        async with page.expect_download(timeout=12000) as dl_info:
                            await dl_item.click()
                        download = await dl_info.value
                        ext = Path(download.suggested_filename or "").suffix or (".mp4" if artifact_type == "video_overview" else ".wav")
                        dest = self.media_dir / f"nlm_{artifact_type}_{uuid.uuid4().hex[:6]}{ext}"
                        await download.save_as(str(dest))
                        if artifact_type == "video_overview" and dest.suffix.lower() == ".mp4":
                            try:
                                await asyncio.to_thread(ensure_universal_mp4, dest, dest)
                            except Exception:
                                pass
                        elif artifact_type == "audio_overview":
                            ffmpeg_bin = shutil.which("ffmpeg")
                            if ffmpeg_bin:
                                normalized = dest.with_name(f"{dest.stem}_48k_stereo.wav")
                                try:
                                    await asyncio.to_thread(subprocess.run, [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error", "-i", str(dest), "-vn", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(normalized)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60)
                                    dest.unlink(missing_ok=True)
                                    dest = normalized
                                except Exception:
                                    normalized.unlink(missing_ok=True)
                        media_url = f"/api/notebook-manager/media/{dest.name}"
                        return media_url, payload
                    backdrop = page.locator('.cdk-overlay-backdrop').last
                    if await backdrop.count() > 0 and await backdrop.is_visible():
                        await backdrop.click()
            except Exception:
                pass

        # 2. Otwórz kartę artefaktu w NLM i odczytaj jego strukturę DOM (Report, Quiz, Flashcards, Mind Map)
        if await target_card.count() > 0:
            try:
                await target_card.click()
                await page.wait_for_timeout(1500)

                if artifact_type == "mind_map":
                    # Rozwiń wszystkie zwinięte gałęzie drzewa Mind Map w NLM (do 6 przejść bez ucinania)
                    for _ in range(6):
                        clicked_any = await page.evaluate(
                            """() => {
                                const viewer = document.querySelector('mat-dialog-container, [role="dialog"], .artifact-viewer, .studio-viewer, mind-map') || document.body;
                                let cnt = 0;
                                viewer.querySelectorAll('button[aria-label*="expand" i], button[aria-label*="rozwiń" i], button, [role="button"], svg g').forEach((el) => {
                                    const txt = (el.textContent || '').trim();
                                    const aria = (el.getAttribute('aria-label') || '').toLowerCase();
                                    if (txt === '+' || txt === '>' || aria.includes('expand') || aria.includes('rozwiń')) {
                                        try { el.click(); cnt++; } catch {}
                                    }
                                });
                                return cnt;
                            }"""
                        )
                        if not clicked_any:
                            break
                        await page.wait_for_timeout(550)

                extracted = await page.evaluate(
                    """(artType) => {
                        const viewer = document.querySelector('mat-dialog-container, [role="dialog"], .artifact-viewer, .studio-viewer, mind-map') || document.body;
                        const text = (viewer.innerText || '').trim();
                        if (artType === 'mind_map') {
                            const items = [];
                            viewer.querySelectorAll('svg text, [class*="node-label"], [class*="node"] span, [role="treeitem"]').forEach((el) => {
                                const lbl = (el.textContent || '').replace(/\\s+/g, ' ').trim();
                                if (!lbl || lbl.length < 2) return;
                                const r = el.getBoundingClientRect();
                                items.push({ label: lbl, x: r.left, y: r.top });
                            });
                            return { items: items.slice(0, 160), text: text.slice(0, 12000) };
                        }
                        return { text: text.slice(0, 8000) };
                    }""",
                    artifact_type,
                )
                raw_txt = str((extracted or {}).get("text") or "").strip()
                if artifact_type == "mind_map" and (extracted or {}).get("items"):
                    payload["mind_map_tree"] = self._build_mind_map_tree_from_coords(
                        extracted["items"], fallback_title=target_title or "Mind Map"
                    )
                elif raw_txt:
                    lines = [ln.strip() for ln in raw_txt.splitlines() if len(ln.strip()) > 3]
                    if artifact_type == "report":
                        payload = {"markdown": raw_txt, "sections": [{"heading": target_title or "Raport NotebookLM", "bullets": lines[:12]}]}
                    elif artifact_type == "flashcards":
                        payload = {"cards": [{"front": lines[i], "back": lines[i + 1] if i + 1 < len(lines) else lines[i]} for i in range(0, min(len(lines), 12), 2)]}
                    elif artifact_type == "quiz":
                        payload = {
                            "questions": [
                                {"id": f"nq_{i+1}", "type": "abc", "question": lines[i], "options": lines[i+1:i+4] or ["Opcja A", "Opcja B"], "correctIndex": 0, "explanation": ""}
                                for i in range(0, min(len(lines), 12), 4)
                            ]
                        }
                    else:
                        payload = {"markdown": raw_txt}
                close_btn = page.locator('mat-dialog-container button[aria-label*="close" i], [role="dialog"] button[aria-label*="close" i]').first
                if await close_btn.count() > 0 and await close_btn.is_visible():
                    await close_btn.click()
            except Exception:
                pass

        return media_url, payload

    async def _run_studio_generation(
        self,
        task_id: str,
        nb_url: str,
        artifact_type: str,
        options: dict[str, Any] | None = None,
    ) -> None:
        """Klika kafelek Studio w NotebookLM, wypełnia dialog, czeka na ukończenie i pobiera artefakt (ZERO czatu)."""
        task = self._studio_tasks[task_id]
        clean_opts = sanitize_studio_options(artifact_type, options)
        meta = next((a for a in STUDIO_ARTIFACT_TYPES if a["id"] == artifact_type), None)
        selector_pattern = meta["nlm_selector_text"] if meta else artifact_type
        engine = self._nlm_engine()
        profile_dir = engine._profile_dir_path()
        try:
            async with CHROME_PROFILE_LOCK:
                async with async_playwright() as p:
                    context = await launch_visible_chrome(p, profile_dir)
                    try:
                        page = await self._get_or_open_notebook_page(context, nb_url)
                        await engine._expand_studio_panel_if_collapsed(page)
                        await close_open_dropdowns(page)

                        before_state = await self._scrape_notebook_workspace(page, nb_url)
                        before_titles = {a.get("title", "") for a in before_state.get("artifacts", [])}

                        task["progress"] = 30
                        task["message"] = f"Klikanie kafelka '{meta['label'] if meta else artifact_type}' w Studio NLM..."

                        pattern = re.compile(selector_pattern, re.I)
                        tile = page.get_by_role("button", name=pattern).first
                        if await tile.count() == 0:
                            tile = page.locator(f'button:has-text("{selector_pattern.split("|")[0]}")').first

                        # Jeśli przy kafelku jest ikona ołówka (Customize), kliknij ją w pierwszej kolejności
                        if await tile.count() > 0 and await tile.is_visible():
                            edit_btn = tile.locator('button[aria-label*="Customize" i], button[aria-label*="Dostosuj" i], button[aria-label*="edit" i]').first
                            if await edit_btn.count() > 0 and await edit_btn.is_visible():
                                await edit_btn.click()
                            else:
                                await tile.click()
                            await page.wait_for_timeout(1500)

                        # Wypełnij okno konfiguracji Studio NLM i kliknij Generate now (bez uciekania w czat)
                        dlg_open = await page.locator('[role="dialog"], mat-dialog-container').count() > 0
                        clicked_gen = await self._apply_studio_dialog_options(page, artifact_type, clean_opts)
                        if dlg_open and not clicked_gen:
                            raise RuntimeError(
                                f"Nie udało się kliknąć przycisku 'Generate now' w oknie {meta['label'] if meta else artifact_type} w Studio NotebookLM."
                            )

                        task["progress"] = 50
                        task["message"] = "Generowanie w Studio NLM..."
                        ready_title = await self._wait_for_studio_artifact_ready(page, task, before_titles, timeout_sec=150.0)

                        task["progress"] = 90
                        task["message"] = "Pobieranie gotowego artefaktu ze Studio NLM..."
                        media_url, extracted_payload = await self._download_or_extract_studio_artifact(page, artifact_type, ready_title)

                        state = await self._scrape_notebook_workspace(page, nb_url)
                        if artifact_type == "mind_map" and extracted_payload.get("mind_map_tree"):
                            state["mind_map"] = extracted_payload.pop("mind_map_tree")

                        existing_nlm = next(
                            (
                                a for a in state.get("artifacts", [])
                                if (ready_title and a.get("title") == ready_title)
                                or (a.get("artifact_type") == artifact_type and a.get("source_origin") == "NotebookLM")
                            ),
                            None,
                        )
                        if existing_nlm:
                            if media_url:
                                existing_nlm["media_url"] = media_url
                            if extracted_payload:
                                existing_nlm["payload"] = extracted_payload
                            existing_nlm["status"] = "Gotowy"
                            existing_nlm["options"] = clean_opts
                        else:
                            state.setdefault("artifacts", []).insert(
                                0,
                                {
                                    "id": f"nlm_{artifact_type}_{uuid.uuid4().hex[:6]}",
                                    "title": ready_title or (meta["label"] if meta else artifact_type),
                                    "meta": f"{clean_opts.get('language', 'polski')}",
                                    "artifact_type": artifact_type,
                                    "source_origin": "NotebookLM",
                                    "status": "Gotowy",
                                    "created_at": datetime.now().strftime("%H:%M"),
                                    "media_url": media_url,
                                    "options": clean_opts,
                                    "payload": extracted_payload,
                                },
                            )
                        self.save_cache(state)
                    finally:
                        await context.close()

            task["status"] = "completed"
            task["progress"] = 100
            task["message"] = f"Ukończono i pobrano ze Studio NLM: {meta['label'] if meta else artifact_type}"
            task["state"] = self.load_cache(nb_url)
        except Exception as exc:
            task["status"] = "failed"
            task["progress"] = 0
            task["message"] = f"Błąd Studio ({artifact_type}): {exc}"

    async def fetch_mind_map_and_enrich(self, notebook_url: str, force_enrich: bool = True) -> dict[str, Any]:
        """Wzbogaca istniejącą mapę myśli o 2-3 zdaniowe opisy TapNote (NIE generuje mapy przez czat)."""
        nb_url = self._normalize_notebook_url(notebook_url)
        cached = self.load_cache(nb_url)
        tree = cached.get("mind_map")
        if not tree:
            raise ValueError("Brak zapisanej Mapy Myśli w tym notatniku. Najpierw wygeneruj Mind Map w panelu Studio.")
        if not force_enrich:
            return cached

        engine = self._nlm_engine()
        profile_dir = engine._profile_dir_path()
        async with CHROME_PROFILE_LOCK:
            async with async_playwright() as p:
                context = await launch_visible_chrome(p, profile_dir)
                try:
                    page = await self._get_or_open_notebook_page(context, nb_url)
                    nodes = flatten_mind_map_nodes(tree)
                    node_list_text = "\n".join(f"- {n.get('id')}: {n.get('label')}" for n in nodes[:24])
                    tapnote_prompt = (
                        "Dla każdego poniższego węzła mapy myśli wygeneruj zwięzłe, 2-3 zdaniowe wyjaśnienie po polsku "
                        "oparte WYŁĄCZNIE na źródłach z notatnika (styl TapNote). Zwróć wyłącznie czysty JSON: "
                        '{"nodes":[{"id":"...","label":"...","summary":"2-3 zdania."}]}\n\nLista węzłów:\n'
                        + node_list_text
                    )
                    raw_tap = await engine._send_chat_and_read_clean_reply(page, tapnote_prompt, wait_sec=75.0)
                    tree = apply_tapnote_summaries_to_tree(tree, raw_tap)
                    cached["mind_map"] = tree
                    return self.save_cache(cached)
                finally:
                    await context.close()

    def _mark_mindmap_remixed(self, state: dict[str, Any]) -> None:
        for art in state.get("artifacts", []):
            if art.get("artifact_type") == "mind_map" and art.get("source_origin") == "NotebookLM":
                art["source_origin"] = "Przerobiony z NLM"

    def add_mind_map_node(
        self,
        notebook_url: str,
        parent_id: str,
        label: str,
        icon: str = "💡",
        summary: str = "",
        color: str = "cyan",
    ) -> dict[str, Any]:
        """Dodaje własny kafelek / gałąź do mapy myśli TapNote."""
        clean_label = str(label or "").strip()
        if not clean_label:
            raise ValueError("Podaj tytuł nowego kafelka.")
        state = self.load_cache(notebook_url)
        if not state.get("mind_map"):
            state["mind_map"] = {
                "id": "root",
                "label": state.get("title") or "Mapa myśli",
                "icon": "🧠",
                "color": "amber",
                "status": "new",
                "summary": "Główny węzeł mapy myśli notatnika.",
                "children": [],
            }

        new_node = {
            "id": f"node_{uuid.uuid4().hex[:6]}",
            "label": clean_label,
            "icon": str(icon or "💡").strip() or "💡",
            "color": str(color or "cyan").strip() or "cyan",
            "status": "new",
            "summary": str(summary or "").strip() or f"Własny kafelek dotyczący zagadnienia: {clean_label}.",
            "custom": True,
            "children": [],
        }

        root = state["mind_map"]
        target_parent = next((n for n in flatten_mind_map_nodes(root) if n.get("id") == parent_id), root)
        target_parent.setdefault("children", []).append(new_node)
        self._mark_mindmap_remixed(state)
        return self.save_cache(state)

    def update_mind_map_node(
        self,
        notebook_url: str,
        node_id: str,
        label: str | None = None,
        icon: str | None = None,
        summary: str | None = None,
        status: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        """Edytuje tytuł, ikonę, opis, kolor lub status nauki (`new`/`mastered`/`review`/`hard`) wybranego kafelka."""
        state = self.load_cache(notebook_url)
        root = state.get("mind_map")
        if not root:
            raise ValueError("Brak aktywnej mapy myśli.")
        target = next((n for n in flatten_mind_map_nodes(root) if n.get("id") == node_id), None)
        if not target:
            raise KeyError(f"Nie znaleziono węzła '{node_id}'.")

        if label is not None and str(label).strip():
            target["label"] = str(label).strip()
        if icon is not None and str(icon).strip():
            target["icon"] = str(icon).strip()
        if summary is not None:
            target["summary"] = str(summary).strip()
        if status in ("new", "mastered", "review", "hard"):
            target["status"] = status
        if color is not None and str(color).strip():
            target["color"] = str(color).strip()

        self._mark_mindmap_remixed(state)
        return self.save_cache(state)

    def delete_mind_map_node(self, notebook_url: str, node_id: str) -> dict[str, Any]:
        """Usuwa wskazany kafelek (poza węzłem głównym `root`) z mapy myśli."""
        if node_id == "root":
            raise ValueError("Nie można usunąć głównego węzła mapy myśli.")
        state = self.load_cache(notebook_url)
        root = state.get("mind_map")
        if not root:
            raise ValueError("Brak aktywnej mapy myśli.")

        def _prune(node: dict[str, Any]) -> bool:
            children = node.get("children") or []
            before = len(children)
            node["children"] = [c for c in children if c.get("id") != node_id]
            if len(node["children"]) < before:
                return True
            return any(_prune(c) for c in node["children"])

        if not _prune(root):
            raise KeyError(f"Nie znaleziono węzła '{node_id}'.")
        self._mark_mindmap_remixed(state)
        return self.save_cache(state)

    async def branch_to_flashcards_or_quiz(self, notebook_url: str, node_label: str, mode: str = "flashcards") -> dict[str, Any]:
        """Zamienia wybraną gałąź mapy myśli na zestaw fiszek lub mini-quiz w czacie NLM."""
        clean_label = str(node_label or "").strip()
        if not clean_label:
            raise ValueError("Wybierz węzeł mapy myśli.")
        if mode == "quiz":
            prompt = (
                f"Na podstawie źródeł przygotuj krótki quiz (4 pytania wielokrotnego wyboru A/B/C z zaznaczoną "
                f"poprawną odpowiedzią i krótkim uzasadnieniem) dotyczący wyłącznie zagadnienia: „{clean_label}”."
            )
        else:
            prompt = (
                f"Na podstawie źródeł przygotuj 5 konkretnych fiszek (Pytanie -> Odpowiedź) "
                f"dotyczących wyłącznie gałęzi: „{clean_label}”."
            )
        return await self.send_chat_message(notebook_url, prompt)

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

    def sync_weak_points_to_mind_map(
        self,
        notebook_url: str,
        mistakes: list[dict[str, Any]],
        mistake_counts: dict[str, int] | None = None,
    ) -> dict[str, Any]:
        """Auto-Sync słabych punktów z Desk Dash do węzłów Mapy Myśli v2 (`review` lub `hard`)."""
        state = self.load_cache(notebook_url)
        root = state.get("mind_map")
        if not root or not mistakes:
            return {"synced_count": 0, "updated_nodes": [], "message": ""}

        all_nodes = flatten_mind_map_nodes(root)
        candidates = [n for n in all_nodes if n.get("id") != "root"] or all_nodes
        if not candidates:
            return {"synced_count": 0, "updated_nodes": [], "message": ""}

        counts = mistake_counts or {}
        updated_map: dict[str, dict[str, Any]] = {}

        for m in mistakes:
            if not isinstance(m, dict):
                continue
            q_text = str(m.get("question") or "").strip()
            exp_text = str(m.get("explanation") or "").strip()
            concept_text = str(m.get("concept") or "").strip()
            combined = f"{concept_text} {q_text} {exp_text}".lower()
            tokens = {
                tok
                for tok in re.findall(r"[^\W\d_]{4,}", combined, flags=re.UNICODE)
            }

            best_node: dict[str, Any] | None = None
            best_score = -1
            for node in candidates:
                lbl = str(node.get("label") or "").strip().lower()
                summ = str(node.get("summary") or "").strip().lower()
                score = 0
                if lbl and lbl in combined:
                    score += 10
                node_tokens = {
                    tok
                    for tok in re.findall(r"[^\W\d_]{4,}", f"{lbl} {summ}", flags=re.UNICODE)
                }
                score += len(tokens & node_tokens)
                if score > best_score:
                    best_score = score
                    best_node = node

            if best_node is None and q_text:
                best_node = candidates[0]
            if best_node is None:
                continue

            q_key = str(m.get("id") or "").strip() or re.sub(r"\s+", " ", q_text.lower())[:120]
            repeat_count = int(counts.get(q_key, 1))
            cur_status = str(best_node.get("status") or "new")
            new_status = "hard" if (repeat_count >= 2 or cur_status in ("review", "hard")) else "review"
            best_node["status"] = new_status
            updated_map[str(best_node.get("id"))] = {
                "id": best_node.get("id"),
                "label": best_node.get("label"),
                "status": new_status,
            }

        if not updated_map:
            return {"synced_count": 0, "updated_nodes": [], "message": ""}

        self._mark_mindmap_remixed(state)
        self.save_cache(state)
        updated_list = list(updated_map.values())
        return {
            "synced_count": len(updated_list),
            "updated_nodes": updated_list,
            "message": f"Zsynchronizowano {len(updated_list)} słabych punktów z Mapą Myśli",
        }

    def send_artifact_to_desk_dash(
        self,
        notebook_url: str,
        artifact_id: str,
        desk_dash_service: Any,
        only_question_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        """1-Click Pipeline: konwertuje artefakt `quiz` (lub tylko Bank Błędów) albo `flashcards` na zestaw JSON w Desk Dash."""
        state = self.load_cache(notebook_url)
        art = next((a for a in state.get("artifacts", []) if a.get("id") == artifact_id), None)
        if not art:
            raise KeyError(f"Nie znaleziono artefaktu '{artifact_id}'.")
        payload = art.get("payload") or {}
        questions: list[dict[str, Any]] = []
        filter_ids = {str(qid) for qid in (only_question_ids or []) if str(qid).strip()}

        if art.get("artifact_type") == "quiz" and isinstance(payload.get("questions"), list):
            for idx, q in enumerate(payload["questions"], start=1):
                qid = str(q.get("id") or f"q{idx}")
                if filter_ids and qid not in filter_ids:
                    continue
                opts = [str(o) for o in (q.get("options") or []) if str(o).strip()]
                if len(opts) >= 2:
                    questions.append(
                        {
                            "id": qid,
                            "type": "tf" if len(opts) == 2 else "abc",
                            "question": str(q.get("question") or f"Pytanie {idx}"),
                            "options": opts[:4],
                            "correctIndex": int(q.get("correctIndex", 0)) if 0 <= int(q.get("correctIndex", 0)) < len(opts) else 0,
                            "explanation": str(q.get("explanation") or ""),
                        }
                    )
        elif art.get("artifact_type") == "flashcards" and isinstance(payload.get("cards"), list):
            cards = payload["cards"]
            for idx, c in enumerate(cards, start=1):
                qid = f"fc_{idx}"
                if filter_ids and qid not in filter_ids:
                    continue
                back = str(c.get("back") or "").strip()
                front = str(c.get("front") or f"Fiszka {idx}").strip()
                other_backs = [str(o.get("back") or "").strip() for j, o in enumerate(cards) if j != idx - 1 and str(o.get("back") or "").strip()]
                distractor1 = other_backs[0][:110] if other_backs else "Brak powiązania w źródłach"
                distractor2 = other_backs[1][:110] if len(other_backs) > 1 else "Inne zagadnienie z materiału"
                questions.append(
                    {
                        "id": qid,
                        "type": "abc",
                        "question": front,
                        "options": [back[:110], distractor1, distractor2],
                        "correctIndex": 0,
                        "explanation": back,
                    }
                )

        if not questions:
            questions.append(
                {
                    "id": "q1",
                    "type": "abc",
                    "question": f"Co zawiera artefakt „{art.get('title')}”?",
                    "options": ["Kluczowe pojęcia ze źródeł", "Brak danych", "Wyłącznie metainformacje"],
                    "correctIndex": 0,
                    "explanation": "Wyeksportowano z Notebook Managera w Learning OS.",
                }
            )

        suffix = " (Bank Błędów)" if filter_ids else ""
        deck_title = f"{art.get('title') or 'Zestaw z NotebookLM'}{suffix}"
        deck = {
            "schemaVersion": 1,
            "id": f"nlm-{re.sub(r'[^a-z0-9]+', '-', deck_title.lower()).strip('-')[:40]}",
            "title": deck_title,
            "subject": str(state.get("title") or "Notebook Manager"),
            "notebook_url": notebook_url,
            "notebook_id": str(state.get("notebook_id") or notebook_url),
            "artifact_id": artifact_id,
            "questions": questions,
        }
        saved = desk_dash_service.save_deck(deck)
        return {"deck": saved["deck"], "message": f"Wysłano zestaw „{deck['title']}” do Desk Dash."}

    def prepare_artifact_for_video_factory(self, notebook_url: str, artifact_id: str) -> dict[str, Any]:
        """1-Click Pipeline: przygotowuje wsad z `slide_deck`, `audio_overview` lub `video_overview` dla AI Video Factory."""
        state = self.load_cache(notebook_url)
        art = next((a for a in state.get("artifacts", []) if a.get("id") == artifact_id), None)
        if not art:
            raise KeyError(f"Nie znaleziono artefaktu '{artifact_id}'.")
        payload = art.get("payload") or {}
        nb_title = str(state.get("title") or art.get("title") or "Temat z NotebookLM")

        brief_parts: list[str] = []
        if isinstance(payload.get("slides"), list):
            for s in payload["slides"]:
                if s.get("selected", True) is False:
                    continue
                brief_parts.append(f"- {s.get('title', 'Slajd')}: {s.get('subtitle_text', '')}")
        elif isinstance(payload.get("scenes"), list):
            for sc in payload["scenes"]:
                brief_parts.append(f"- {sc.get('title', 'Scena')}: {sc.get('narration', '')}")
        elif payload.get("script"):
            brief_parts.append(str(payload["script"]))
        elif payload.get("summary"):
            brief_parts.append(str(payload["summary"]))

        media_url = str(art.get("media_url") or "")
        local_video_path = str((self.media_dir / Path(media_url).name).resolve()) if media_url else ""

        selected_slides = [s for s in payload.get("slides", []) if isinstance(s, dict) and s.get("selected", True)] if isinstance(payload.get("slides"), list) else []
        transition_config = payload.get("transitions") or {"enabled": True, "default_type": "cross_dissolve", "duration": 0.4, "pairs": {}}
        old_pairs = transition_config.get("pairs") if isinstance(transition_config.get("pairs"), dict) else {}
        remapped_pairs: dict[str, Any] = {}
        for out_idx in range(max(0, len(selected_slides) - 1)):
            source_idx = max(0, int(selected_slides[out_idx].get("index", out_idx + 1)) - 1)
            pair = old_pairs.get(str(source_idx), old_pairs.get(source_idx))
            if pair:
                remapped_pairs[str(out_idx)] = pair
        transition_config = {**transition_config, "pairs": remapped_pairs}
        if isinstance(payload.get("slides"), list) and not selected_slides:
            raise ValueError("Zaznacz co najmniej jeden slajd przed wysłaniem do AI Video Factory.")

        return {
            "topic": nb_title,
            "notebook_url": state.get("notebook_url", notebook_url),
            "brief": "\n".join(brief_parts).strip() or f"Opracowanie materiału: {nb_title}",
            "title": str(art.get("title") or nb_title),
            "media_url": media_url,
            "local_video_path": local_video_path,
            "slides": selected_slides,
            "transitions": transition_config,
        }

    def add_flashcard_from_selection(
        self,
        notebook_url: str,
        selection_text: str,
        front: str | None = None,
        back: str | None = None,
    ) -> dict[str, Any]:
        """Raport v2.0: tworzy gotową fiszkę z zaznaczonego tekstu i dopisuje ją do lokalnej talii notatnika."""
        clean = re.sub(r"\s+", " ", str(selection_text or "")).strip()
        if not clean:
            raise ValueError("Zaznacz fragment tekstu do utworzenia fiszki.")
        state = self.load_cache(notebook_url)
        q_front = str(front or "").strip() or f"Wyjaśnij pojęcie: {clean[:72].rstrip('.,;: ')}..."
        a_back = str(back or "").strip() or clean

        fc_art = next((a for a in state.get("artifacts", []) if a.get("artifact_type") == "flashcards" and a.get("source_origin") == "Własny"), None)
        if not fc_art:
            fc_art = {
                "id": f"custom_flashcards_{uuid.uuid4().hex[:6]}",
                "title": f"Fiszki z raportu — {str(state.get('title') or 'Notatnik')[:32]}",
                "meta": "Własna talia z zaznaczeń",
                "artifact_type": "flashcards",
                "source_origin": "Własny",
                "status": "Gotowy",
                "created_at": datetime.now().strftime("%H:%M"),
                "payload": {"cards": []},
            }
            state.setdefault("artifacts", []).insert(0, fc_art)

        fc_art.setdefault("payload", {}).setdefault("cards", []).append({"front": q_front, "back": a_back})
        saved = self.save_cache(state)
        return {"card": {"front": q_front, "back": a_back}, "artifact": fc_art, "state": saved}

    def update_slide_deck(
        self,
        notebook_url: str,
        artifact_id: str,
        slides: list[dict[str, Any]],
        transitions: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Slide Deck v2.0: zapisuje zaktualizowane tytuły, treść i notatki prezentera/lektora w cache."""
        state = self.load_cache(notebook_url)
        art = next((a for a in state.get("artifacts", []) if a.get("id") == artifact_id), None)
        if not art:
            raise KeyError(f"Nie znaleziono artefaktu '{artifact_id}'.")
        norm_slides: list[dict[str, Any]] = []
        for idx, sl in enumerate(slides or [], start=1):
            if not isinstance(sl, dict):
                continue
            norm_slides.append(
                {
                    "index": int(sl.get("index") or idx),
                    "title": str(sl.get("title") or f"Slajd {idx}"),
                    "subtitle_text": str(sl.get("subtitle_text") or ""),
                    "tts_text": str(sl.get("tts_text") or sl.get("subtitle_text") or ""),
                    "bullets": list(sl.get("bullets") or []),
                    "selected": bool(sl.get("selected", True)),
                }
            )
        art.setdefault("payload", {})["slides"] = norm_slides
        if transitions is not None:
            art["payload"]["transitions"] = transitions
        return self.save_cache(state)

    def extract_infographic_magic_layers(self, notebook_url: str, artifact_id: str) -> dict[str, Any]:
        """Infographic v2.0 Magic Layers: rozbija infografikę na oczyszczone tło + edytowalne warstwy (cv2/OCR lub Pillow/NumPy)."""
        import numpy as np
        from PIL import Image, ImageDraw

        state = self.load_cache(notebook_url)
        art = next((a for a in state.get("artifacts", []) if a.get("id") == artifact_id), None)
        if not art:
            raise KeyError(f"Nie znaleziono artefaktu '{artifact_id}'.")

        payload = art.get("payload") or {}
        layers: list[dict[str, Any]] = []
        bg_name = f"magic_bg_{artifact_id}.png"
        bg_path = self.media_dir / bg_name

        media_url = str(art.get("media_url") or "")
        src_img_path = (self.media_dir / Path(media_url).name).resolve() if media_url else None
        width, height = 1280, 800

        if src_img_path and src_img_path.exists() and src_img_path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
            pil_img = Image.open(src_img_path).convert("RGB")
            width, height = pil_img.size
            used_cv2 = False
            try:
                import cv2
                import pytesseract
                arr_bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
                ocr = pytesseract.image_to_data(pil_img, output_type=pytesseract.Output.DICT)
                mask = np.zeros((height, width), dtype=np.uint8)
                for idx_w, txt in enumerate(ocr.get("text") or []):
                    clean_w = str(txt or "").strip()
                    if not clean_w:
                        continue
                    x, y, w, h = int(ocr["left"][idx_w]), int(ocr["top"][idx_w]), int(ocr["width"][idx_w]), int(ocr["height"][idx_w])
                    cv2.rectangle(mask, (max(0, x - 4), max(0, y - 4)), (min(width, x + w + 4), min(height, y + h + 4)), 255, -1)
                    layers.append(
                        {
                            "id": f"lyr_ocr_{idx_w}",
                            "type": "text",
                            "x": x,
                            "y": y,
                            "w": max(80, w + 12),
                            "h": max(24, h + 6),
                            "text": clean_w,
                            "font_size": max(14, min(42, int(h * 0.9))),
                            "color": "#f8fafc",
                            "visible": True,
                        }
                    )
                inpainted = cv2.inpaint(arr_bgr, mask, 5, cv2.INPAINT_TELEA) if layers else arr_bgr
                cv2.imwrite(str(bg_path), inpainted)
                used_cv2 = True
            except Exception:
                used_cv2 = False

            if not used_cv2:
                # Fallback NumPy + Pillow: wykrywa pasma tekstu po wariancji luminancji i czyści je uśrednionym tłem
                arr = np.array(pil_img, dtype=np.uint8)
                gray = arr.mean(axis=2)
                row_std = gray.std(axis=1)
                active_rows = np.where(row_std > 18.0)[0]
                bg_arr = arr.copy()
                median_color = np.median(arr, axis=(0, 1)).astype(np.uint8)
                bands: list[tuple[int, int]] = []
                for r in active_rows:
                    if not bands or r - bands[-1][1] > 18:
                        bands.append((int(r), int(r)))
                    else:
                        bands[-1] = (bands[-1][0], int(r))
                for b_idx, (y0, y1) in enumerate(bands[:8]):
                    bg_arr[max(0, y0 - 2) : min(height, y1 + 3), :] = median_color
                    layers.append(
                        {
                            "id": f"lyr_band_{b_idx + 1}",
                            "type": "text",
                            "x": int(width * 0.08),
                            "y": y0,
                            "w": int(width * 0.84),
                            "h": max(32, y1 - y0),
                            "text": str(art.get("title") or f"Sekcja #{b_idx + 1}") if b_idx == 0 else f"Blok tekstowy #{b_idx + 1}",
                            "font_size": 28 if b_idx == 0 else 18,
                            "color": "#fde68a" if b_idx == 0 else "#e2e8f0",
                            "visible": True,
                        }
                    )
                Image.fromarray(bg_arr).save(bg_path)
        else:
            # Infografika strukturalna -> wyrenderuj czyste tło i pełny zestaw edytowalnych warstw
            bg_img = Image.new("RGB", (width, height), color=(11, 14, 20))
            draw = ImageDraw.Draw(bg_img)
            draw.rectangle([32, 32, width - 32, height - 32], outline=(245, 158, 11), width=3)
            bg_img.save(bg_path)

            headline = str(payload.get("headline") or art.get("title") or "Infografika")
            layers.append(
                {
                    "id": "lyr_headline",
                    "type": "text",
                    "x": 64,
                    "y": 56,
                    "w": width - 128,
                    "h": 54,
                    "text": headline,
                    "font_size": 34,
                    "color": "#fbbf24",
                    "visible": True,
                }
            )
            for s_idx, st in enumerate(payload.get("stats") or []):
                layers.append(
                    {
                        "id": f"lyr_stat_{s_idx + 1}",
                        "type": "card",
                        "x": 64 + (s_idx % 2) * 580,
                        "y": 140 + (s_idx // 2) * 140,
                        "w": 540,
                        "h": 116,
                        "text": f"{st.get('value', '')} — {st.get('label', '')}",
                        "font_size": 24,
                        "color": "#38bdf8",
                        "visible": True,
                    }
                )
            for t_idx, tk in enumerate((payload.get("takeaways") or [])[:5]):
                layers.append(
                    {
                        "id": f"lyr_take_{t_idx + 1}",
                        "type": "text",
                        "x": 64,
                        "y": 320 + t_idx * 78,
                        "w": width - 128,
                        "h": 60,
                        "text": f"• {tk}",
                        "font_size": 19,
                        "color": "#e2e8f0",
                        "visible": True,
                    }
                )

        magic_data = {
            "background_url": f"/api/notebook-manager/media/{bg_name}",
            "width": width,
            "height": height,
            "layers": layers,
        }
        art.setdefault("payload", {})["magic_layers"] = magic_data
        self.save_cache(state)
        return magic_data

    @staticmethod
    def export_png_data_url_to_pdf(png_data_url: str, title: str = "Infographic") -> bytes:
        """Konwertuje obraz PNG (data URL z Canvasa Magic Layers) na gotowy dokument PDF przez PyMuPDF."""
        import base64
        import fitz

        raw_b64 = str(png_data_url or "")
        if "," in raw_b64:
            raw_b64 = raw_b64.split(",", 1)[1]
        png_bytes = base64.b64decode(raw_b64)
        doc = fitz.open()
        img_doc = fitz.open(stream=png_bytes, filetype="png")
        rect = img_doc[0].rect
        page = doc.new_page(width=rect.width, height=rect.height)
        page.insert_image(rect, stream=png_bytes)
        pdf_bytes = doc.tobytes()
        doc.close()
        img_doc.close()
        return pdf_bytes
