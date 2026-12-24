#!/usr/bin/env python3
"""Find new or replaced COGs upstream and rebuild the catalog when there are any.

The change signal is a listing diff. Listing the io-10m-annual-lulc bucket is
about 6,700 objects in 7 pages, anonymously, in a few seconds. The listing the
published catalog was built from is kept in this mirror's bucket at
<public_base>/sync/listing.parquet, beside the checksum table at
<public_base>/sync/checksums.parquet. This script compares the two listings
on (key, size, ETag):

* no difference: prints "unchanged", writes changed=false to $GITHUB_OUTPUT
  and stops. Nothing is hashed, rebuilt or published.
* a difference: hashes only the new and replaced COGs (tools/checksums.py),
  fetches the publisher's STAC items (tools/fetch_stac.py), rebuilds the items
  (tools/build_items.py), rebuilds the overview of every year that changed
  (tools/make_overview.py), writes the tree (tools/assemble.py), renders a new
  thumbnail when the newest year changed, writes work/sync/diff.json, and
  writes changed=true and years=<changed years>.

A new year shows as about 760 added keys named <tile>_<year>.tif. Its
collection-level pieces (subcatalog, overview asset, the styles' newest year)
are all derived from the items, so it needs no code change.

Publishing is a separate step (tools/publish.py, then tools/publish_state.py),
so a failed build never reaches the bucket.

Run: .venv/bin/python tools/sync.py [--force]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CHECKSUMS, COLL, LISTING, PUBLIC_BASE, ROOT, STAC_ITEMS, WORK  # noqa: E402

STATE = f"{PUBLIC_BASE}/sync"
PREVIOUS = WORK / "sync" / "previous-listing.parquet"
DIFF = WORK / "sync" / "diff.json"
TOOLS = Path(__file__).resolve().parent
YEAR_RE = re.compile(r"^\d{2}[C-X]_(\d{4})\.tif$")


def run(script: str, *args: str) -> None:
    print(f"\n--- {script} {' '.join(args)}", flush=True)
    subprocess.run([sys.executable, str(TOOLS / script), *args], check=True, cwd=ROOT)


def download(url: str, dest: Path) -> bool:
    """Fetch URL to DEST. False when it does not exist yet."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(url, timeout=300) as resp:
            dest.write_bytes(resp.read())
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False
        raise
    return True


def fetch_previous() -> bool:
    return download(f"{STATE}/listing.parquet", PREVIOUS)


def fetch_checksums() -> bool:
    return download(f"{STATE}/checksums.parquet", CHECKSUMS)


def signature(path: Path) -> dict[str, tuple[int, str]]:
    rows = pq.read_table(path, columns=["key", "size", "etag"]).to_pylist()
    return {r["key"]: (r["size"], r["etag"]) for r in rows}


def year_of(key: str) -> int | None:
    m = YEAR_RE.match(key)
    return int(m[1]) if m else None


def diff(old: dict, new: dict) -> dict:
    added = sorted(new.keys() - old.keys())
    removed = sorted(old.keys() - new.keys())
    changed = sorted(k for k in new.keys() & old.keys() if new[k] != old[k])
    old_years = {year_of(k) for k in old} - {None}
    new_years = {year_of(k) for k in new} - {None}
    touched = {year_of(k) for k in added + removed + changed} - {None}
    return {
        "added": len(added), "removed": len(removed), "changed": len(changed),
        "new_years": sorted(new_years - old_years),
        "removed_years": sorted(old_years - new_years),
        "years": sorted(touched & new_years),
        "sample_added": added[:50], "sample_removed": removed[:50],
        "sample_changed": changed[:50],
    }


def output(**values: str) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as fh:
            for k, v in values.items():
                fh.write(f"{k}={v}\n")


def rebuild(years: list[int], thumbnail: int | None) -> None:
    if not CHECKSUMS.exists():
        fetch_checksums()
    run("checksums.py", str(LISTING), str(CHECKSUMS))
    run("fetch_stac.py", str(STAC_ITEMS))
    run("build_items.py")
    for year in years:
        run("make_overview.py", str(year), str(COLL / "overviews" / f"io-lulc-{year}-overview.tif"))
    # before assemble.py, which records the thumbnail's size and checksum
    if thumbnail is not None:
        # named explicitly: in a fresh checkout only the rebuilt overviews are
        # local, and make_thumbnail.py reads any other year from the bucket
        run("make_thumbnail.py", str(thumbnail))
    run("assemble.py")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true",
                        help="rebuild even when the listing is unchanged")
    args = parser.parse_args()

    LISTING.parent.mkdir(parents=True, exist_ok=True)
    run("listing.py", str(LISTING))
    new = signature(LISTING)
    if fetch_previous():
        old = signature(PREVIOUS)
        report = diff(old, new)
    else:
        old = {}
        report = diff(old, new)
        report["note"] = "no state in the bucket yet"
    DIFF.parent.mkdir(parents=True, exist_ok=True)
    DIFF.write_text(json.dumps(report, indent=1))
    moved = report["added"] + report["removed"] + report["changed"]
    print(f"\nlisting diff: {report['added']} added, {report['removed']} removed, "
          f"{report['changed']} changed; new years: {report['new_years'] or 'none'}")
    if not moved and not args.force:
        print("unchanged: nothing to rebuild")
        output(changed="false")
        return 0

    # Only the years with new or replaced tiles get a new overview. The
    # tracked collection.json keeps the overview assets of the other years.
    years = report["years"]
    # The thumbnail shows the newest year: re-render it when that year's
    # tiles changed, or when the newest year itself changed (a new year, or
    # a withdrawn one).
    new_years = sorted({year_of(k) for k in new} - {None})
    old_years = sorted({year_of(k) for k in old} - {None})
    newest_moved = bool(new_years) and (not old_years or old_years[-1] != new_years[-1])
    thumbnail = new_years[-1] if new_years and (new_years[-1] in years or newest_moved) else None
    rebuild(years, thumbnail)
    output(changed="true", years=",".join(str(y) for y in years))
    print("\nrebuilt; publish with tools/publish.py, then tools/publish_state.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
