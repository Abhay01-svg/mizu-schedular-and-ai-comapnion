from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from html.parser import HTMLParser


class _DDGParser(HTMLParser):
    """Minimal stdlib HTML parser for DuckDuckGo HTML / Lite search results."""

    def __init__(self):
        super().__init__()
        self.results: list[dict[str, str]] = []
        self._in_title = False
        self._in_snippet = False
        self._current_title: list[str] = []
        self._current_snippet: list[str] = []
        self._current_url = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        attr_map = dict(attrs)
        cls = (attr_map.get("class") or "").lower()
        if tag == "a" and ("result__a" in cls or "result-link" in cls):
            self._in_title = True
            self._current_title = []
            self._current_url = attr_map.get("href") or ""
        elif tag in ("a", "div", "span", "td") and ("result__snippet" in cls or "result-snippet" in cls):
            self._in_snippet = True
            self._current_snippet = []

    def handle_endtag(self, tag: str):
        if tag == "a" and self._in_title:
            self._in_title = False
        elif tag in ("a", "div", "span", "td") and self._in_snippet:
            self._in_snippet = False
            title = _clean_text("".join(self._current_title))
            snippet = _clean_text("".join(self._current_snippet))
            url = _clean_ddg_url(self._current_url)
            if title and snippet:
                self.results.append({"title": title, "snippet": snippet, "url": url})
            self._current_title = []
            self._current_snippet = []
            self._current_url = ""

    def handle_data(self, data: str):
        if self._in_title:
            self._current_title.append(data)
        elif self._in_snippet:
            self._current_snippet.append(data)


def _clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(text or "")).strip()


def _clean_ddg_url(raw_url: str) -> str:
    if not raw_url:
        return ""
    if "uddg=" in raw_url:
        parsed = urllib.parse.urlparse(raw_url)
        qs = urllib.parse.parse_qs(parsed.query)
        uddg = qs.get("uddg")
        if uddg:
            return uddg[0]
    return raw_url


def _fetch_ddg(url: str, timeout: int = 6) -> list[dict[str, str]]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
            "Cache-Control": "no-cache",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw_html = resp.read(262_144).decode("utf-8", errors="ignore")
    parser = _DDGParser()
    parser.feed(raw_html)
    return parser.results


def _fetch_google_news_rss(query: str, max_results: int = 3, timeout: int = 6) -> list[dict[str, str]]:
    url = f"https://news.google.com/rss/search?q={urllib.parse.quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        xml_bytes = resp.read(196_608)
    root = ET.fromstring(xml_bytes)
    out: list[dict[str, str]] = []
    for item in root.findall("./channel/item")[:max_results]:
        title = _clean_text(item.findtext("title", ""))
        pub = _clean_text(item.findtext("pubDate", ""))
        link = _clean_text(item.findtext("link", ""))
        if title:
            out.append({"title": title, "snippet": f"Published: {pub}" if pub else title, "url": link})
    return out


def _fetch_wikipedia(query: str, max_results: int = 3, timeout: int = 6) -> list[dict[str, str]]:
    url = (
        "https://en.wikipedia.org/w/api.php?action=query&list=search"
        f"&srsearch={urllib.parse.quote_plus(query)}&srlimit={max_results}&format=json"
    )
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "MIZU-Desktop-Companion/1.0 (local assistant)"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read(131_072).decode("utf-8", errors="ignore"))
    out: list[dict[str, str]] = []
    for item in (data.get("query") or {}).get("search") or []:
        title = _clean_text(item.get("title", ""))
        snippet = _clean_text(re.sub(r"<[^>]+>", " ", item.get("snippet", "")))
        if title and snippet:
            page_url = f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"
            out.append({"title": title, "snippet": snippet, "url": page_url})
    return out


def search_ddg(query: str, max_results: int = 4, timeout: int = 6, force_live: bool = True) -> list[dict[str, str]]:
    """Fresh live web search: DDG HTML -> DDG Lite -> Google News RSS -> Wikipedia."""
    q = (query or "").strip()
    if not q:
        return []
    encoded = urllib.parse.quote_plus(q)
    for fn in (
        lambda: _fetch_ddg(f"https://html.duckduckgo.com/html/?q={encoded}", timeout=timeout),
        lambda: _fetch_ddg(f"https://lite.duckduckgo.com/lite/?q={encoded}", timeout=timeout),
        lambda: _fetch_google_news_rss(q, max_results=min(3, max_results), timeout=timeout),
        lambda: _fetch_wikipedia(q, max_results=min(3, max_results), timeout=timeout),
    ):
        try:
            hits = fn()
            if hits:
                return hits[:max_results]
        except Exception:
            continue
    return []


def needs_live_search(user_text: str) -> bool:
    low = (user_text or "").strip().lower()
    if not low:
        return False

    live_phrases = (
        "latest", "current", "today", "now", "recent", "news", "weather",
        "temperature", "price", "stock", "sports score", "election",
        "aaj ka", "aaj ki", "abhi", "taza", "taaza", "mausam",
    )
    if any(phrase in low for phrase in live_phrases):
        return True

    return bool(re.search(
        r"\b(what|who|when|where|how)\b.*\b("
        r"president|prime minister|minister|governor|ceo|"
        r"weather|temperature|news|score|price|rate|exchange"
        r")\b",
        low,
    ))


def format_rag_context(results: list[dict[str, str]]) -> str:
    if not results:
        return "No live web results were returned."
    stamp = datetime.now().strftime("%d %B %Y, %I:%M %p")
    lines = [f"DuckDuckGo live web search results retrieved at {stamp}:"]
    for idx, item in enumerate(results, start=1):
        lines.append(f"[{idx}] {item['title']}: {item['snippet']} ({item['url']})")
    return "\n".join(lines)
