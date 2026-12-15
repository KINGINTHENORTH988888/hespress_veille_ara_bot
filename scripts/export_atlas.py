#!/usr/bin/env python3
"""Export the Telegram digest buffer to a durable ATLAS archive.

This script is intentionally separate from hespress_ar_bot.py. It only reads
articles_du_jour_ar.json and writes atlas_articles_ar.json.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from article_dates import extract_article_title, extract_published_at, is_suspicious_article_title, should_preserve_official_title

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "articles_du_jour_ar.json"
DEST = ROOT / "atlas_articles_ar.json"
MAX_ITEMS = 5000
DATE_LOOKUP_VERSION = "3"
TITLE_LOOKUP_VERSION = "1"


def read_json(path, default):
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError):
        return default


def main():
    current = read_json(SOURCE, [])
    if not isinstance(current, list):
        raise SystemExit("Le tampon source n'est pas une liste JSON valide.")

    archive = read_json(DEST, [])
    if not isinstance(archive, list):
        archive = []

    by_url = {}
    for item in archive:
        if isinstance(item, dict) and item.get("url"):
            by_url[item["url"]] = item

    exported_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    added = 0
    for item in current:
        if not isinstance(item, dict):
            continue
        url = (item.get("url") or "").strip()
        if not url:
            continue
        normalized = {
            "source": "Hespress",
            "language": "ar",
            "heure": item.get("heure", ""),
            "axe": item.get("axe", ""),
            "mot_cle": item.get("mot_cle", ""),
            "titre": item.get("titre", ""),
            "resume": item.get("resume", ""),
            "url": url,
            "date_published": item.get("date_published") or item.get("published_at") or item.get("date"),
            "date_published_source": item.get("date_published_source") or ("hespress_article_page" if item.get("date_published") and item.get("date_lookup_attempted_at") else None),
            "date_lookup_method": item.get("date_lookup_method") or ("automated_html_or_publisher_api" if item.get("date_published") and item.get("date_lookup_attempted_at") else None),
        }
        previous = by_url.get(url)
        if previous:
            previous["archived_at"] = previous.get("archived_at", exported_at)
            for key, value in normalized.items():
                if not value:
                    continue
                if key == "titre" and should_preserve_official_title(
                    previous.get("title_source"), value, normalized.get("resume")
                ):
                    continue
                previous[key] = value
        else:
            normalized["archived_at"] = exported_at
            by_url[url] = normalized
            added += 1

    # Repair old listing excerpts that were mistakenly stored as article titles.
    title_retry_before = datetime.now(timezone.utc) - timedelta(days=7)
    title_candidates = []
    for item in by_url.values():
        if not is_suspicious_article_title(item.get("titre"), item.get("resume")):
            continue
        attempted = item.get("title_lookup_attempted_at")
        same_extractor = item.get("title_lookup_version") == TITLE_LOOKUP_VERSION
        if attempted and same_extractor:
            try:
                attempted_at = datetime.fromisoformat(attempted.replace("Z", "+00:00"))
                if attempted_at > title_retry_before:
                    continue
            except ValueError:
                pass
        title_candidates.append(item)
        if len(title_candidates) >= 60:
            break

    title_attempted_count = len(title_candidates)
    title_repaired_count = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            pool.submit(extract_article_title, item["url"]): item
            for item in title_candidates
        }
        for future in as_completed(futures):
            target = futures[future]
            target["title_lookup_attempted_at"] = exported_at
            target["title_lookup_version"] = TITLE_LOOKUP_VERSION
            try:
                official_title = future.result()
            except Exception:
                official_title = None
            if official_title and len(official_title) >= 8:
                target["titre"] = official_title
                target["title_source"] = "hespress_article_h1_or_metadata"
                title_repaired_count += 1

    # Backfill older archive entries in small batches. This recovers publisher dates
    # without ever treating archived_at (crawl time) as the publication date.
    retry_before = datetime.now(timezone.utc) - timedelta(days=7)
    missing = []
    for item in by_url.values():
        if item.get("date_published"):
            continue
        attempted = item.get("date_lookup_attempted_at")
        same_extractor = item.get("date_lookup_version") == DATE_LOOKUP_VERSION
        if attempted and same_extractor:
            try:
                attempted_at = datetime.fromisoformat(attempted.replace("Z", "+00:00"))
                if attempted_at > retry_before:
                    continue
            except ValueError:
                pass
        missing.append(item)
        if len(missing) >= 60:
            break

    attempted_count = len(missing)
    recovered_count = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(extract_published_at, item["url"]): item for item in missing}
        for future in as_completed(futures):
            target = futures[future]
            target["date_lookup_attempted_at"] = exported_at
            target["date_lookup_version"] = DATE_LOOKUP_VERSION
            try:
                published = future.result()
            except Exception:
                published = None
            if published:
                target["date_published"] = published
                target["date_published_source"] = "hespress_article_page"
                target["date_lookup_method"] = "automated_html_or_publisher_api"
                recovered_count += 1

    result = sorted(
        by_url.values(),
        key=lambda item: item.get("archived_at", ""),
        reverse=True,
    )[:MAX_ITEMS]

    DEST.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    dated_count = sum(1 for item in result if item.get("date_published"))
    print(
        f"ATLAS archive: {added} nouvel(aux) article(s), {len(result)} au total; "
        f"{title_repaired_count}/{title_attempted_count} titre(s) réparé(s); "
        f"{attempted_count} tentatives, {recovered_count} date(s) récupérée(s) "
        f"pendant ce passage; {dated_count} articles datés au total."
    )


if __name__ == "__main__":
    main()
