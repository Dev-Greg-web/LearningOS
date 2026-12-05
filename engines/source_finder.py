"""
Cel pliku:
    Deterministyczny moduł wyszukiwania źródeł internetowych (artykułów i filmów
    YouTube) dla Etapu 1 trybu NotebookLM przy użyciu biblioteki `duckduckgo-search`
    (`DDGS`), bez otwierania przeglądarki ani zapytań do czatu Gemini Web.

Format danych wejściowych:
    - `topic` (`str`): temat filmu podany przez użytkownika.
    - `log_cb` (`Callable[[str], None] | None`): opcjonalny callback logów SSE.

Format danych wyjściowych:
    - `dict[str, Any]` zawierający:
      - `topic` (`str`)
      - `urls` (`list[str]`): do 5 czystych adresów URL (max 3 artykuły + max 2 filmy YT)
      - `article_urls` (`list[str]`): do 3 czystych URL-i artykułów
      - `youtube_urls` (`list[str]`): do 2 czystych URL-i YouTube
      - `summary_text` (`str`): pusty ciąg dla zachowania zgodności z potokiem.

Klucze używane z `config.json`:
    - Brak (moduł bezstanowy, opcjonalnie korzysta z domyślnych ustawień sieciowych).
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlsplit


class SourceFinder:
    """Deterministyczna wyszukiwarka źródeł (artykuły + YouTube) przez DuckDuckGo (`DDGS`)."""

    BLOCKED_DOMAINS: tuple[str, ...] = (
        "facebook.com",
        "instagram.com",
        "tiktok.com",
        "pinterest.com",
    )

    @staticmethod
    def clean_url(raw_url: str) -> str:
        """Odcina prefiksy przekierowań Google (`google.com/search?q=`, `url?q=`) i czyści URL."""
        url = (raw_url or "").strip().rstrip(".,;:!?)\"'`]")
        if not url:
            return ""

        lower = url.lower()
        if "google.com/search?" in lower or "google.com/url?" in lower:
            parsed = urlsplit(url)
            q_vals = parse_qs(parsed.query).get("q")
            if q_vals and q_vals[0]:
                url = unquote(q_vals[0]).strip().rstrip(".,;:!?)\"'`]")
            elif "?q=" in url:
                url = unquote(url.split("?q=", 1)[-1]).split("&", 1)[0].strip().rstrip(".,;:!?)\"'`]")

        if url.startswith("http://") or url.startswith("https://"):
            return url
        return ""

    @classmethod
    def is_blocked_domain(cls, url: str) -> bool:
        """Sprawdza, czy URL należy do domen wymagających logowania (social media / Pinterest)."""
        try:
            host = urlsplit(url).netloc.lower()
        except Exception:
            return True
        if not host:
            return True
        return any(host == blocked or host.endswith("." + blocked) for blocked in cls.BLOCKED_DOMAINS)

    @staticmethod
    def is_youtube_url(url: str) -> bool:
        """Sprawdza, czy URL wskazuje na film YouTube (`youtube.com/watch` lub `youtu.be/`)."""
        lower = url.lower()
        return "youtube.com/watch" in lower or "youtu.be/" in lower

    def find_sources_sync(
        self,
        topic: str,
        log_cb: Callable[[str], None] | None = None,
        ddgs_factory: Callable[[], Any] | None = None,
    ) -> dict[str, Any]:
        """Synchronicznie pobiera do 3 artykułów i do 2 filmów YouTube dla `topic`."""
        clean_topic = (topic or "").strip()
        if not clean_topic:
            raise ValueError("Temat do wyszukania źródeł nie może być pusty.")

        started = time.perf_counter()

        if ddgs_factory is None:
            from duckduckgo_search import DDGS

            ddgs = DDGS()
        else:
            ddgs = ddgs_factory()

        article_urls: list[str] = []
        youtube_urls: list[str] = []
        seen: set[str] = set()

        # a) 3 najlepsze artykuły z sieci (odfiltrowane domeny wymagające logowania)
        try:
            text_results = list(ddgs.text(f"{clean_topic} poradnik tutorial", max_results=5) or [])
        except Exception as exc:
            self._log(log_cb, f"[SourceFinder] Ostrzeżenie przy wyszukiwaniu artykułów DDGS: {exc}")
            text_results = []

        for item in text_results:
            if not isinstance(item, dict):
                continue
            raw = str(item.get("href") or item.get("url") or item.get("link") or "")
            cleaned = self.clean_url(raw)
            if not cleaned or self.is_blocked_domain(cleaned) or self.is_youtube_url(cleaned):
                continue
            if cleaned not in seen:
                seen.add(cleaned)
                article_urls.append(cleaned)
                if len(article_urls) >= 3:
                    break

        # b) 2 najlepsze filmy instruktażowe YouTube
        try:
            video_results = list(ddgs.videos(f"{clean_topic} tutorial", max_results=5) or [])
        except Exception as exc:
            self._log(log_cb, f"[SourceFinder] Ostrzeżenie przy wyszukiwaniu wideo DDGS: {exc}")
            video_results = []

        for item in video_results:
            if not isinstance(item, dict):
                continue
            candidates = [
                item.get("content"),
                item.get("href"),
                item.get("url"),
                item.get("embed_url"),
            ]
            for raw_cand in candidates:
                cleaned = self.clean_url(str(raw_cand or ""))
                if not cleaned or not self.is_youtube_url(cleaned):
                    continue
                if cleaned not in seen:
                    seen.add(cleaned)
                    youtube_urls.append(cleaned)
                break
            if len(youtube_urls) >= 2:
                break

        urls = (article_urls + youtube_urls)[:5]
        elapsed = time.perf_counter() - started

        if not urls:
            raise RuntimeError(f"SourceFinder nie znalazł żadnych źródeł URL dla tematu: {clean_topic}")

        self._log(log_cb, f"[SourceFinder] Znaleziono {len(urls)} źródeł w {elapsed:.2f}s:")
        for idx, url in enumerate(article_urls, start=1):
            self._log(log_cb, f"  [Artykuł {idx}] {url}")
        for idx, url in enumerate(youtube_urls, start=1):
            self._log(log_cb, f"  [YouTube {idx}] {url}")

        return {
            "topic": clean_topic,
            "urls": urls,
            "article_urls": article_urls,
            "youtube_urls": youtube_urls,
            "summary_text": "",
        }

    async def find_sources(
        self,
        topic: str,
        log_cb: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """Asynchroniczna wersja deterministycznego wyszukiwania źródeł w Pythonie."""
        return await asyncio.to_thread(self.find_sources_sync, topic, log_cb)

    @staticmethod
    def _log(log_cb: Callable[[str], None] | None, message: str) -> None:
        if log_cb:
            log_cb(message)
