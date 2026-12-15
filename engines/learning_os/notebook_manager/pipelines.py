"""
Cel pliku:
    1-Click Pipeline Notebook Managera: eksport do Desk Dash, AI Video Factory, Auto-Sync słabych punktów, edycja slajdów i Magic Layers / PDF.

Format danych wejściowych:
    Identyfikator artefaktu, błędy z Desk Dash, zaznaczony tekst raportu lub warstwy infografiki.

Format danych wyjściowych:
    Zestawy JSON dla Desk Dash, konfiguracje slajdów/przejść dla Video Factory i pliki PDF.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

from datetime import datetime

import re
import uuid
from pathlib import Path
from typing import Any

from engines.learning_os.notebook_manager.cache_store import flatten_mind_map_nodes


class NotebookPipelinesMixin:
    """Mosty 1-Click Pipeline między Notebook Managerem a Desk Dash / AI Video Factory."""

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

        if art.get("artifact_type") == "comic":
            panels = payload.get("panels") or []
            if not panels:
                raise ValueError("Artefakt komiksu nie zawiera wykrytych kadrów.")
            comic_title = str(payload.get("title") or art.get("title") or nb_title)
            return {
                "artifact_type": "comic",
                "topic": comic_title,
                "notebook_url": state.get("notebook_url", notebook_url),
                "brief": f"Wielogłosowy komiks edukacyjny ({len(panels)} kadrów).",
                "title": comic_title,
                "comic_project": payload,
                "comic_voice_cast": payload.get("voice_cast") or payload.get("default_cast") or {},
            }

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

    def import_comic_artifact(
        self,
        notebook_url: str,
        comic_project: dict[str, Any],
        title: str = "",
    ) -> dict[str, Any]:
        """Zapisuje przetworzony komiks (kadry + kwestie + role) jako artefakt typu `comic` w notatniku."""
        state = self.load_cache(notebook_url)
        comic_title = (title or "").strip() or str(comic_project.get("title") or "Komiks edukacyjny")
        panel_cnt = int(comic_project.get("panel_count") or len(comic_project.get("panels") or []))
        dlg_cnt = int(comic_project.get("dialogue_count") or 0)
        art = {
            "id": str(comic_project.get("comic_id") or f"comic_{uuid.uuid4().hex[:8]}"),
            "title": comic_title,
            "meta": f"{panel_cnt} kadrów · {dlg_cnt} kwestii",
            "artifact_type": "comic",
            "source_origin": "Własny",
            "status": "Gotowy",
            "created_at": datetime.now().strftime("%H:%M"),
            "payload": comic_project,
        }
        state.setdefault("artifacts", []).insert(0, art)
        saved = self.save_cache(state)
        return {"artifact": art, "state": saved}

    def update_comic_artifact(
        self,
        notebook_url: str,
        artifact_id: str,
        comic_project: dict[str, Any],
    ) -> dict[str, Any]:
        """Aktualizuje zapisany artefakt komiksu (np. po wygenerowaniu audio lub edycji ról/tekstów)."""
        state = self.load_cache(notebook_url)
        art = next((a for a in state.get("artifacts", []) if a.get("id") == artifact_id), None)
        if not art:
            raise KeyError(f"Nie znaleziono artefaktu '{artifact_id}'.")
        art["payload"] = comic_project
        panel_cnt = len(comic_project.get("panels") or [])
        dlg_cnt = sum(len(p.get("dialogues") or []) for p in (comic_project.get("panels") or []))
        art["meta"] = f"{panel_cnt} kadrów · {dlg_cnt} kwestii"
        saved = self.save_cache(state)
        return {"artifact": art, "state": saved}
