#!/usr/bin/env python3
"""Write the generated part of the catalog from the item index.

Input, one of:
  work/items.ndjson        made by tools/build_items.py (the default)
  --from-published         the published items.parquet, for CI

Output, all under catalog/io-lulc-annual/:
  items.parquet                                  stac-geoparquet mirror of every item
  <YYYY>/catalog.json, README.md, AGENTS.md      one subcatalog per year
  <YYYY>/<ZZ>/catalog.json, README.md, AGENTS.md one subcatalog per UTM zone
  <YYYY>/<ZZ>/<id>/<id>.json                     one item per tile and year
and, in the tracked files, the fields this script owns:
  collection.json   extent, summaries, updated, io:source_updated, the year
                    `child` links, the items.parquet and overview assets, the
                    navigation links
  catalog.json      updated
  README.md         the block between the assemble:years markers
  styles/*.json     the overview URL and the year in each style

The item JSON is written from the Parquet rows read back, so the mirror and the
items cannot drift (PORTO-FMT-042). The year directories are generated and
ignored by git; the CI gate rebuilds them from the published items.parquet.

An overview asset is refreshed only when its file is present under
catalog/io-lulc-annual/overviews/ (tools/make_overview.py writes it). In CI,
where the overviews are not downloaded, the tracked asset entries stay as
they are.

Run: .venv/bin/python tools/assemble.py [--from-published]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import rustac

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (BAND, CATALOG, CLASSES, COLL, COLLECTION_ID, ITEMS,  # noqa: E402
                    PUBLIC_BASE, nav_links, nav_markdown)

PARQUET_URL = f"{PUBLIC_BASE}/{COLLECTION_ID}/items.parquet"
OVERVIEWS = COLL / "overviews"
STYLES = COLL / "styles"
NAV_RELS = {"alternate", "vcs", "issues", "about"}
LICENSE_LINE = ("The data is licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) "
                "by Impact Observatory and Esri.")
COG_TYPE = "image/tiff; application=geotiff; profile=cloud-optimized"
MARK_BEGIN = "<!-- assemble:years:begin -->"
MARK_END = "<!-- assemble:years:end -->"


def dump(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")


def upsert_links(doc: dict, owned_rels: set[str], new: list[dict]) -> None:
    """Replace the links this script owns, keep every other link in place."""
    kept = [link for link in doc.get("links", []) if link.get("rel") not in owned_rels]
    doc["links"] = kept + new


def sha256_multihash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 22), b""):
            h.update(block)
    return "1220" + h.hexdigest()


def year_of(item: dict) -> int:
    return int(item["properties"]["year"])


def zone_of(item: dict) -> str:
    return item["properties"]["io:supercell_id"][:2]


def load_items(from_published: bool) -> list[dict]:
    if from_published:
        COLL.mkdir(parents=True, exist_ok=True)
        tmp = COLL / "items.part.parquet"
        with urllib.request.urlopen(PARQUET_URL, timeout=300) as resp:
            tmp.write_bytes(resp.read())
        tmp.replace(COLL / "items.parquet")
        return rustac.read_sync(str(COLL / "items.parquet"))["features"]
    return [json.loads(line) for line in ITEMS.open()]


def write_parquet(items: list[dict]) -> list[dict]:
    """Write items.parquet ordered by year, zone and tile; return the rows read back."""
    ordered = sorted(items, key=lambda i: (year_of(i), i["id"]))
    out = COLL / "items.parquet"
    tmp = COLL / "items.part.parquet"
    rustac.write_sync(str(tmp), ordered)
    tmp.replace(out)
    return rustac.read_sync(str(out))["features"]


def clean_item(row: dict) -> dict:
    """An item as read back from Parquet, with its tree links."""
    item = {k: v for k, v in row.items() if k != "links"}
    via = [link for link in row.get("links", []) if link.get("rel") == "via"]
    item["collection"] = COLLECTION_ID
    item["links"] = [
        {"rel": "root", "href": "../../../../catalog.json", "type": "application/json"},
        {"rel": "parent", "href": "../catalog.json", "type": "application/json"},
        {"rel": "collection", "href": "../../../collection.json", "type": "application/json"},
        *via,
    ]
    return item


def subcatalog(cid: str, title: str, description: str, rel: str, depth: int,
               updated: str, children: list[dict]) -> dict:
    up = "../" * depth
    # a year's parent is the collection; a zone's parent is its year
    parent = "../collection.json" if depth == 2 else "../catalog.json"
    doc = {
        "type": "Catalog",
        "stac_version": "1.1.0",
        "stac_extensions": ["https://schemas.portolan-sdi.org/portolan/v0.3.0/schema.json"],
        "id": cid,
        "title": title,
        "description": description,
        "updated": updated,
        "links": [
            {"rel": "root", "href": f"{up}catalog.json", "type": "application/json",
             "title": "Impact Observatory 10 m Annual Land Use Land Cover"},
            {"rel": "parent", "href": parent, "type": "application/json"},
            {"rel": "describedby", "href": "./README.md", "type": "text/markdown",
             "title": "README"},
            {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown",
             "title": "Agent guide"},
            *children,
            *nav_links(rel),
        ],
    }
    return doc


def zone_docs(year: int, zone: str, items: list[dict]) -> tuple[str, str]:
    rel = f"{COLLECTION_ID}/{year}/{zone}/catalog.json"
    rows = "\n".join(
        f"| [{i['id']}]({i['id']}/{i['id']}.json) | {i['properties']['io:supercell_id'][2]} "
        f"| {i['properties']['proj:code']} | {i['assets']['data']['file:size'] / 1e6:,.1f} |"
        for i in items)
    readme = "\n".join([
        f"# Land use and land cover {year}, UTM zone {int(zone)}",
        "",
        nav_markdown(rel),
        "",
        f"The {len(items)} tiles of the {year} map in UTM zone {int(zone)}, one per",
        "latitude band. Each item links its 10 m COG in place in Impact Observatory's",
        f"bucket on AWS. {LICENSE_LINE} See the [collection README](../../README.md) for",
        "the classes and the provenance, and this folder's [agent guide](AGENTS.md)",
        "before querying.",
        "",
        "| Tile | Latitude band | CRS | COG size (MB) |",
        "|---|---|---|---:|",
        rows,
        "",
    ])
    agents = "\n".join([
        f"# Agent guide: land cover {year}, UTM zone {int(zone)}",
        "",
        "The item JSON in this folder is generated from `items.parquet`. Read the",
        "collection's [agent guide](../../AGENTS.md) for the classes and recipes. To list",
        "these tiles without walking the folder:",
        "",
        "```sql",
        "SELECT id, assets.data.href",
        f"FROM read_parquet('{PARQUET_URL}')",
        f"WHERE year = {year} AND \"io:supercell_id\" LIKE '{zone}%'",
        "ORDER BY id;",
        "```",
        "",
    ])
    return readme, agents


def year_docs(year: int, zones: dict[str, list[dict]]) -> tuple[str, str]:
    rel = f"{COLLECTION_ID}/{year}/catalog.json"
    n = sum(len(v) for v in zones.values())
    size = sum(i["assets"]["data"]["file:size"] for v in zones.values() for i in v)
    rows = "\n".join(
        f"| [Zone {int(z)}]({nav_url(year, z)}) | {len(v)} | [README]({z}/README.md) |"
        for z, v in sorted(zones.items()))
    readme = "\n".join([
        f"# Land use and land cover {year}",
        "",
        nav_markdown(rel),
        "",
        f"The {year} map: {n} tiles, {size / 1e9:,.1f} GB of COGs, grouped by UTM zone.",
        f"{LICENSE_LINE} See the [collection README](../README.md) for the classes, the",
        "provenance and the known issues, and this folder's [agent guide](AGENTS.md)",
        "before querying.",
        "",
        "| UTM zone | Tiles | Docs |",
        "|---|---:|---|",
        rows,
        "",
    ])
    agents = "\n".join([
        f"# Agent guide: land cover {year}",
        "",
        "The zone folders and item JSON here are generated from `items.parquet`. Read",
        "the collection's [agent guide](../AGENTS.md) for the classes and recipes. To",
        "count this year's tiles per zone:",
        "",
        "```sql",
        "SELECT substr(\"io:supercell_id\", 1, 2) AS zone, count(*) AS tiles",
        f"FROM read_parquet('{PARQUET_URL}')",
        f"WHERE year = {year}",
        "GROUP BY zone ORDER BY zone;",
        "```",
        "",
    ])
    return readme, agents


def nav_url(year: int, zone: str) -> str:
    from common import browser_url
    return browser_url(f"{COLLECTION_ID}/{year}/{zone}/catalog.json")


def as_datetime(value) -> datetime:
    """An item time as an aware datetime; Parquet rows hold datetimes, JSON text."""
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc)
    return datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone(timezone.utc)


def rfc3339(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def interval(items: list[dict]) -> tuple[str, str]:
    """The earliest start and latest end, compared as times, not as text."""
    return (rfc3339(min(as_datetime(i["properties"]["start_datetime"]) for i in items)),
            rfc3339(max(as_datetime(i["properties"]["end_datetime"]) for i in items)))


def overview_asset(year: int, latest: bool, span: tuple[str, str]) -> dict | None:
    path = OVERVIEWS / f"io-lulc-{year}-overview.tif"
    if not path.exists():
        return None
    import rasterio
    with rasterio.open(path) as src:
        shape = [src.height, src.width]
        transform = list(src.transform)[:6]
        code = f"EPSG:{src.crs.to_epsg()}"
        pixel = abs(src.transform.a)
    # the overview's own pixel size, not the 10 m of the tiles it summarizes
    band = dict(BAND, **{"raster:spatial_resolution": round(pixel, 6), "raster:sampling": "area"})
    return {
        "href": f"./overviews/{path.name}",
        "type": COG_TYPE,
        "title": f"Land use and land cover {year}: global overview (zoom 7, about 1.2 km)",
        "description": (f"Every {year} tile, read from its coarsest internal overview (about 320 m) and "
                        "mosaicked to Web Mercator with mode resampling by tools/make_overview.py. For "
                        "maps of the whole world; use the item COGs for analysis."),
        "roles": ["visual", "overview"] if latest else ["overview"],
        "start_datetime": span[0],
        "end_datetime": span[1],
        "file:size": path.stat().st_size,
        "file:checksum": sha256_multihash(path),
        "proj:code": code,
        "proj:shape": shape,
        "proj:transform": transform,
        "nodata": 0,
        "bands": [band],
        "classification:classes": CLASSES,
    }


def update_styles(latest: int, first: int) -> None:
    """Point each style at its overview. The style files are tracked."""
    for path in sorted(STYLES.glob("*.json")):
        style = json.loads(path.read_text())
        meta = style.setdefault("metadata", {})
        year = latest if meta.get("io:year") == "latest" else first if meta.get("io:year") == "first" else None
        if year is None:
            continue
        src = style["sources"]["lulc"]
        src["url"] = f"cog://{PUBLIC_BASE}/{COLLECTION_ID}/overviews/io-lulc-{year}-overview.tif"
        style["name"] = f"Land use and land cover {year}"
        dump(path, style)


def update_readme(per_year: dict[int, list[dict]]) -> None:
    path = COLL / "README.md"
    text = path.read_text()
    if MARK_BEGIN not in text or MARK_END not in text:
        raise SystemExit(f"{path}: missing the assemble:years markers")
    rows = ["| Year | Tiles | COG size (GB) | Subcatalog |", "|---|---:|---:|---|"]
    from common import browser_url
    for year, items in sorted(per_year.items()):
        size = sum(i["assets"]["data"]["file:size"] for i in items)
        url = browser_url(f"{COLLECTION_ID}/{year}/catalog.json")
        rows.append(f"| {year} | {len(items)} | {size / 1e9:,.1f} | [{year}]({url}) |")
    total = sum(i["assets"]["data"]["file:size"] for v in per_year.values() for i in v)
    n = sum(len(v) for v in per_year.values())
    rows.append(f"| **All** | **{n}** | **{total / 1e9:,.1f}** | |")
    head, rest = text.split(MARK_BEGIN, 1)
    _, tail = rest.split(MARK_END, 1)
    path.write_text(head + MARK_BEGIN + "\n" + "\n".join(rows) + "\n" + MARK_END + tail)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from-published", action="store_true",
                        help="read the published items.parquet instead of work/items.ndjson")
    args = parser.parse_args()

    items = load_items(args.from_published)
    rows = items if args.from_published else write_parquet(items)
    rows = [clean_item(r) for r in rows]
    if not rows:
        raise SystemExit("no items")

    coll_path = COLL / "collection.json"
    coll = json.loads(coll_path.read_text())
    if args.from_published:
        updated = coll["updated"]
    else:
        updated = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    per_year: dict[int, list[dict]] = defaultdict(list)
    for r in rows:
        per_year[year_of(r)].append(r)
    years = sorted(per_year)
    # before the asset file metadata below, which hashes the style files
    update_styles(years[-1], years[0])

    for old in COLL.glob("[0-9][0-9][0-9][0-9]"):
        shutil.rmtree(old)

    for year in years:
        zones: dict[str, list[dict]] = defaultdict(list)
        for r in per_year[year]:
            zones[zone_of(r)].append(r)
        zone_links = []
        for zone, zitems in sorted(zones.items()):
            zdir = COLL / str(year) / zone
            item_links = []
            for item in sorted(zitems, key=lambda i: i["id"]):
                dump(zdir / item["id"] / f"{item['id']}.json", item)
                item_links.append({"rel": "item", "href": f"./{item['id']}/{item['id']}.json",
                                   "type": "application/geo+json", "title": item["id"]})
            if len(item_links) >= 20:
                raise SystemExit(f"{year}/{zone}: {len(item_links)} items, over the subcatalog fan-out")
            doc = subcatalog(
                f"{COLLECTION_ID}-{year}-{zone}",
                f"Land use and land cover {year}, UTM zone {int(zone)}",
                f"The {len(zitems)} tiles of the {year} map in UTM zone {int(zone)}. Read the "
                "[agent guide](AGENTS.md) before querying.",
                f"{COLLECTION_ID}/{year}/{zone}/catalog.json", 3, updated, item_links)
            dump(zdir / "catalog.json", doc)
            readme, agents = zone_docs(year, zone, zitems)
            (zdir / "README.md").write_text(readme)
            (zdir / "AGENTS.md").write_text(agents)
            zone_links.append({"rel": "child", "href": f"./{zone}/catalog.json",
                               "type": "application/json",
                               "title": f"UTM zone {int(zone)} ({len(zitems)} tiles)"})
        ydir = COLL / str(year)
        doc = subcatalog(
            f"{COLLECTION_ID}-{year}",
            f"Land use and land cover {year}",
            f"The {len(per_year[year])} tiles of Impact Observatory's {year} land use and land cover "
            "map, grouped by UTM zone. Read the [agent guide](AGENTS.md) before querying.",
            f"{COLLECTION_ID}/{year}/catalog.json", 2, updated, zone_links)
        dump(ydir / "catalog.json", doc)
        readme, agents = year_docs(year, zones)
        (ydir / "README.md").write_text(readme)
        (ydir / "AGENTS.md").write_text(agents)

    # --- the tracked collection
    lats = [r["bbox"][1] for r in rows] + [r["bbox"][3] for r in rows]
    coll["extent"] = {
        "spatial": {"bbox": [[-180.0, math.floor(min(lats) * 1e6) / 1e6, 180.0, math.ceil(max(lats) * 1e6) / 1e6]]},
        "temporal": {"interval": [list(interval(rows))]},
    }
    coll["updated"] = updated
    coll["io:source_updated"] = max(r["properties"]["updated"] for r in rows)
    coll["summaries"] = {
        "year": years,
        "proj:code": sorted({r["properties"]["proj:code"] for r in rows},
                            key=lambda c: int(c.split(":")[1])),
    }
    assets = coll.setdefault("assets", {})
    parquet = COLL / "items.parquet"
    assets["items"] = {
        "href": "./items.parquet",
        "type": "application/vnd.apache.parquet",
        "title": "Item index (stac-geoparquet)",
        "description": "STAC GeoParquet copy of every item in this collection, one row per tile and year. "
                       "The item JSON is normative.",
        "roles": ["collection-mirror"],
        "file:size": parquet.stat().st_size,
        "file:checksum": sha256_multihash(parquet),
        "table:row_count": len(rows),
    }
    # an overview of a year that no longer has items is dropped
    for key in [k for k in assets if k.startswith("overview-")]:
        if int(key.split("-", 1)[1]) not in per_year:
            del assets[key]
    for year in years:
        latest = year == years[-1]
        asset = overview_asset(year, latest, interval(per_year[year]))
        key = f"overview-{year}"
        if asset is not None:
            assets[key] = asset
        elif key in assets:
            # a retained overview follows its year's roles and interval
            span = interval(per_year[year])
            assets[key]["roles"] = ["visual", "overview"] if latest else ["overview"]
            assets[key]["start_datetime"], assets[key]["end_datetime"] = span
    for key, asset in assets.items():
        href = asset.get("href", "")
        if href.startswith("./") and not key.startswith("overview-") and key != "items":
            local = COLL / href[2:]
            if local.exists():
                asset["file:size"] = local.stat().st_size
                asset["file:checksum"] = sha256_multihash(local)
    order = ["items"] + [f"overview-{y}" for y in reversed(years)]
    coll["assets"] = {k: assets[k] for k in order if k in assets} | {
        k: v for k, v in assets.items() if k not in order}
    missing = [y for y in years if f"overview-{y}" not in coll["assets"]]
    if missing:
        raise SystemExit(f"no overview for {missing}; run tools/make_overview.py")
    year_links = [{"rel": "child", "href": f"./{y}/catalog.json", "type": "application/json",
                   "title": f"Land use and land cover {y} ({len(per_year[y])} tiles)"} for y in years]
    upsert_links(coll, {"child"} | NAV_RELS, year_links + nav_links(f"{COLLECTION_ID}/collection.json"))
    dump(coll_path, coll)

    root_path = CATALOG / "catalog.json"
    root = json.loads(root_path.read_text())
    root["updated"] = updated
    upsert_links(root, NAV_RELS, nav_links("catalog.json"))
    dump(root_path, root)

    update_readme(per_year)
    counts = Counter(year_of(r) for r in rows)
    print(f"{len(rows)} items, " + ", ".join(f"{y}: {n}" for y, n in sorted(counts.items())))


if __name__ == "__main__":
    main()
