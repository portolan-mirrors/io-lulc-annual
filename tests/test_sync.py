#!/usr/bin/env python3
"""Offline tests of the change detection in tools/sync.py.

Small listing fixtures and a stubbed rebuild, no network.
Run: .venv/bin/python tests/test_sync.py   (needs pyarrow)
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import pyarrow as pa  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

import sync  # noqa: E402

BASE = [("01C_2024.tif", 10, "e1"), ("18T_2024.tif", 20, "e2"), ("io-10m-annual-lulc.ndjson", 5, "e3")]
failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
        print(f"FAIL  {msg}")


def write_listing(path: Path, rows) -> None:
    pq.write_table(pa.Table.from_pylist(
        [{"key": k, "size": s, "etag": e, "last_modified": "2026-01-01T00:00:00Z"} for k, s, e in rows]), path)


def run_main(tmp: Path, old, new, argv=()):
    listing, previous = tmp / "listing.parquet", tmp / "previous.parquet"
    out = tmp / "gh-output"
    out.write_text("")
    steps = []

    def fake_run(script, *args):
        steps.append((script, args))
        if script == "listing.py":
            write_listing(listing, new)

    def fake_previous():
        if old is None:
            return False
        write_listing(previous, old)
        return True

    sync.run, sync.fetch_previous = fake_run, fake_previous
    sync.fetch_checksums = lambda: False
    sync.LISTING, sync.PREVIOUS, sync.DIFF = listing, previous, tmp / "diff.json"
    sync.CHECKSUMS = tmp / "checksums.parquet"
    os.environ["GITHUB_OUTPUT"] = str(out)
    sys.argv = ["sync.py", *argv]
    rc = sync.main()
    return rc, [s for s, _ in steps], steps, out.read_text(), json.loads((tmp / "diff.json").read_text())


with tempfile.TemporaryDirectory() as d:
    tmp = Path(d)
    rc, names, _, out, report = run_main(tmp, BASE, BASE)
    check(rc == 0 and "changed=false" in out, "unchanged listing reports changed=false")
    check(names == ["listing.py"], f"unchanged listing rebuilds nothing: {names}")

    rc, names, _, out, report = run_main(tmp, BASE, BASE, ["--force"])
    check("changed=true" in out and "assemble.py" in names, "--force rebuilds")
    check("make_overview.py" not in names, "--force with nothing changed builds no overview")

    new_year = BASE + [("01C_2026.tif", 11, "f1"), ("18T_2026.tif", 21, "f2")]
    rc, names, steps, out, report = run_main(tmp, BASE, new_year)
    check(report["new_years"] == [2026] and report["added"] == 2, f"new year detected: {report}")
    check("changed=true" in out and "years=2026" in out, f"outputs: {out!r}")
    overviews = [a for s, a in steps if s == "make_overview.py"]
    check(len(overviews) == 1 and overviews[0][0] == "2026", f"one overview for 2026: {overviews}")
    check([a for s_, a in steps if s_ == "make_thumbnail.py"] == [("2026",)],
          "a new newest year re-renders the thumbnail from that year")
    order = [n for n in names if n != "make_overview.py"]
    check(order == ["listing.py", "checksums.py", "fetch_stac.py", "build_items.py",
                    "make_thumbnail.py", "assemble.py"], f"step order: {order}")
    check(names.index("make_overview.py") < names.index("make_thumbnail.py"),
          "the overview is built before the thumbnail renders it")

    replaced = [("01C_2024.tif", 10, "e9")] + BASE[1:]
    rc, names, steps, out, report = run_main(tmp, BASE, replaced)
    check(report["changed"] == 1 and report["years"] == [2024], f"replaced tile: {report}")

    rc, names, steps, out, report = run_main(tmp, BASE, BASE[:2])
    check(report["removed"] == 1 and report["years"] == [], "a removed non-COG touches no year")
    check("make_thumbnail.py" not in names, "a removed non-COG keeps the thumbnail")

    older = [("01C_2023.tif", 9, "d1")] + BASE
    rc, names, steps, out, report = run_main(tmp, older, [("01C_2023.tif", 9, "d1")])
    check(report["removed_years"] == [2024] and report["years"] == [],
          f"a withdrawn year is reported: {report}")
    thumbs = [a for s_, a in steps if s_ == "make_thumbnail.py"]
    check(thumbs == [("2023",)] and "make_overview.py" not in names,
          f"a withdrawn newest year re-renders the thumbnail from 2023: {thumbs}")

    # a fresh checkout has no work/: it must exist before listing.py writes
    nested = tmp / "fresh" / "work" / "listing.parquet"
    seen = []

    def strict_run(script, *args):
        if script == "listing.py":
            seen.append(nested.parent.is_dir())
            write_listing(nested, BASE)

    sync.run, sync.LISTING = strict_run, nested
    sync.main()
    check(seen == [True], "work/ is created before listing.py runs")

    rc, names, steps, out, report = run_main(tmp, None, BASE)
    check("changed=true" in out and report["added"] == 3, "no state yet: everything is new")

if failures:
    raise SystemExit(f"{len(failures)} failure(s)")
print("OK: sync tests passed")
