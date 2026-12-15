"""Extract trustworthy publisher publication dates from Hespress article pages."""
import json
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from bs4 import BeautifulSoup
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


def extract_published_at_from_html(raw_html):
    """Extract publisher dates while avoiding modified dates and article-body dates."""
    soup = BeautifulSoup(raw_html or "", "html.parser")

    # Explicit publication metadata only; modified timestamps are intentionally ignored.
    meta_selectors = [
        'meta[property="article:published_time"]',
        'meta[property="og:published_time"]',
        'meta[itemprop="datePublished"]',
        'meta[name="datePublished"]',
        'meta[name="pubdate"]',
        'meta[name="publishdate"]',
    ]
    for selector in meta_selectors:
        for node in soup.select(selector):
            value = _clean_date(node.get("content") or node.get("datetime"))
            if value:
                return value

    # JSON-LD datePublished, including @graph and nested objects.
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            payload = json.loads(script.string or script.get_text())
        except (json.JSONDecodeError, TypeError):
            continue
        for candidate in _jsonld_dates(payload):
            value = _clean_date(candidate)
            if value:
                return value

    # Semantic publication date elements.
    for selector in ('time[datetime]', '[itemprop="datePublished"][datetime]'):
        for node in soup.select(selector):
            value = _clean_date(node.get("datetime"))
            if value:
                return value

    # Visible date labels: deliberately narrow selectors, not arbitrary page text.
    visible_selectors = [
        ".post-date", ".article-date", ".entry-date", ".publication-date",
        ".published-date", ".date-publication", ".post-meta time",
        ".article-meta time", ".article-info time", "[class*='publish-date']",
        "[class*='post-date']", "[class*='article-date']",
        "[itemprop='datePublished']", "time",
    ]
    seen = set()
    for selector in visible_selectors:
        for node in soup.select(selector):
            candidate = node.get_text(" ", strip=True)
            if candidate and candidate not in seen:
                seen.add(candidate)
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



def extract_article_title_from_html(raw_html):
    """Extract the publisher's actual article headline, not listing-card body text."""
    soup = BeautifulSoup(raw_html or "", "html.parser")

    # Hespress article H1 is the primary source of the displayed headline.
    for selector in (
        "article h1", "main h1", "h1.entry-title", "h1.post-title",
        "h1.article-title", "h1",
    ):
        for node in soup.select(selector):
            title = re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()
            if len(title) >= 8:
                return title

    # Metadata and structured data are fallbacks if the visible H1 is absent.
    for selector in (
        'meta[property="og:title"]',
        'meta[name="twitter:title"]',
        'meta[name="title"]',
    ):
        node = soup.select_one(selector)
        if node and node.get("content"):
            title = re.sub(r"\s+", " ", node["content"]).strip()
            if len(title) >= 8:
                return title

    def headlines(node):
        found = []
        if isinstance(node, dict):
            if node.get("headline"):
                found.append(node["headline"])
            for value in node.values():
                found.extend(headlines(value))
        elif isinstance(node, list):
            for value in node:
                found.extend(headlines(value))
        return found

    for script in soup.select('script[type="application/ld+json"]'):
        try:
            payload = json.loads(script.string or script.get_text())
        except (json.JSONDecodeError, TypeError):
            continue
        for candidate in headlines(payload):
            title = re.sub(r"\s+", " ", str(candidate)).strip()
            if len(title) >= 8:
                return title
    return None


def is_suspicious_article_title(title, summary):
    """Detect long listing excerpts copied into the title field."""
    title = re.sub(r"\s+", " ", str(title or "")).strip()
    summary = re.sub(r"\s+", " ", str(summary or "")).strip()
    return len(title) >= 200 and bool(summary) and summary.startswith(title[:100])



def should_preserve_official_title(existing_title_source, incoming_title, incoming_summary):
    """Avoid replacing a repaired publisher headline with a stale listing excerpt."""
    return bool(existing_title_source) and is_suspicious_article_title(
        incoming_title, incoming_summary
    )


def extract_article_title(url, timeout=10):
    """Fetch the official Hespress headline for a known Hespress article URL."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {"hespress.com", "www.hespress.com"}:
        return None
    try:
        request = Request(url, headers=HEADERS)
        with urlopen(request, timeout=timeout) as response:
            raw_html = response.read(3_000_000).decode("utf-8", errors="replace")
        return extract_article_title_from_html(raw_html)
    except Exception:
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
