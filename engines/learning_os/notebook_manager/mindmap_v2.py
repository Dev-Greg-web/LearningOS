"""
Cel pliku:
    Obsługa interaktywnej Mapy Myśli v2 (TapNote): budowanie drzewa ze współrzędnych DOM, wzbogacanie AI, CRUD węzłów i nauka gałęzi.

Format danych wejściowych:
    Węzły z DOM lub żądania edycji/dodania/usunięcia kafelków Mapy Myśli.

Format danych wyjściowych:
    Zaktualizowane drzewo `mind_map` w cache lub wygenerowane fiszki/quiz z gałęzi.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None
from engines.gemini_web_bot import CHROME_PROFILE_LOCK, launch_visible_chrome

import json
import uuid
from typing import Any

from engines.learning_os.notebook_manager.cache_store import (
    _extract_json_block,
    apply_tapnote_summaries_to_tree,
    flatten_mind_map_nodes,
)


class NotebookMindMapV2Mixin:
    """Logika drzewa Mapy Myśli v2 (TapNote) oraz konwersji gałęzi na quiz/fiszki."""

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
