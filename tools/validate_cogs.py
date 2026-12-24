"""Spot-check that a sample of upstream tiles are valid COGs (rio cogeo validate).

Takes one tile per year from tiles spread over the grid, plus any keys given
on the command line, and runs rio-cogeo's validator on each over HTTPS. It
reads only headers. Exits 1 if any tile is not a valid COG, or if there is no
tile to check.

Usage: python tools/validate_cogs.py [KEY ...]
"""

from __future__ import annotations

import sys
from pathlib import Path

import pyarrow.parquet as pq
from rio_cogeo.cogeo import cog_validate

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import LISTING, UPSTREAM_HTTPS  # noqa: E402

SAMPLE_TILES = ["01C", "18T", "31U", "37M", "50R", "60W"]


def sample() -> list[str]:
    """One tile per year, rotating through SAMPLE_TILES, falling back to any tile."""
    keys = {r["key"] for r in pq.read_table(LISTING).to_pylist() if r["key"].endswith(".tif")}
    years = sorted({k[4:8] for k in keys})
    out = []
    for i, year in enumerate(years):
        prefs = SAMPLE_TILES[i % len(SAMPLE_TILES):] + SAMPLE_TILES[:i % len(SAMPLE_TILES)]
        key = next((f"{t}_{year}.tif" for t in prefs if f"{t}_{year}.tif" in keys),
                   min(k for k in keys if k[4:8] == year))
        out.append(key)
    return out


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    keys = sample() + [k for k in argv if k not in sample()]
    if not keys:
        print("no tiles to validate", file=sys.stderr)
        return 1
    bad = 0
    for key in keys:
        valid, errors, warnings = cog_validate(f"{UPSTREAM_HTTPS}/{key}", quiet=True)
        print(f"{'ok  ' if valid else 'FAIL'}  {key}  errors={errors} warnings={warnings}")
        bad += not valid
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
