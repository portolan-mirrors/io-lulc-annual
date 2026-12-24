"""Build one STAC item per tile and year from the publisher's STAC and the bucket.

Inputs (all under work/):
  io-stac-items.ndjson   Impact Observatory's STAC API items (tools/fetch_stac.py)
  listing.parquet        the bucket listing (tools/listing.py)
  checksums.parquet      sha256 of every COG (tools/checksums.py)

Output: work/items.ndjson, one normalized item per line, sorted by id.

The publisher's items give the footprint geometry, the time interval and the
projection. The listing gives file:size and the object's LastModified, which
becomes the item's `updated`. The checksum table gives file:checksum. The
build stops if the three disagree: an item without an object, an object
without an item, or a size that differs from the hashed size.

Usage: python tools/build_items.py
"""

from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq
import shapely.affinity
import shapely.geometry

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (BAND, CHECKSUMS, CLASSES, COLLECTION_ID, EXTENSIONS, IO_COLLECTION,  # noqa: E402
                    IO_STAC, ITEMS, LISTING, STAC_ITEMS, UPSTREAM_BUCKET, UPSTREAM_HTTPS)

UPSTREAM_PREFIXES = (UPSTREAM_HTTPS + "/",
                     f"https://s3.us-west-2.amazonaws.com/{UPSTREAM_BUCKET}/")
KEY_RE = re.compile(r"(?P<tile>\d{2}[C-X])_(?P<year>\d{4})\.tif")


class BuildError(RuntimeError):
    pass


def ring_lons(geom: dict):
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    for poly in polys:
        yield [pt[0] for pt in poly[0]], [pt[1] for pt in poly[0]]


def stac_bbox(geom: dict) -> list[float]:
    """bbox in the STAC convention, west > east when the tile crosses 180°.

    The publisher splits antimeridian tiles into a MultiPolygon with one part
    touching +180 and one touching -180, and writes bbox [-180, s, 180, n].
    STAC asks for the west edge of the eastern part and the east edge of the
    western part instead, so a bbox filter does not match the whole globe.
    """
    parts = list(ring_lons(geom))
    south = min(min(lat) for _lon, lat in parts)
    north = max(max(lat) for _lon, lat in parts)
    east_parts = [lon for lon, _lat in parts if max(lon) >= 180.0 - 1e-9 and min(lon) > 0]
    west_parts = [lon for lon, _lat in parts if min(lon) <= -180.0 + 1e-9 and max(lon) < 0]
    if geom["type"] == "MultiPolygon" and east_parts and west_parts:
        west = min(min(lon) for lon in east_parts)
        east = max(max(lon) for lon in west_parts)
        return outward(west, south, east, north)
    west = min(min(lon) for lon, _lat in parts)
    east = max(max(lon) for lon, _lat in parts)
    return outward(west, south, east, north)


def outward(west: float, south: float, east: float, north: float, digits: int = 7) -> list[float]:
    """Round a bbox to DIGITS decimals without shrinking it inside its geometry."""
    f = 10 ** digits
    return [math.floor(west * f) / f, math.floor(south * f) / f,
            math.ceil(east * f) / f, math.ceil(north * f) / f]


def normalize_geometry(geom: dict) -> dict:
    """Split a footprint that runs past ±180° into a MultiPolygon within ±180°.

    The publisher writes a few zone 1 and zone 60 footprints as one polygon
    with longitudes below -180 or above 180, which GeoJSON does not allow.
    """
    lons = [x for lon, _lat in ring_lons(geom) for x in lon]
    if min(lons) >= -180 and max(lons) <= 180:
        return geom
    shape = shapely.geometry.shape(geom)
    parts = []
    for offset in (-360, 0, 360):
        window = shapely.geometry.box(-180 + offset, -90, 180 + offset, 90)
        piece = shape.intersection(window)
        if not piece.is_empty:
            parts.append(shapely.affinity.translate(piece, xoff=-offset))
    merged = shapely.geometry.MultiPolygon(
        [p for part in parts for p in getattr(part, "geoms", [part]) if p.geom_type == "Polygon"])
    out = shapely.geometry.mapping(merged)
    return json.loads(json.dumps(out))


def proj_code(src: dict) -> str:
    props = src["properties"]
    if props.get("proj:code"):
        return props["proj:code"]
    return f"EPSG:{props['proj:epsg']}"


def build_item(src: dict, obj: dict, checksum: dict) -> dict:
    m = KEY_RE.fullmatch(obj["key"])
    if not m:
        raise BuildError(f"unexpected key {obj['key']}")
    tile, year = m["tile"], int(m["year"])
    if src["id"] != f"{tile}-{year}":
        raise BuildError(f"{src['id']} links {obj['key']}")
    if checksum["size"] != obj["size"] or checksum["etag"] != obj["etag"]:
        raise BuildError(f"{obj['key']}: checksum table is stale")
    props = src["properties"]
    for field in ("datetime", "start_datetime", "end_datetime"):
        if not str(props.get(field, "")).startswith(f"{year}-"):
            raise BuildError(f"{src['id']}: {field} {props.get(field)!r} is not in {year}")
    geometry = normalize_geometry(src["geometry"])
    # A few publisher items carry float noise (-9.999999999999998 for -10)
    transform = [round(v, 6) + 0.0 for v in props["proj:transform"][:6]]
    return {
        "type": "Feature",
        "stac_version": "1.1.0",
        "stac_extensions": EXTENSIONS,
        "id": src["id"],
        "collection": COLLECTION_ID,
        "geometry": geometry,
        "bbox": stac_bbox(geometry),
        "properties": {
            "title": f"Land use and land cover {year}, tile {tile}",
            "datetime": props["datetime"],
            "start_datetime": props["start_datetime"],
            "end_datetime": props["end_datetime"],
            "year": year,
            "io:supercell_id": tile,
            "proj:code": proj_code(src),
            "proj:bbox": props["proj:bbox"],
            "proj:shape": props["proj:shape"],
            "proj:transform": transform,
            "updated": obj["last_modified"],
        },
        "assets": {
            "data": {
                "href": f"{UPSTREAM_HTTPS}/{obj['key']}",
                "type": "image/tiff; application=geotiff; profile=cloud-optimized",
                "title": f"Land use and land cover classes {year}, tile {tile} (10 m COG, in place on AWS)",
                "description": f"Also readable as s3://{UPSTREAM_BUCKET}/{obj['key']} with anonymous access.",
                "roles": ["data"],
                "file:size": obj["size"],
                "file:checksum": checksum["checksum"],
                "nodata": 0,
                "bands": [BAND],
                "classification:classes": CLASSES,
            }
        },
        "links": [
            {"rel": "via", "type": "application/geo+json",
             "href": f"{IO_STAC}/collections/{IO_COLLECTION}/items/{src['id']}",
             "title": "This item in Impact Observatory's STAC API"},
        ],
    }


def build(stac_items: list[dict], listing: list[dict], checksums: dict[str, dict]) -> list[dict]:
    objects = {r["key"]: r for r in listing if r["key"].endswith(".tif")}
    by_key = {}
    for src in stac_items:
        hrefs = [a["href"] for a in src["assets"].values() if "data" in a.get("roles", [])]
        # The API writes both virtual-hosted and path-style S3 URLs.
        prefix = next((p for p in UPSTREAM_PREFIXES if len(hrefs) == 1 and hrefs[0].startswith(p)), None)
        if prefix is None:
            raise BuildError(f"{src['id']}: unexpected assets {hrefs}")
        key = hrefs[0][len(prefix):]
        if key in by_key:
            raise BuildError(f"{src['id']} and {by_key[key]['id']} both link {key}")
        by_key[key] = src
    missing_obj = sorted(set(by_key) - set(objects))
    missing_item = sorted(set(objects) - set(by_key))
    if missing_obj or missing_item:
        raise BuildError(f"STAC items without objects: {missing_obj[:5]}; "
                         f"objects without STAC items: {missing_item[:5]}")
    missing_sum = sorted(set(objects) - set(checksums))
    if missing_sum:
        raise BuildError(f"no checksum for {len(missing_sum)} objects, e.g. {missing_sum[:5]}")
    items = [build_item(by_key[k], objects[k], checksums[k]) for k in sorted(objects)]
    return sorted(items, key=lambda i: (i["properties"]["year"], i["id"]))


def main() -> int:
    stac_items = [json.loads(line) for line in STAC_ITEMS.open()]
    listing = pq.read_table(LISTING).to_pylist()
    checksums = {r["key"]: r for r in pq.read_table(CHECKSUMS).to_pylist()}
    items = build(stac_items, listing, checksums)
    ITEMS.parent.mkdir(parents=True, exist_ok=True)
    tmp = ITEMS.with_suffix(".tmp")
    with tmp.open("w") as fh:
        for item in items:
            fh.write(json.dumps(item, separators=(",", ":")) + "\n")
    tmp.replace(ITEMS)
    years = Counter(i["properties"]["year"] for i in items)
    print(f"{len(items)} items: " + ", ".join(f"{y} {n}" for y, n in sorted(years.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
