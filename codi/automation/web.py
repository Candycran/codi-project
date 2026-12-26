"""Web search and URL opening (DuckDuckGo Instant Answer API, no API key)."""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
import webbrowser
from typing import Any

from . import result

UA = "Mozilla/5.0 (Codi Assistant)"


def _instant_answer(query: str) -> str:
    url = "https://api.duckduckgo.com/?" + urllib.parse.urlencode(
        {"q": query, "format": "json", "no_html": 1, "skip_disambig": 1}
    )
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=7) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception:
        return ""
    for key in ("AbstractText", "Answer", "Definition"):
        value = str(data.get(key) or "").strip()
        if value:
            return re.sub(r"\s+", " ", value)[:400]
    related = data.get("RelatedTopics") or []
    for item in related:
        if isinstance(item, dict) and item.get("Text"):
            return str(item["Text"])[:400]
    return ""


def web_search(query: str, ctx: dict[str, Any]) -> dict[str, Any]:
    query = query.strip().strip("\"'")
    if not query:
        return result("web.search", False, "Tell me what to search for.")
    search_url = "https://duckduckgo.com/?q=" + urllib.parse.quote_plus(query)
    opened = False
    if ctx.get("config") and ctx["config"].get("open_search_results", False):
        try:
            opened = webbrowser.open(search_url)
        except Exception:
            opened = False
    answer = _instant_answer(query)
    if answer:
        message = f"Here is what I found about {query}: {answer}"
        if opened:
            message += " I also opened the search results in your browser."
    else:
        message = f'I could not fetch a quick answer for "{query}". '
        message += "I opened the search results in your browser." if opened else f"Search link: {search_url}"
    return result("web.search", True, message, query=query, url=search_url, opened=bool(opened), answer=answer)


def open_url(raw: str) -> dict[str, Any]:
    value = raw.strip().strip("\"'")
    # Block control characters, whitespace and very long URLs so spoken text can
    # never smuggle extra arguments or shell-like fragments into a browser command.
    if re.search(r"[\x00-\x1f\x7f\s]", value) or len(value) > 2048:
        return result("web.open", False, f"{raw} is not a valid web address.")
    if not re.match(r"^https?://", value, re.I):
        value = "https://" + value
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return result("web.open", False, f"{raw} is not a valid web address.")
    try:
        opened = webbrowser.open(value)
    except Exception:
        opened = False
    pretty = parsed.netloc.replace("www.", "")
    if opened:
        return result("web.open", True, f"Opened {pretty} in your browser.", url=value)
    return result("web.open", False, f"I could not open a browser here. The address is {value}.", url=value)


def handle(text: str, ctx: dict[str, Any]) -> dict[str, Any] | None:
    clean = text.strip()
    m = re.match(r"^(?:search(?:\s+the\s+web)?|web\s+search|look\s+up|google)\s+(?:for\s+)?(.+)$", clean, re.I)
    if m:
        return web_search(m.group(1), ctx)
    m = re.match(r"^search\s+(?:for\s+)?(.+)$", clean, re.I)
    if m and not re.search(r"\bfiles?\b", m.group(1), re.I):
        return web_search(m.group(1), ctx)
    m = re.match(
        r"^(?:open|go\s+to|visit)\s+((?:https?://|www\.)\S+|[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|org|net|io|dev|ai|edu|gov|co|app)(?:/\S*)?)$",
        clean,
        re.I,
    )
    if m:
        return open_url(m.group(1))
    return None
