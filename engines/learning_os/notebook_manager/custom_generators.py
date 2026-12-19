"""
Cel pliku:
    Generatory własnych artefaktów Learning OS (`timeline`, `cause_effect`, raporty, fiszki, quiz, audio/video TTS, slajdy).

Format danych wejściowych:
    `notebook_url`, typ artefaktu, opcje konfiguratora i tryb generowania.

Format danych wyjściowych:
    Słownik artefaktu z wygenerowanym payloadem i opcjonalnym plikiem MP3/MP4 (H.264 + AAC 48kHz).

Klucze używane z `config.json`:
    Konfiguracja VoiceStudio i ścieżki mediów.
"""

from __future__ import annotations

import re

import json
import uuid
from datetime import datetime
from typing import Any

from engines.learning_os.notebook_manager.custom_media import NotebookCustomMediaMixin
from engines.learning_os.notebook_manager.cache_store import (
    sanitize_studio_options,
    STUDIO_ARTIFACT_TYPES,
    _extract_json_block,
    flatten_mind_map_nodes,
    notebook_id_from_url,
)


class NotebookCustomGeneratorsMixin(NotebookCustomMediaMixin):
    """Lokalne generatory własnych artefaktów i synteza mediów TTS/FFmpeg."""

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
