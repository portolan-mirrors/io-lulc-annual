"""Spot-check that a sample of upstream tiles are valid COGs (rio cogeo validate).

Takes one tile per year from tiles spread over the grid, plus any keys given
on the command line, and runs rio-cogeo's validator on each over HTTPS. It
reads only headers. Exits 1 if any tile is not a valid COG.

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
    keys = {r["key"] for r in pq.read_table(LISTING).to_pylist()}
    years = sorted({k[4:8] for k in keys if k.endswith(".tif")})
    out = []
    for i, year in enumerate(years):
        key = f"{SAMPLE_TILES[i % len(SAMPLE_TILES)]}_{year}.tif"
        if key in keys:
            out.append(key)
    return out


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    bad = 0
    for key in argv or sample():
        valid, errors, warnings = cog_validate(f"{UPSTREAM_HTTPS}/{key}", quiet=True)
        print(f"{'ok  ' if valid else 'FAIL'}  {key}  errors={errors} warnings={warnings}")
        bad += not valid
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
