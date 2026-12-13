#!/usr/bin/env python3
"""Export the Telegram digest buffer to a durable ATLAS archive.

This script is intentionally separate from hespress_ar_bot.py. It only reads
articles_du_jour_ar.json and writes atlas_articles_ar.json.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "articles_du_jour_ar.json"
DEST = ROOT / "atlas_articles_ar.json"
MAX_ITEMS = 5000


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
        }
        previous = by_url.get(url)
        if previous:
            previous["archived_at"] = previous.get("archived_at", exported_at)
            for key, value in normalized.items():
                if value:
                    previous[key] = value
        else:
            normalized["archived_at"] = exported_at
            by_url[url] = normalized
            added += 1

    result = sorted(
        by_url.values(),
        key=lambda item: item.get("archived_at", ""),
        reverse=True,
    )[:MAX_ITEMS]

    DEST.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"ATLAS archive: {added} nouvel(aux) article(s), {len(result)} au total.")


if __name__ == "__main__":
    main()
