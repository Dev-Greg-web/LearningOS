"""
Cel pliku:
    Serwis backendowy modułu **Desk Dash** w Learning OS: walidacja i zarządzanie
    zestawami pytań/fiszek JSON zgodnymi ze schematem Desk Dash (`schemaVersion: 1`),
    zapis zestawów w `data/desk_dash_decks.json` oraz odczyt/zapis URL i ścieżki
    integracji z aplikacją Desk Dash.

Format danych wejściowych:
    - Surowy tekst JSON lub słownik zestawu (`Deck`), opcjonalnie ID zestawu
      oraz słownik konfiguracyjny z `config.json`.

Format danych wyjściowych:
    - Znormalizowane listy zestawów JSON, raport walidacji (`valid`, `errors`,
      `warnings`, `normalized_deck`, `card_count`) oraz konfiguracja integracji.

Klucze używane z `config.json`:
    - `learning_os.desk_dash.app_url`
    - `learning_os.desk_dash.local_dir`
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from config_loader import load_config, save_config

DEFAULT_DESK_DASH_LOCAL_DIR = Path(r"d:\FullStackRoad\DeskDash")

SAMPLE_DESK_DASH_DECK: dict[str, Any] = {
    "schemaVersion": 1,
    "id": "learning-os-starter-quiz",
    "title": "AI & Psychologia Nauki — Zestaw Startowy",
    "subject": "Nauka i Produktywność",
    "questions": [
        {
            "id": "q1",
            "type": "abc",
            "question": "Która technika polega na przypominaniu sobie wiedzy z pamięci zamiast biernego czytania?",
            "options": ["Active Recall", "Podkreślanie markerem", "Czytanie w pętli"],
            "correctIndex": 0,
            "explanation": "Active Recall wzmacnia ślad pamięciowy znacznie skuteczniej niż wielokrotne czytanie notatek.",
        },
        {
            "id": "q2",
            "type": "tf",
            "question": "Spaced Repetition (powtórki interwałowe) wydłużają odstępy między powtórkami po poprawnej odpowiedzi.",
            "options": ["Prawda", "Fałsz"],
            "correctIndex": 0,
            "explanation": "Algorytm powtarza materiał tuż przed momentem zapomnienia, stopniowo wydłużając interwał.",
        },
        {
            "id": "q3",
            "type": "abc",
            "question": "Jaką rolę pełni krótki quiz po obejrzeniu materiału wideo?",
            "options": [
                "Wyłącznie rozrywkową",
                "Sprawdza zrozumienie i utrwala kluczowe pojęcia",
                "Zastępuje tytuł filmu",
            ],
            "correctIndex": 1,
            "explanation": "Natychmiastowe sprawdzenie wiedzy po filmie zamyka pętlę nauki w Learning OS.",
        },
    ],
}


def _slugify_id(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    return slug or "desk-dash-deck"


class DeskDashService:
    """Zarządza zestawami JSON oraz integracją Desk Dash w Learning OS."""

    def __init__(self, base_dir: Path, data_dir: Path | None = None) -> None:
        self.base_dir = Path(base_dir)
        self.data_dir = Path(data_dir) if data_dir is not None else self.base_dir / "data"
        self.data_file = self.data_dir / "desk_dash_decks.json"
        self.ghosts_file = self.data_dir / "desk_dash_ghosts.json"
        self.mistakes_file = self.data_dir / "desk_dash_mistakes.json"
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_seeded()

    def _ensure_seeded(self) -> None:
        if not self.data_file.exists():
            self._write_store([SAMPLE_DESK_DASH_DECK])

    def _read_store(self) -> list[dict[str, Any]]:
        self._ensure_seeded()
        try:
            raw = json.loads(self.data_file.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                return [item for item in raw if isinstance(item, dict)]
        except Exception:
            pass
        return [SAMPLE_DESK_DASH_DECK]

    def _write_store(self, decks: list[dict[str, Any]]) -> None:
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        self.data_file.write_text(
            json.dumps(decks, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def validate_deck_json(raw: str | dict[str, Any]) -> dict[str, Any]:
        """Waliduje i normalizuje strukturę zestawu JSON dla Desk Dash."""
        errors: list[str] = []
        warnings: list[str] = []

        if isinstance(raw, str):
            text = raw.strip()
            if not text:
                return {
                    "valid": False,
                    "errors": ["Pole JSON jest puste."],
                    "warnings": [],
                    "normalized_deck": None,
                    "card_count": 0,
                }
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                return {
                    "valid": False,
                    "errors": [f"Nieprawidłowy JSON (linia {exc.lineno}, kolumna {exc.colno}): {exc.msg}"],
                    "warnings": [],
                    "normalized_deck": None,
                    "card_count": 0,
                }
        elif isinstance(raw, dict):
            data = dict(raw)
        else:
            return {
                "valid": False,
                "errors": ["Oczekiwano obiektu JSON reprezentującego zestaw (Deck)."],
                "warnings": [],
                "normalized_deck": None,
                "card_count": 0,
            }

        if not isinstance(data, dict):
            return {
                "valid": False,
                "errors": ["Korzeń JSON musi być obiektem (`{ ... }`)."],
                "warnings": [],
                "normalized_deck": None,
                "card_count": 0,
            }

        title = str(data.get("title") or "").strip()
        if not title:
            errors.append("Brak wymaganego pola tekstowego `title`.")

        subject = str(data.get("subject") or "Ogólny").strip() or "Ogólny"
        schema_ver = data.get("schemaVersion", 1)
        if schema_ver != 1:
            warnings.append(f"Ustawiono `schemaVersion: 1` (otrzymało `{schema_ver}`).")

        deck_id = str(data.get("id") or _slugify_id(title)).strip()
        if not deck_id:
            errors.append("Nie udało się wyznaczyć poprawnego `id` zestawu.")

        questions_raw = data.get("questions")
        if not isinstance(questions_raw, list) or len(questions_raw) == 0:
            errors.append("Pole `questions` musi być niepustą tablicą pytań/kart.")
            questions_raw = []

        normalized_questions: list[dict[str, Any]] = []
        for idx, q in enumerate(questions_raw, start=1):
            if not isinstance(q, dict):
                errors.append(f"Pytanie #{idx} nie jest obiektem JSON.")
                continue

            q_text = str(q.get("question") or "").strip()
            if not q_text:
                errors.append(f"Pytanie #{idx}: brak treści w polu `question`.")

            q_type = str(q.get("type") or "abc").strip().lower()
            if q_type not in ("abc", "tf"):
                errors.append(f"Pytanie #{idx}: nieobsługiwany typ `{q_type}` (dozwolone: `abc`, `tf`).")
                q_type = "abc"

            options_raw = q.get("options")
            if not isinstance(options_raw, list):
                options: list[str] = ["Prawda", "Fałsz"] if q_type == "tf" else []
                if q_type == "abc":
                    errors.append(f"Pytanie #{idx}: pole `options` musi być listą odpowiedzi.")
                else:
                    warnings.append(f"Pytanie #{idx}: uzupełniono domyślne opcje Prawda/Fałsz.")
            else:
                options = [str(opt).strip() for opt in options_raw if str(opt).strip()]

            if q_type == "abc" and not (2 <= len(options) <= 4):
                errors.append(f"Pytanie #{idx} (`abc`): wymagane 2–4 opcje odpowiedzi (jest {len(options)}).")
            if q_type == "tf" and len(options) != 2:
                errors.append(f"Pytanie #{idx} (`tf`): wymagane dokładnie 2 opcje odpowiedzi (jest {len(options)}).")

            correct_idx = q.get("correctIndex", 0)
            if not isinstance(correct_idx, int) or isinstance(correct_idx, bool):
                errors.append(f"Pytanie #{idx}: `correctIndex` musi być liczbą całkowitą.")
                correct_idx = 0
            elif options and not (0 <= correct_idx < len(options)):
                errors.append(
                    f"Pytanie #{idx}: `correctIndex={correct_idx}` poza zakresem opcji (0..{len(options) - 1})."
                )

            explanation = str(q.get("explanation") or "").strip()
            if not explanation:
                warnings.append(f"Pytanie #{idx}: brak pola `explanation` (wyświetli się pusty komentarz).")

            normalized_questions.append(
                {
                    "id": str(q.get("id") or f"q{idx}").strip(),
                    "type": q_type,
                    "question": q_text,
                    "options": options,
                    "correctIndex": correct_idx,
                    "explanation": explanation,
                }
            )

        if errors:
            return {
                "valid": False,
                "errors": errors,
                "warnings": warnings,
                "normalized_deck": None,
                "card_count": len(normalized_questions),
            }

        normalized_deck = {
            "schemaVersion": 1,
            "id": deck_id,
            "title": title,
            "subject": subject,
            "questions": normalized_questions,
        }
        for meta_key in ("notebook_url", "notebook_id", "artifact_id"):
            meta_val = str(data.get(meta_key) or "").strip()
            if meta_val:
                normalized_deck[meta_key] = meta_val
        return {
            "valid": True,
            "errors": [],
            "warnings": warnings,
            "normalized_deck": normalized_deck,
            "card_count": len(normalized_questions),
        }

    def list_decks(self) -> list[dict[str, Any]]:
        """Zwraca listę zapisanych zestawów JSON Desk Dash."""
        return self._read_store()

    def save_deck(self, raw: str | dict[str, Any]) -> dict[str, Any]:
        """Waliduje i zapisuje (lub aktualizuje po `id`) zestaw JSON w magazynie."""
        report = self.validate_deck_json(raw)
        if not report["valid"] or not report["normalized_deck"]:
            raise ValueError("; ".join(report["errors"]) or "Nieprawidłowy zestaw JSON.")

        deck = report["normalized_deck"]
        decks = self._read_store()
        replaced = False
        for i, existing in enumerate(decks):
            if str(existing.get("id")) == deck["id"]:
                decks[i] = deck
                replaced = True
                break
        if not replaced:
            decks.insert(0, deck)
        self._write_store(decks)
        return {"deck": deck, "warnings": report["warnings"], "decks": decks}

    def delete_deck(self, deck_id: str) -> list[dict[str, Any]]:
        """Usuwa zestaw o wskazanym `deck_id`."""
        decks = self._read_store()
        filtered = [d for d in decks if str(d.get("id")) != str(deck_id)]
        if len(filtered) == len(decks):
            raise KeyError(f"Nie znaleziono zestawu '{deck_id}'.")
        self._write_store(filtered)
        return filtered

    def _read_json_dict(self, path: Path) -> dict[str, Any]:
        if not path.exists():
            return {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
        except Exception:
            pass
        return {}

    def _write_json_dict(self, path: Path, data: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def get_ghost_run(self, deck_id: str) -> dict[str, Any] | None:
        """Zwraca najlepszy zapisany przejazd (Ghost Run) dla zestawu `deck_id`."""
        store = self._read_json_dict(self.ghosts_file)
        rec = store.get(str(deck_id))
        return rec if isinstance(rec, dict) else None

    def save_ghost_run(
        self,
        deck_id: str,
        score: int,
        elapsed_sec: float,
        best_run_timeline: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Zapisuje najlepszy przejazd (Ghost Run), jeśli pobił wynik lub czas przy remisie."""
        key = str(deck_id)
        store = self._read_json_dict(self.ghosts_file)
        existing = store.get(key) if isinstance(store.get(key), dict) else None
        clean_score = max(0, int(score))
        clean_elapsed = max(0.0, float(elapsed_sec))
        is_better = (
            existing is None
            or clean_score > int(existing.get("score", -1))
            or (
                clean_score == int(existing.get("score", -1))
                and clean_elapsed > 0
                and clean_elapsed < float(existing.get("elapsed_sec", 999999.0))
            )
        )
        if is_better:
            record = {
                "deck_id": key,
                "score": clean_score,
                "elapsed_sec": round(clean_elapsed, 3),
                "best_run_timeline": list(best_run_timeline or [])[:2400],
            }
            store[key] = record
            self._write_json_dict(self.ghosts_file, store)
            return {"saved": True, "best_run": record}
        return {"saved": False, "best_run": existing}

    def record_mistakes(self, deck_id: str, mistakes: list[dict[str, Any]]) -> dict[str, int]:
        """Zlicza skumulowane pomyłki per pytanie w zestawie na potrzeby Auto-Sync Mapy Myśli."""
        store = self._read_json_dict(self.mistakes_file)
        counts: dict[str, int] = {}
        for m in mistakes or []:
            if not isinstance(m, dict):
                continue
            q_key = str(m.get("id") or "").strip()
            if not q_key:
                q_key = re.sub(r"\s+", " ", str(m.get("question") or "").strip().lower())[:120]
            if not q_key:
                continue
            full_key = f"{deck_id}::{q_key}"
            next_val = int(store.get(full_key, 0)) + 1
            store[full_key] = next_val
            counts[q_key] = next_val
        self._write_json_dict(self.mistakes_file, store)
        return counts

    def get_config(self, config: dict[str, Any] | None = None) -> dict[str, Any]:
        """Zwraca aktualną konfigurację integracji Desk Dash."""
        cfg = config if config is not None else load_config(self.base_dir / "config.json")
        dd_cfg = dict(cfg.get("learning_os", {}).get("desk_dash", {}) or {})
        local_dir = str(dd_cfg.get("local_dir") or DEFAULT_DESK_DASH_LOCAL_DIR)
        dist_index = Path(local_dir) / "dist" / "index.html"
        local_build_available = dist_index.is_file()
        default_url = "/desk-dash-app/" if local_build_available else "http://localhost:5173"
        app_url = str(dd_cfg.get("app_url") or default_url).strip() or default_url
        return {
            "app_url": app_url,
            "local_dir": local_dir,
            "local_build_available": local_build_available,
        }

    def update_config(self, app_url: str, local_dir: str | None = None) -> dict[str, Any]:
        """Zapisuje konfigurację URL / ścieżki Desk Dash w `config.json`."""
        config_path = self.base_dir / "config.json"
        cfg = load_config(config_path)
        current = self.get_config(cfg)
        clean_url = str(app_url or "").strip() or current["app_url"]
        clean_dir = str(local_dir or current["local_dir"]).strip() or current["local_dir"]

        learning_os = dict(cfg.get("learning_os") or {})
        learning_os["desk_dash"] = {
            "app_url": clean_url,
            "local_dir": clean_dir,
        }
        cfg["learning_os"] = learning_os
        save_config(cfg, config_path)
        return self.get_config(load_config(config_path))
