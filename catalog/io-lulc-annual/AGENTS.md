# Agent guide: 10 m Annual Land Use Land Cover

Read [README.md](README.md) first for the classes and the known issues. This
guide covers what a query needs. The published base URL is
`https://data.source.coop/portolan-mirrors/io-lulc-annual/`.

## Where things are

- **Item index:** `io-lulc-annual/items.parquet` (stac-geoparquet). One row per
  tile and year. Query it before you walk the item JSON.
- **Item JSON:** `io-lulc-annual/<year>/<zone>/<tile>-<year>/<tile>-<year>.json`,
  for example `io-lulc-annual/2024/37/37M-2024/37M-2024.json`.
- **Pixels:** the `data` asset of each item, a COG in place at
  `https://io-10m-annual-lulc.s3.us-west-2.amazonaws.com/<tile>_<year>.tif`, also
  `s3://io-10m-annual-lulc/<tile>_<year>.tif`. Anonymous reads work (`--no-sign-request`,
  or `AWS_NO_SIGN_REQUEST=YES` for GDAL). The bucket is not requester-pays.
- **Overviews:** `io-lulc-annual/overviews/io-lulc-<year>-overview.tif`, EPSG:3857,
  about 1.2 km pixels. For display only.

## Columns of items.parquet that matter

| Column | Meaning |
|---|---|
| `id` | `<tile>-<year>`, for example `18T-2024`. The publisher's item id. |
| `year` | The calendar year the map describes (integer). |
| `io:supercell_id` | The tile: two-digit UTM zone and latitude band letter, for example `18T`. Stable across years, so it is the join key between two years. |
| `datetime`, `start_datetime`, `end_datetime` | 1 January and 31 December of `year`. |
| `proj:code` | The tile's CRS, `EPSG:326<zone>` north of the equator and `EPSG:327<zone>` south. |
| `proj:transform`, `proj:shape` | The 10 m pixel grid. Two years of one tile share the grid, so their pixels align (claim check below). |
| `updated` | `LastModified` of the COG in the bucket. |
| `assets.data.href` | The COG URL. |
| `assets.data."file:size"`, `assets.data."file:checksum"` | Bytes and sha256 multihash of the COG. |
| `geometry`, `bbox` | Footprint in WGS 84. |

## Quirks

- **CRS.** Each COG is in its own UTM zone. A mosaic across zones needs a
  reprojection, which for these categorical values must use `nearest` or `mode`
  resampling, never bilinear.
- **Overlap.** Neighboring zones overlap by a margin, so a point can fall in two
  tiles of one year. Deduplicate by choosing the tile whose zone contains the
  point.
- **Antimeridian.** Tiles that cross 180° have a MultiPolygon footprint and a
  bbox with `xmin > xmax`. A filter on `bbox.xmin <= x AND bbox.xmax >= x` misses
  them; use `ST_Intersects` on `geometry` instead.
- **Missing tiles.** Before 2022 some tiles are absent. List them:

```sql
WITH t AS (
  SELECT "io:supercell_id" AS tile, list(year ORDER BY year) AS years
  FROM read_parquet('https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet')
  GROUP BY tile
)
SELECT tile, years FROM t WHERE len(years) < (SELECT count(DISTINCT year) FROM read_parquet('https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet'))
ORDER BY tile;
```

  Claim check: from 2022 on, every tile exists every year. This returns each
  tile and year, from 2022 to the newest year, that has no item, and should
  return no rows:

```sql
-- claim check: every tile exists in every year from 2022 to the newest
WITH t AS (
  SELECT "io:supercell_id" AS tile, year
  FROM read_parquet('https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet')
  WHERE year >= 2022
)
SELECT a.tile, y.year
FROM (SELECT DISTINCT tile FROM t) a
CROSS JOIN (SELECT unnest(range(2022, (SELECT max(year) FROM t) + 1)) AS year) y
WHERE NOT EXISTS (SELECT 1 FROM t WHERE t.tile = a.tile AND t.year = y.year);
```

- **Classes 3 and 6 do not exist.** Value 10 is clouds, not a land cover.

Claim check: every year of a tile has the same CRS, grid and shape, and every
id is `<io:supercell_id>-<year>`. Should return no rows:

```sql
-- claim check: one grid per tile across years, and ids are <tile>-<year>
SELECT "io:supercell_id" AS tile
FROM read_parquet('https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet')
GROUP BY tile
HAVING count(DISTINCT "proj:code") > 1
    OR count(DISTINCT CAST("proj:transform" AS VARCHAR)) > 1
    OR count(DISTINCT CAST("proj:shape" AS VARCHAR)) > 1
UNION ALL
SELECT id
FROM read_parquet('https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet')
WHERE id <> "io:supercell_id" || '-' || CAST(year AS VARCHAR);
```

## Recipes

Tiles per year, and the total COG size:

```sql
SELECT year, count(*) AS tiles, round(sum(assets.data."file:size") / 1e9, 1) AS gb
FROM read_parquet('https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet')
GROUP BY year ORDER BY year;
```

The tiles of two years for one point are in the README quickstart. A point
near a zone edge falls in two tiles of one year (see Overlap above); this
returns both 2024 tiles for a point on the 72° W zone line in New England:

```sql
INSTALL spatial; LOAD spatial;
SELECT id, "proj:code"
FROM read_parquet('https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet')
WHERE year = 2024 AND ST_Intersects(geometry, ST_Point(-72.0, 44.0))
ORDER BY id;
```

It returns `18T-2024` (EPSG:32618) and `19T-2024` (EPSG:32619).

Class areas in a small window around central Nairobi for two years, read from the
COGs with rasterio (a window of the 10 m grid, so only a few blocks are
fetched):

```python
import numpy as np
import rasterio
from rasterio.warp import transform
from rasterio.windows import from_bounds

names = {1: "water", 2: "trees", 4: "flooded_vegetation", 5: "crops", 7: "built_area",
         8: "bare_ground", 9: "snow_ice", 10: "clouds", 11: "rangeland"}
for year in (2017, 2024):
    url = f"https://io-10m-annual-lulc.s3.us-west-2.amazonaws.com/37M_{year}.tif"
    with rasterio.open(url) as src:
        xs, ys = transform("EPSG:4326", src.crs, [36.72, 36.92], [-1.39, -1.19])
        win = from_bounds(min(xs), min(ys), max(xs), max(ys), src.transform)
        data = src.read(1, window=win)
    values, counts = np.unique(data[data > 0], return_counts=True)
    km2 = {names[int(v)]: round(float(c) * 100 / 1e6, 1) for v, c in zip(values, counts)}
    print(year, km2)
```

Each pixel is 10 m by 10 m, so `count * 100 / 1e6` is km². Compare the
`built_area` value of the two years for the change in built area. A difference
between years includes model error (see the accuracy note in the README).

Search with [rustac](https://github.com/stac-utils/rustac-py) instead of SQL:

```python
import rustac

items = rustac.search_sync(
    "https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet",
    intersects={"type": "Point", "coordinates": [36.82, -1.29]},
    datetime="2024-01-01T00:00:00Z/2024-12-31T23:59:59Z",
)
print([i["id"] for i in items])
```

## Related

- Impact Observatory's own [STAC API](https://api.impactobservatory.com/stac-aws/collections/io-10m-annual-lulc)
  lists the same items (`canonical` link). This mirror adds checksums, sizes,
  a corrected antimeridian bbox, the subcatalog tree, overviews and styles.
- The [Planetary Computer](https://planetarycomputer.microsoft.com/dataset/io-lulc-annual-v02)
  serves a copy in Azure `westeurope`.
