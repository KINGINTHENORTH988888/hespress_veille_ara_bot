"""Extract publisher publication dates from article HTML metadata."""
import json
import re
from datetime import datetime
from email.utils import parsedate_to_datetime

import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; ATLAS-Monitor/1.0)",
    "Accept-Language": "ar,fr;q=0.9,en;q=0.8",
}
META_SELECTORS = [
    'meta[property="article:published_time"]',
    'meta[property="og:published_time"]',
    'meta[itemprop="datePublished"]',
    'meta[name="datePublished"]',
    'meta[name="pubdate"]',
    'meta[name="publishdate"]',
    'meta[name="date"]',
]


def _clean_date(value):
    if not value:
        return None
    value = str(value).strip()
    if not value:
        return None
    value = re.sub(r"\\s+", " ", value)
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.isoformat()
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
            value = node.get(key)
            if value:
                found.append(value)
        for value in node.values():
            found.extend(_jsonld_dates(value))
    elif isinstance(node, list):
        for value in node:
            found.extend(_jsonld_dates(value))
    return found


def extract_published_at_from_html(raw_html):
    soup = BeautifulSoup(raw_html or "", "html.parser")

    for selector in META_SELECTORS:
        tag = soup.select_one(selector)
        if tag:
            value = _clean_date(tag.get("content") or tag.get("datetime"))
            if value:
                return value

    jsonld_dates = []
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            jsonld_dates.extend(_jsonld_dates(json.loads(script.string or script.get_text())))
        except (json.JSONDecodeError, TypeError):
            continue
    for candidate in jsonld_dates:
        value = _clean_date(candidate)
        if value:
            return value

    for tag in soup.select("time[datetime], [itemprop='datePublished'][datetime]"):
        value = _clean_date(tag.get("datetime"))
        if value:
            return value
    return None


def extract_published_at(url, timeout=10):
    try:
        response = requests.get(url, headers=HEADERS, timeout=timeout)
        response.raise_for_status()
        return extract_published_at_from_html(response.text)
    except requests.RequestException:
        return None
