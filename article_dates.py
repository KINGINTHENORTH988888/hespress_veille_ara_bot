"""Extract trustworthy publisher publication dates from Hespress article pages."""
import json
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urlparse
from urllib.request import Request, urlopen

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
    "Accept-Language": "ar-MA,ar;q=0.9,fr;q=0.8,en;q=0.7",
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
}
META_KEYS = {
    "article:published_time", "og:published_time", "datepublished",
    "pubdate", "publishdate", "date",
}
ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
MONTHS = {
    "يناير": 1, "janvier": 1, "january": 1,
    "فبراير": 2, "فبرائر": 2, "février": 2, "fevrier": 2, "february": 2,
    "مارس": 3, "mars": 3,
    "أبريل": 4, "ابريل": 4, "أبريل": 4, "avril": 4, "april": 4,
    "ماي": 5, "مايو": 5, "mai": 5, "may": 5,
    "يونيو": 6, "juin": 6, "june": 6,
    "يوليو": 7, "يوليوز": 7, "juillet": 7, "july": 7,
    "غشت": 8, "أغسطس": 8, "اغسطس": 8, "août": 8, "aout": 8, "august": 8,
    "شتنبر": 9, "سبتمبر": 9, "شتتمبر": 9, "septembre": 9, "september": 9,
    "أكتوبر": 10, "اكتوبر": 10, "أكتوبر": 10, "octobre": 10, "october": 10,
    "نونبر": 11, "نوفمبر": 11, "novembre": 11, "november": 11,
    "دجنبر": 12, "ديسمبر": 12, "ديسمبر": 12, "دجنبر": 12, "décembre": 12, "decembre": 12, "december": 12,
}


def _parse_localized_date(value):
    value = re.sub(r"\s+", " ", str(value).translate(ARABIC_DIGITS).strip())
    # Day first: 14 دجنبر 2026, 14 ديسمبر 2026 - 12:30
    month_pattern = "|".join(sorted((re.escape(k) for k in MONTHS), key=len, reverse=True))
    match = re.search(rf"(?<!\d)(\d{{1,2}})\s+({month_pattern})\s+(\d{{4}})(?:\s*[-،،|،]?\s*(\d{{1,2}}):(\d{{2}}))?", value, re.I)
    if match:
        day, month_name, year, hour, minute = match.groups()
        month = MONTHS[month_name.lower()]
        try:
            parsed = datetime(int(year), month, int(day), int(hour or 0), int(minute or 0))
            return parsed.isoformat()
        except ValueError:
            return None
    # Numeric date: 2026/12/14 or 14/12/2026
    match = re.search(r"(?<!\d)(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T](\d{1,2}):(\d{2}))?", value)
    if match:
        year, month, day, hour, minute = match.groups()
        try:
            return datetime(int(year), int(month), int(day), int(hour or 0), int(minute or 0)).isoformat()
        except ValueError:
            return None
    match = re.search(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})(?:\s+(\d{1,2}):(\d{2}))?", value)
    if match:
        day, month, year, hour, minute = match.groups()
        try:
            return datetime(int(year), int(month), int(day), int(hour or 0), int(minute or 0)).isoformat()
        except ValueError:
            return None
    return None


def _clean_date(value):
    if not value:
        return None
    value = re.sub(r"\s+", " ", str(value).strip())
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).isoformat()
    except ValueError:
        pass
    try:
        return parsedate_to_datetime(value).isoformat()
    except (TypeError, ValueError, OverflowError):
        pass
    return _parse_localized_date(value)


def _jsonld_dates(node):
    found = []
    if isinstance(node, dict):
        # datePublished is authoritative; dateCreated is deliberately excluded
        # because it can describe record creation rather than publication.
        if node.get("datePublished"):
            found.append(node["datePublished"])
        for value in node.values():
            found.extend(_jsonld_dates(value))
    elif isinstance(node, list):
        for value in node:
            found.extend(_jsonld_dates(value))
    return found


class _ArticleDateParser(HTMLParser):
    DATE_HINTS = ("date", "time", "publish", "posted", "entry-date")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta_dates = []
        self.time_dates = []
        self.visible_dates = []
        self.jsonld = []
        self._in_jsonld = False
        self._script_parts = []
        self._date_stack = []

    def handle_starttag(self, tag, attrs):
        attrs = {key.lower(): value for key, value in attrs if key}
        classes = " ".join(attrs.get("class", "").split()).lower()
        identity = (attrs.get("id") or "").lower()
        itemprop = (attrs.get("itemprop") or "").lower()
        if tag.lower() == "meta":
            key = (attrs.get("property") or attrs.get("name") or itemprop or "").lower()
            if key in META_KEYS and attrs.get("content"):
                self.meta_dates.append(attrs["content"])
        if tag.lower() == "time" or itemprop == "datepublished":
            if attrs.get("datetime"):
                self.time_dates.append(attrs["datetime"])
        is_date_element = (
            tag.lower() == "time" or itemprop == "datepublished"
            or any(hint in classes for hint in self.DATE_HINTS)
            or any(hint in identity for hint in self.DATE_HINTS)
        )
        self._date_stack.append((tag.lower(), is_date_element or (self._date_stack[-1][1] if self._date_stack else False)))
        if tag.lower() == "script" and "ld+json" in (attrs.get("type") or "").lower():
            self._in_jsonld = True
            self._script_parts = []

    def handle_data(self, data):
        if self._in_jsonld:
            self._script_parts.append(data)
        if self._date_stack and self._date_stack[-1][1]:
            self.visible_dates.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self._in_jsonld:
            self.jsonld.append("".join(self._script_parts))
            self._script_parts = []
            self._in_jsonld = False
        for index in range(len(self._date_stack) - 1, -1, -1):
            if self._date_stack[index][0] == tag.lower():
                del self._date_stack[index:]
                break


def extract_published_at_from_html(raw_html):
    parser = _ArticleDateParser()
    parser.feed(raw_html or "")
    # Prefer machine-readable publisher metadata over visible date labels.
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
    for candidate in parser.visible_dates:
        value = _clean_date(candidate)
        if value:
            return value
    return None


def _extract_wordpress_api_date(url, timeout=8):
    """Last-resort publisher API lookup, if Hespress exposes its WordPress endpoint."""
    slug = urlparse(url).path.rstrip("/").split("/")[-1]
    slug = re.sub(r"-\d+\.html$", "", slug)
    if not slug:
        return None
    api_url = "https://www.hespress.com/wp-json/wp/v2/posts?slug=" + slug
    try:
        request = Request(api_url, headers=HEADERS)
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read(1_000_000).decode("utf-8", errors="replace"))
        if isinstance(payload, list) and payload:
            # WordPress date/date_gmt are publisher-side post timestamps.
            post = payload[0]
            return _clean_date(post.get("date_gmt") or post.get("date"))
    except Exception:
        return None
    return None


def extract_published_at(url, timeout=10):
    try:
        request = Request(url, headers=HEADERS)
        with urlopen(request, timeout=timeout) as response:
            raw_html = response.read(3_000_000).decode("utf-8", errors="replace")
        published = extract_published_at_from_html(raw_html)
        if published:
            return published
    except Exception:
        pass
    return _extract_wordpress_api_date(url, timeout=min(timeout, 8))
