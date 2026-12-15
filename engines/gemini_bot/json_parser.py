"""
Cel pliku:
    Parsery odpowiedzi Gemini Web i NotebookLM: ekstrakcja JSON batch, researchu, URL-i źródeł i URL-a notatnika.

Format danych wejściowych:
    Surowy tekst odpowiedzi z przeglądarki lub `prompt`.

Format danych wyjściowych:
    Sparsowane słowniki Pythona i listy URL-i.

Klucze używane z `config.json`:
    Brak.
"""

from __future__ import annotations

import json
import re
from typing import Any

class GeminiParserMixin:
    """Metody statyczne parsujące odpowiedzi tekstowe Gemini Web."""

    @staticmethod
    def is_notebook_refusal(raw_text: str) -> bool:
        """Sprawdza cały widoczny tekst odpowiedzi (wraz z myśleniem) pod kątem odmowy wtyczki."""
        lowered = (raw_text or "").lower()
        refusal_phrases = (
            "without external plugins",
            "nie mam bezpośredniego dostępu",
            "nie mam dostępu do wtyczki",
            "nie mam dostępu",
            "nie mogę bezpośrednio utworzyć",
            "nie mogę utworzyć notatnika",
            "nie mam możliwości",
            "cannot directly create",
            "don't have access",
        )
        return any(phrase in lowered for phrase in refusal_phrases)

    @staticmethod
    def parse_batch_json_response(raw_text: str) -> list[dict[str, Any]]:
        """Parsuje odpowiedź JSON z Gemini Web (obsługuje format obiektu `scenarios`, `batch.json` lub listy)."""
        cleaned = re.sub(r"```(?:json)?|```", "", raw_text, flags=re.IGNORECASE).strip()
        if not cleaned:
            return []

        candidates: list[str] = [cleaned]
        obj_match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if obj_match:
            candidates.append(obj_match.group(0))
        arr_match = re.search(r"\[.*\]", cleaned, flags=re.DOTALL)
        if arr_match:
            candidates.append(arr_match.group(0))

        for candidate in candidates:
            try:
                parsed = json.loads(candidate)
            except json.JSONDecodeError:
                continue

            if isinstance(parsed, dict):
                if isinstance(parsed.get("scenarios"), list):
                    return [item for item in parsed["scenarios"] if isinstance(item, dict)]
                if isinstance(parsed.get("slides"), list):
                    return [parsed]
            elif isinstance(parsed, list):
                valid = [item for item in parsed if isinstance(item, dict) and "slides" in item]
                if valid:
                    return valid
        return []

    @staticmethod
    def parse_research_json(raw_text: str) -> dict[str, Any]:
        """Parsuje JSON badawczy (`queries` + `article_text`) z odpowiedzi Gemini."""
        cleaned = re.sub(r"```(?:json)?|```", "", raw_text or "", flags=re.IGNORECASE).strip()
        if not cleaned:
            return {"queries": [], "search_queries": [], "article_text": "", "summary_text": ""}

        candidates = [cleaned]
        obj_match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if obj_match:
            candidates.append(obj_match.group(0))

        for candidate in candidates:
            try:
                parsed = json.loads(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                raw_queries = parsed.get("queries") or parsed.get("search_queries") or []
                if not isinstance(raw_queries, list):
                    raw_queries = []
                queries = [str(q).strip() for q in raw_queries if str(q).strip()]
                article_text = str(parsed.get("article_text") or parsed.get("summary_text") or "").strip()
                if queries or article_text:
                    return {
                        "queries": queries,
                        "search_queries": queries,
                        "article_text": article_text,
                        "summary_text": article_text,
                    }
        return {"queries": [], "search_queries": [], "article_text": "", "summary_text": ""}

    @staticmethod
    def extract_source_urls(
        raw_text: str,
        extra_hrefs: list[str] | None = None,
        limit: int = 5,
    ) -> list[str]:
        """Wyciąga unikalne adresy URL `https://...` (max `limit`) z odpowiedzi i atrybutów href."""
        ignored_hosts = (
            "gemini.google.com",
            "accounts.google.com",
            "support.google.com",
            "policies.google.com",
            "myaccount.google.com",
            "www.gstatic.com",
            "ssl.gstatic.com",
        )
        candidates: list[str] = []
        if extra_hrefs:
            candidates.extend(extra_hrefs)
        candidates.extend(re.findall(r"https://[^\s<>\"'\)\]\*]+", raw_text or ""))

        unique_urls: list[str] = []
        seen: set[str] = set()
        for raw_url in candidates:
            cleaned = raw_url.strip().rstrip(".,;:!?)\"'`]")
            if not cleaned.startswith("https://"):
                continue
            host = cleaned.split("/", 3)[2].lower() if len(cleaned.split("/", 3)) >= 3 else ""
            if any(host == ig or host.endswith("." + ig) for ig in ignored_hosts):
                continue
            if cleaned not in seen:
                seen.add(cleaned)
                unique_urls.append(cleaned)
                if len(unique_urls) >= limit:
                    break
        return unique_urls

    @staticmethod
    def extract_notebook_url(raw_text: str) -> str | None:
        """Wyciąga bezpośredni URL notatnika (`notebook.google.com` lub `notebooklm.google.com`)."""
        match = re.search(r"https://(?:notebook|notebooklm)\.google\.com/notebook/[a-zA-Z0-9_-]+", raw_text)
        return match.group(0) if match else None
