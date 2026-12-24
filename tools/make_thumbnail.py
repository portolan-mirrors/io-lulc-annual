"""Render catalog/io-lulc-annual/thumbnail.png from the newest overview.

A 1024 x 683 (3:2, the browser card's shape) Web Mercator frame of the whole
longitude range, from about 58° S to 78° N so Antarctica's ice does not fill
the card. The basemap is the Esri World Light Gray canvas that the styles use;
the overview is drawn over it in its embedded color table with nearest
resampling, and nodata stays transparent. A render with less than 10% of data
pixels is refused, and the previous thumbnail stays.

The overview is read from catalog/io-lulc-annual/overviews/ when it is
there, and otherwise from the published copy over HTTPS, so a sync in a fresh
checkout can render a year whose overview it did not rebuild.

Usage: python tools/make_thumbnail.py [YEAR]   (default: the newest local overview)
"""

from __future__ import annotations

import math
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import COLL, COLLECTION_ID, PUBLIC_BASE  # noqa: E402

W, H = 1024, 683
R = 6378137.0
HALF = math.pi * R
BASEMAP = """<GDAL_WMS><Service name="TMS"><ServerUrl>https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/${z}/${y}/${x}</ServerUrl></Service>
<DataWindow><UpperLeftX>-20037508.34</UpperLeftX><UpperLeftY>20037508.34</UpperLeftY><LowerRightX>20037508.34</LowerRightX><LowerRightY>-20037508.34</LowerRightY><TileLevel>15</TileLevel><TileCountX>1</TileCountX><TileCountY>1</TileCountY><YOrigin>top</YOrigin></DataWindow>
<Projection>EPSG:3857</Projection><BlockSizeX>256</BlockSizeX><BlockSizeY>256</BlockSizeY><BandsCount>3</BandsCount><UserAgent>portolan-mirror-thumbnail</UserAgent></GDAL_WMS>"""


def my(lat: float) -> float:
    return R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def frame() -> list[str]:
    height = 2 * HALF * H / W
    top = my(78.0)
    return [str(-HALF), str(top - height), str(HALF), str(top)]


def warp(src: str, dst: Path, resampling: str) -> None:
    subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857", "-te", *frame(),
                    "-ts", str(W), str(H), "-r", resampling, "-of", "GTiff", src, str(dst)],
                   check=True)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        name = f"io-lulc-{int(argv[0])}-overview.tif"
        local = COLL / "overviews" / name
        ovr = str(local) if local.exists() else f"/vsicurl/{PUBLIC_BASE}/{COLLECTION_ID}/overviews/{name}"
    else:
        overviews = sorted((COLL / "overviews").glob("io-lulc-*-overview.tif"))
        if not overviews:
            raise SystemExit("no overview; run tools/make_overview.py or name a published year")
        ovr = str(overviews[-1])
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        wms = tmp / "basemap.xml"
        wms.write_text(BASEMAP)
        warp(str(wms), tmp / "base.tif", "bilinear")
        warp(ovr, tmp / "lulc.tif", "nearest")
        with rasterio.open(tmp / "base.tif") as src:
            base = np.moveaxis(src.read([1, 2, 3]), 0, -1)
        with rasterio.open(tmp / "lulc.tif") as src:
            classes = src.read(1)
            cmap = src.colormap(1)
    lut = np.zeros((256, 3), dtype=np.uint8)
    for value, rgba in cmap.items():
        lut[value] = rgba[:3]
    mask = classes > 0
    share = mask.mean()
    if share < 0.10:
        print(f"refused: only {share:.1%} data pixels", file=sys.stderr)
        return 1
    out = base.copy()
    out[mask] = lut[classes[mask]]
    dest = COLL / "thumbnail.png"
    Image.fromarray(out).save(dest, optimize=True)
    print(f"wrote {dest} from {ovr.rsplit('/', 1)[-1]}: {share:.1%} data pixels")
    return 0


if __name__ == "__main__":
    sys.exit(main())
