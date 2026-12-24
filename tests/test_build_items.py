#!/usr/bin/env python3
"""Offline tests of tools/build_items.py: antimeridian handling and the cross-checks.

Run: .venv/bin/python tests/test_build_items.py   (needs pyarrow and shapely)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import build_items  # noqa: E402

failures = []


def check(cond, msg):
    if not cond:
        failures.append(msg)
        print(f"FAIL  {msg}")


def poly(*ring):
    return {"type": "Polygon", "coordinates": [list(ring)]}


# a plain tile
g = poly([-78.4, 40.0], [-71.6, 40.0], [-71.6, 48.0], [-78.4, 48.0], [-78.4, 40.0])
check(build_items.normalize_geometry(g) is g, "a tile within ±180 is left alone")
check(build_items.stac_bbox(g) == [-78.4, 40.0, -71.6, 48.0], "plain bbox")

# the publisher's split footprint: bbox west > east
split = {"type": "MultiPolygon", "coordinates": [
    [[[180.0, 64.0], [174.0, 64.0], [172.7, 72.0], [180.0, 72.0], [180.0, 64.0]]],
    [[[-180.0, 64.0], [-180.0, 72.0], [-178.7, 72.0], [-179.0, 64.0], [-180.0, 64.0]]],
]}
check(build_items.stac_bbox(split) == [172.7, 64.0, -178.7, 72.0], "antimeridian bbox")

# a footprint that runs past -180 is split into two parts within ±180
past = poly([-182.3, -80.0], [-171.7, -80.0], [-171.7, -72.0], [-182.3, -72.0], [-182.3, -80.0])
norm = build_items.normalize_geometry(past)
lons = [pt[0] for part in norm["coordinates"] for pt in part[0]]
check(norm["type"] == "MultiPolygon" and len(norm["coordinates"]) == 2, "past -180 splits in two")
check(min(lons) >= -180 and max(lons) <= 180, "split parts stay within ±180")
bbox = build_items.stac_bbox(norm)
check(round(bbox[0], 6) == 177.7 and round(bbox[2], 6) == -171.7, f"split bbox {bbox}")


def stac(item_id, href):
    return {"id": item_id, "geometry": g, "assets": {"supercell": {"href": href, "roles": ["data"]}},
            "properties": {"datetime": "2024-01-01T00:00:00Z", "start_datetime": "2024-01-01T00:00:00Z",
                           "end_datetime": "2024-12-31T23:59:59.995000Z", "proj:epsg": 32618, "proj:bbox": [0, 0, 1, 1], "proj:shape": [1, 1],
                           "proj:transform": [10, 0, 0, 0, -10, 0, 0, 0, 1]}}


obj = {"key": "18T_2024.tif", "size": 5, "etag": "x", "last_modified": "2025-06-23T20:00:00Z"}
csum = {"18T_2024.tif": {"key": "18T_2024.tif", "size": 5, "etag": "x", "checksum": "1220ab"}}
for href in ("https://io-10m-annual-lulc.s3.us-west-2.amazonaws.com/18T_2024.tif",
             "https://s3.us-west-2.amazonaws.com/io-10m-annual-lulc/18T_2024.tif"):
    items = build_items.build([stac("18T-2024", href)], [obj], csum)
    a = items[0]["assets"]["data"]
    check(a["file:size"] == 5 and a["file:checksum"] == "1220ab", "size and checksum carried")
    check(items[0]["properties"]["proj:code"] == "EPSG:32618", "proj:epsg becomes proj:code")
    check(len(items[0]["properties"]["proj:transform"]) == 6, "transform trimmed to 6")

noisy = stac("18T-2024", "https://io-10m-annual-lulc.s3.us-west-2.amazonaws.com/18T_2024.tif")
noisy["properties"]["proj:transform"] = [10.0, 0.0, 1.0, 0.0, -9.999999999999998, 2.0, 0, 0, 1]
t = build_items.build([noisy], [obj], csum)[0]["properties"]["proj:transform"]
check(t == [10.0, 0.0, 1.0, 0.0, -10.0, 2.0], f"float noise rounded away: {t}")


def raises(fn, what):
    try:
        fn()
    except build_items.BuildError:
        return
    check(False, f"no BuildError for {what}")


href = "https://io-10m-annual-lulc.s3.us-west-2.amazonaws.com/18T_2024.tif"
raises(lambda: build_items.build([], [obj], csum), "an object without a STAC item")
raises(lambda: build_items.build([stac("18T-2024", href)], [], csum), "a STAC item without an object")
raises(lambda: build_items.build([stac("18T-2024", href)], [obj], {}), "a missing checksum")
stale = {"18T_2024.tif": dict(csum["18T_2024.tif"], etag="y")}
raises(lambda: build_items.build([stac("18T-2024", href)], [obj], stale), "a stale checksum")
raises(lambda: build_items.build([stac("18T-2023", href)], [obj], csum), "an id that names another year")
raises(lambda: build_items.build([stac("18T-2024", href), stac("18T-2024b", href)], [obj], csum),
       "two STAC items that link one object")
nested = "https://io-10m-annual-lulc.s3.us-west-2.amazonaws.com/archive/18T_2024.tif"
raises(lambda: build_items.build([stac("18T-2024", nested)], [obj], csum), "a key under another prefix")
wrong_year = stac("18T-2024", href)
wrong_year["properties"]["end_datetime"] = "2025-01-01T00:00:00Z"
raises(lambda: build_items.build([wrong_year], [obj], csum), "an interval outside the key's year")
kept = build_items.build([stac("18T-2024", href)], [obj], csum)[0]["properties"]
check(kept["end_datetime"] == "2024-12-31T23:59:59.995000Z", "the publisher's interval is kept")

# bbox rounding never shrinks the box inside its geometry
tiny = poly([10.00000004, -79.99995554068569], [11.00000006, -79.99995554068569],
            [11.00000006, 1.00000001], [10.00000004, 1.00000001], [10.00000004, -79.99995554068569])
b = build_items.stac_bbox(tiny)
check(b[0] <= 10.00000004 and b[1] <= -79.99995554068569 and b[2] >= 11.00000006 and b[3] >= 1.00000001,
      f"outward rounding: {b}")

if failures:
    raise SystemExit(f"{len(failures)} failure(s)")
print("OK: build_items tests passed")

# assemble.interval compares times, not text: .995Z is later than :59Z
import assemble  # noqa: E402

span = assemble.interval([
    {"properties": {"start_datetime": "2024-01-01T00:00:00Z", "end_datetime": "2024-12-31T23:59:59Z"}},
    {"properties": {"start_datetime": "2024-01-01T00:00:00Z", "end_datetime": "2024-12-31T23:59:59.995000Z"}},
])
if span != ("2024-01-01T00:00:00Z", "2024-12-31T23:59:59.995000Z"):
    raise SystemExit(f"FAIL  interval compared as text: {span}")
print("OK: interval tests passed")
