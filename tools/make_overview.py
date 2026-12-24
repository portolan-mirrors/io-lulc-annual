"""Build one global overview COG per year from the tiles' internal overviews.

For each tile of YEAR, the coarsest internal overview (about 320 m) is read
once over HTTPS into a local GeoTIFF. The local files are then warped together
to Web Mercator with mode resampling (the classes are categorical), at the
pixel size of zoom 7 (about 1.2 km at the equator), and written as a
GoogleMapsCompatible COG with the publisher's color table. Nothing is read at
10 m, so a year costs about 1 GB of reads, not 55 GB.

Usage: python tools/make_overview.py YEAR OUT.tif [--workers 16]
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import LISTING, UPSTREAM_HTTPS  # noqa: E402

ZOOM = 7
GDAL_ENV = {
    "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
    "GDAL_HTTP_MAX_RETRY": "8",
    "GDAL_HTTP_RETRY_DELAY": "2",
    "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
    "GDAL_HTTP_MERGE_CONSECUTIVE_RANGES": "YES",
}


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, env={**os.environ, **GDAL_ENV},
                   stdout=subprocess.DEVNULL)


def overview_count(url: str) -> int:
    out = subprocess.run(["gdalinfo", "-json", url], check=True, capture_output=True, text=True,
                         env={**os.environ, **GDAL_ENV}).stdout
    bands = json.loads(out).get("bands") or [{}]
    return len(bands[0].get("overviews", []))


def fetch_coarse(key: str, dest: Path) -> Path:
    """Copy the coarsest internal overview of KEY. Never reads the 10 m level."""
    url = f"/vsicurl/{UPSTREAM_HTTPS}/{key}"
    n = overview_count(url)
    if n == 0:
        raise SystemExit(f"{key}: no internal overviews; refusing to read the full-resolution tile")
    out = dest / key
    run(["gdal_translate", "-q", "-co", "COMPRESS=LZW", "-co", "TILED=YES",
         "-ovr", str(n - 1), url, str(out)])
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("year", type=int)
    ap.add_argument("out")
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args(argv)

    keys = [r["key"] for r in pq.read_table(LISTING).to_pylist()
            if r["key"].endswith(f"_{args.year}.tif")]
    if not keys:
        raise SystemExit(f"no tiles for {args.year}")
    tmp = Path(tempfile.mkdtemp(prefix=f"ovr{args.year}-"))
    try:
        with cf.ThreadPoolExecutor(args.workers) as ex:
            parts = sorted(ex.map(lambda k: fetch_coarse(k, tmp), keys))
        print(f"{args.year}: {len(parts)} coarse tiles read", flush=True)
        listfile = tmp / "inputs.txt"
        listfile.write_text("\n".join(str(p) for p in parts) + "\n")
        vrt = tmp / "mosaic.tif"
        half = 20037508.342789244
        res = 2 * half / (256 * 2 ** ZOOM)
        run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857",
             "-te", str(-half), str(-half), str(half), str(half), "-tr", str(res), str(res),
             "-r", "mode", "-multi", "-wo", "NUM_THREADS=ALL_CPUS", "-srcnodata", "0",
             "-dstnodata", "0", "-co", "TILED=YES", "-co", "COMPRESS=LZW", "-co", "BIGTIFF=YES",
             "--optfile", str(listfile), str(vrt)])
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        run(["gdal_translate", "-q", "-of", "COG", "-co", "TILING_SCHEME=GoogleMapsCompatible",
             "-co", f"ZOOM_LEVEL={ZOOM}", "-co", "COMPRESS=DEFLATE", "-co", "LEVEL=9", "-co", "NUM_THREADS=ALL_CPUS",
             "-co", "RESAMPLING=MODE", "-co", "OVERVIEW_RESAMPLING=MODE",
             "-co", "BLOCKSIZE=256", "-co", "ADD_ALPHA=NO", "-co", "STATISTICS=NO",
             "-a_nodata", "0", str(vrt), str(out)])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"{args.year}: wrote {args.out} ({Path(args.out).stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
