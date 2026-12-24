"""Page through Impact Observatory's own STAC API and save every item.

The publisher's STAC API (stac-fastapi) at
https://api.impactobservatory.com/stac-aws/ lists one item per tile and year,
with the asset href in the public io-10m-annual-lulc bucket, the projection
fields, and a classification:classes legend. build_items.py reads this file.

Usage: python tools/fetch_stac.py OUT.ndjson
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request

API = "https://api.impactobservatory.com/stac-aws"
COLLECTION = "io-10m-annual-lulc"
PAGE = 500


def get(url: str) -> dict:
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "portolan-mirror-sync"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.load(resp)
        except Exception as exc:  # retry transient API errors
            if attempt == 5:
                raise
            print(f"retry {attempt + 1} after {exc}", file=sys.stderr)
            time.sleep(2 ** attempt)
    raise AssertionError


def fetch_collection() -> dict:
    return get(f"{API}/collections/{COLLECTION}")


def fetch_items() -> list[dict]:
    url = f"{API}/collections/{COLLECTION}/items?limit={PAGE}"
    items: dict[str, dict] = {}
    while url:
        page = get(url)
        for feat in page.get("features", []):
            items[feat["id"]] = feat
        url = next((link["href"] for link in page.get("links", [])
                    if link.get("rel") == "next"), None)
    return [items[k] for k in sorted(items)]


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    items = fetch_items()
    with open(argv[0], "w") as fh:
        for item in items:
            fh.write(json.dumps(item, separators=(",", ":")) + "\n")
    print(f"{len(items)} items from {API}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
