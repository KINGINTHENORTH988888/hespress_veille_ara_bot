"""Extract publisher publication dates from article HTML metadata using stdlib only."""
import json
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.request import Request, urlopen

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; ATLAS-Monitor/1.0)",
    "Accept-Language": "ar,fr;q=0.9,en;q=0.8",
}
META_KEYS = {
    "article:published_time", "og:published_time", "datepublished",
    "pubdate", "publishdate", "date",
}


def _clean_date(value):
    if not value:
        return None
    value = re.sub(r"\\s+", " ", str(value).strip())
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).isoformat()
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(value).isoformat()
    except (TypeError, ValueError, OverflowError):
        return value if re.match(r"^\\d{4}-\\d{2}-\\d{2}", value) else None


def _jsonld_dates(node):
    found = []
    if isinstance(node, dict):
        for key in ("datePublished", "dateCreated"):
            if node.get(key):
                found.append(node[key])
        for value in node.values():
            found.extend(_jsonld_dates(value))
    elif isinstance(node, list):
        for value in node:
            found.extend(_jsonld_dates(value))
    return found


class _ArticleDateParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta_dates = []
        self.time_dates = []
        self.jsonld = []
        self._in_jsonld = False
        self._script_parts = []

    def handle_starttag(self, tag, attrs):
        attrs = {key.lower(): value for key, value in attrs if key}
        if tag.lower() == "meta":
            key = (attrs.get("property") or attrs.get("name") or attrs.get("itemprop") or "").lower()
            if key in META_KEYS and attrs.get("content"):
                self.meta_dates.append(attrs["content"])
        if tag.lower() == "time" or attrs.get("itemprop") == "datePublished":
            if attrs.get("datetime"):
                self.time_dates.append(attrs["datetime"])
        if tag.lower() == "script" and "ld+json" in (attrs.get("type") or "").lower():
            self._in_jsonld = True
            self._script_parts = []

    def handle_data(self, data):
        if self._in_jsonld:
            self._script_parts.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self._in_jsonld:
            self.jsonld.append("".join(self._script_parts))
            self._script_parts = []
            self._in_jsonld = False


def extract_published_at_from_html(raw_html):
    parser = _ArticleDateParser()
    parser.feed(raw_html or "")
    for candidate in parser.meta_dates:
        value = _clean_date(candidate)
        if value:
            return value
    for script in parser.jsonld:
        try:
            for candidate in _jsonld_dates(json.loads(script)):
                value = _clean_date(candidate)
                if value:
                    return value
        except (json.JSONDecodeError, TypeError):
            continue
    for candidate in parser.time_dates:
        value = _clean_date(candidate)
        if value:
            return value
    return None


def extract_published_at(url, timeout=10):
    try:
        request = Request(url, headers=HEADERS)
        with urlopen(request, timeout=timeout) as response:
            raw_html = response.read(2_000_000).decode("utf-8", errors="replace")
        return extract_published_at_from_html(raw_html)
    except Exception:
        return None
