"""
WebSearchEngine.py — Real-time Web Search & Page Scraping for A.P.E.X. Web Mode
================================================================================
Provides:
  - DuckDuckGo text search (free, no API key, instant)
  - Smart page scraping with BeautifulSoup (clean article-body extraction)
  - Dynamic result count based on query complexity
  - detect_web_query() — auto-detection of queries that need live web data
  - Graceful fallbacks so offline mode is never broken

All network calls are wrapped with timeouts. Reasoning always stays local (Qwen).
"""

import re
import threading
from dataclasses import dataclass, field
from typing import List, Optional

# ── Availability flags ────────────────────────────────────────────────────────
try:
    # New package name (renamed from duckduckgo_search → ddgs in 2024)
    from ddgs import DDGS
    DDGS_AVAILABLE = True
except ImportError:
    try:
        from duckduckgo_search import DDGS
        DDGS_AVAILABLE = True
    except ImportError:
        DDGS_AVAILABLE = False

try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False

try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False

WEB_SEARCH_AVAILABLE = DDGS_AVAILABLE and REQUESTS_AVAILABLE


# ── Data model ────────────────────────────────────────────────────────────────
@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str           # DuckDuckGo snippet (always available)
    body_text: str = ""    # Scraped article text (may be empty if scrape failed)
    scraped: bool = False  # True if body_text came from actual page scraping


# ── Query complexity detection ────────────────────────────────────────────────
_WEB_KEYWORDS_STRONG = [
    # Recency
    r"\b(latest|newest|recent|current|today|tonight|this week|this month|right now|live)\b",
    r"\b(202[4-9]|20[3-9]\d)\b",   # years from 2024 onward
    r"\b(just (happened|released|announced|dropped|launched))\b",
    r"\b(breaking|trending|viral|news|update|patch notes)\b",
    # People / events
    r"\b(who won|who is the (new|current|latest))\b",
    r"\b(score|result|match|election|vote|war|conflict|stock|price|weather)\b",
    # Explicit web intent
    r"\b(search (for|the|about)|look (up|online)|find online|google)\b",
    r"\b(wikipedia|wiki|article|source|reference)\b",
]

_WEB_KEYWORDS_SOFT = [
    r"\b(what is the (current|latest|new|best|top))\b",
    r"\b(who (invented|discovered|founded|started|made))\b",
    r"\b(where (is|are|can I find))\b",
    r"\b(how (much|many|far|long|old) (is|are|does|do))\b",
    r"\b(compare|vs\.?|versus|difference between)\b",
    r"\b(review|rating|opinion|people say|experts say)\b",
]

_OFFLINE_INDICATORS = [
    r"\b(summarize|summary|summarise)\b",
    r"\b(m[ck]q|quiz|question|flashcard)\b",
    r"\b(my notes|this document|the attached|the file)\b",
]

_STRONG_RE  = [re.compile(p, re.IGNORECASE) for p in _WEB_KEYWORDS_STRONG]
_SOFT_RE    = [re.compile(p, re.IGNORECASE) for p in _WEB_KEYWORDS_SOFT]
_OFFLINE_RE = [re.compile(p, re.IGNORECASE) for p in _OFFLINE_INDICATORS]


def detect_web_query(text: str):
    """
    Analyse a user query and decide whether web search is recommended.

    Returns:
        (needs_web: bool, reason: str, suggested_sources: int)

    suggested_sources:
        3  — quick factual (who/what/where)
        4  — balanced (comparison, reviews, general research)
        5  — deep research / news / current events
    """
    t = text.strip()
    words = len(t.split())

    # Never go web for local operations
    for pat in _OFFLINE_RE:
        if pat.search(t):
            return False, "", 0

    strong_hits = sum(1 for pat in _STRONG_RE if pat.search(t))
    soft_hits   = sum(1 for pat in _SOFT_RE   if pat.search(t))

    if strong_hits >= 1:
        sources = 5 if strong_hits >= 2 else 4
        return True, "real-time / current data detected", sources

    if soft_hits >= 2 or (soft_hits >= 1 and words >= 8):
        return True, "factual query likely benefits from web context", 3

    return False, "", 0


def _decide_source_count(query: str) -> int:
    """Dynamic source count: 3 for quick facts, 4 balanced, 5 for research/news."""
    _, _, n = detect_web_query(query)
    return n if n else 4   # default to 4


# ── Page scraper ─────────────────────────────────────────────────────────────
_SKIP_TAGS = {"script", "style", "nav", "footer", "header", "aside",
              "form", "button", "noscript", "iframe", "figure", "figcaption"}
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def _scrape_page(url: str, max_chars: int = 1800) -> str:
    """
    Fetch *url* and return clean plain-text article body.
    Returns empty string on any failure (timeout, block, parse error).
    """
    if not (REQUESTS_AVAILABLE and BS4_AVAILABLE):
        return ""
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=4, allow_redirects=True)
        if resp.status_code != 200:
            return ""
        ct = resp.headers.get("Content-Type", "")
        if "html" not in ct:
            return ""

        soup = BeautifulSoup(resp.text, "html.parser")

        # Remove noise tags
        for tag in soup(_SKIP_TAGS):
            tag.decompose()

        # Prefer <article>, then <main>, then <body>
        container = (soup.find("article")
                     or soup.find("main")
                     or soup.find("body")
                     or soup)

        paragraphs = container.find_all(["p", "li", "h2", "h3"])
        text = "\n".join(p.get_text(separator=" ", strip=True) for p in paragraphs)

        # Collapse whitespace
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = re.sub(r" {2,}", " ", text).strip()

        return text[:max_chars]

    except Exception:
        return ""


# ── Main engine ───────────────────────────────────────────────────────────────
class WebSearchEngine:
    """
    Combines DuckDuckGo search + optional page scraping.

    Usage:
        engine = WebSearchEngine()
        results = engine.search_and_fetch("what are the latest AI models 2025")
    """

    def search_and_fetch(
        self,
        query: str,
        max_results=None,
        fetch_pages: bool = True,
        on_progress=None,
    ):
        """
        Search DuckDuckGo and optionally scrape each result page.

        Args:
            query        — user query string
            max_results  — number of results (auto-decided if None)
            fetch_pages  — if True, scrape page body text in parallel
            on_progress  — callable(message: str) for live status updates
        Returns:
            List[SearchResult]
        """
        if not DDGS_AVAILABLE:
            raise RuntimeError(
                "duckduckgo_search not installed.\n"
                "Run:  pip install duckduckgo-search"
            )

        n = max_results or _decide_source_count(query)

        if on_progress:
            on_progress(f"Searching: \"{query[:60]}\"…")

        # ── Step 1: DuckDuckGo search ─────────────────────────────────────────
        raw_results = []
        try:
            with DDGS() as ddgs:
                raw_results = list(ddgs.text(query, max_results=n + 2))
        except Exception as e:
            raise RuntimeError(f"DuckDuckGo search failed: {e}")

        if not raw_results:
            return []

        results = []
        for r in raw_results[:n]:
            results.append(SearchResult(
                title   = r.get("title", "Untitled"),
                url     = r.get("href", ""),
                snippet = r.get("body", ""),
            ))

        if not fetch_pages:
            return results

        # ── Step 2: Parallel page scraping ────────────────────────────────────
        if on_progress:
            on_progress(f"Reading {len(results)} web pages…")

        lock = threading.Lock()

        def _fetch(sr):
            body = _scrape_page(sr.url)
            with lock:
                sr.body_text = body
                sr.scraped   = bool(body)

        threads = [threading.Thread(target=_fetch, args=(r,), daemon=True) for r in results]
        for t in threads: t.start()
        for t in threads: t.join(timeout=6)

        return results

    def build_context_block(self, query: str, results) -> str:
        """
        Formats search results into a structured context block
        ready to inject into the Qwen system prompt.
        """
        if not results:
            return ""

        lines = [
            "══════════════════════════════════════════════",
            f"LIVE WEB SEARCH RESULTS  ·  Query: \"{query}\"",
            "══════════════════════════════════════════════",
        ]
        for i, r in enumerate(results, 1):
            body = r.body_text.strip() or r.snippet.strip()
            lines.append(f"\n[Source {i}] {r.title}")
            lines.append(f"URL: {r.url}")
            lines.append(body[:900] if body else "(no content extracted — using snippet)")
            lines.append("──────────────────────────────────────────────")

        lines.append(
            "\nINSTRUCTIONS FOR A.P.E.X.:\n"
            "1. The above results were fetched live from the internet right now.\n"
            "2. Use them as your primary source of truth for this query.\n"
            "3. Synthesise, analyse, and explain the information clearly and accurately.\n"
            "4. Cite the source number [Source N] when referencing specific facts.\n"
            "5. If sources conflict, note it. Never hallucinate facts not in the sources.\n"
            "══════════════════════════════════════════════"
        )
        return "\n".join(lines)


# Global singleton
web_engine = WebSearchEngine()
