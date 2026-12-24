# 10 m Annual Land Use Land Cover (9-class), 2017 onward

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/collection.json) · [Source repository](https://github.com/portolan-mirrors/io-lulc-annual) · [Report a problem](https://github.com/portolan-mirrors/io-lulc-annual/issues) · [Hosting repository](https://source.coop/portolan-mirrors/io-lulc-annual)

One global map of land use and land cover for each calendar year, at 10 m, from
[Impact Observatory](https://www.impactobservatory.com/global_maps) with Esri and
Microsoft. A deep learning model, trained on billions of human-labeled pixels
curated by the National Geographic Society, runs on Sentinel-2 L2A imagery from
multiple dates through the year, and its outputs are composited into one
representative map per year
([Esri Living Atlas](https://www.arcgis.com/home/item.html?id=cfcb7609de5f478eb7666240902d4d3d)). The publisher states that "each of the maps has
an assessed average accuracy of over 75%"
([AWS registry entry](https://registry.opendata.aws/io-lulc/)).

Because every year uses the same model and the same tile grid, two years can be
compared pixel by pixel to show change, such as new built area at a city edge or
cropland that replaces forest. Read the [agent guide](AGENTS.md) before querying.

## What is in this collection

Each item is one tile of one year's map. Tiles follow the Sentinel-2 UTM grid:
one tile per UTM zone and latitude band (for example `18T`), in the zone's own
WGS 84 / UTM projection. The item id is `<tile>-<year>`, the same id that
Impact Observatory's own STAC API uses.
<!-- claim check: every id is <tile>-<year>, and every tile is in its UTM zone's CRS for its hemisphere (bands C to M south, N to X north); rows disprove it
SELECT id FROM read_parquet('https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet')
WHERE id <> "io:supercell_id" || '-' || CAST(year AS VARCHAR)
   OR "proj:code" <> 'EPSG:32' || CASE WHEN substr("io:supercell_id", 3, 1) < 'N' THEN '7' ELSE '6' END
                     || substr("io:supercell_id", 1, 2) --> Each item links its COG in place in the
publisher's public bucket `s3://io-10m-annual-lulc` (AWS `us-west-2`), so this
mirror hosts none of the 10 m data.

The items are grouped by year, then by UTM zone. The table below is generated
from the item index at each sync.

<!-- assemble:years:begin -->
| Year | Tiles | COG size (GB) | Subcatalog |
|---|---:|---:|---|
| 2017 | 715 | 66.1 | [2017](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/2017/catalog.json) |
| 2018 | 718 | 65.3 | [2018](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/2018/catalog.json) |
| 2019 | 737 | 66.2 | [2019](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/2019/catalog.json) |
| 2020 | 728 | 65.9 | [2020](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/2020/catalog.json) |
| 2021 | 728 | 66.0 | [2021](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/2021/catalog.json) |
| 2022 | 757 | 67.2 | [2022](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/2022/catalog.json) |
| 2023 | 757 | 52.8 | [2023](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/2023/catalog.json) |
| 2024 | 757 | 53.3 | [2024](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/2024/catalog.json) |
| 2025 | 757 | 53.1 | [2025](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/2025/catalog.json) |
| **All** | **6654** | **555.9** | |
<!-- assemble:years:end -->

Collection assets:

- `items`: [items.parquet](https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet),
  a stac-geoparquet copy of every item, one row per tile and year.
- `overview-<year>`: one global overview COG per year, in Web Mercator at the
  pixel size of zoom 7 (about 1.2 km at the equator). Each is built from the
  coarsest internal overview of every tile (about 320 m) with mode resampling,
  by [tools/make_overview.py](https://github.com/portolan-mirrors/io-lulc-annual/blob/main/tools/make_overview.py).
  The newest year carries the `visual` role. Use them for maps of the world,
  not for analysis.
- Two styles: the newest year (default) and the first year, both in the
  publisher's colors.

## Classes

Each COG is one `uint8` band with `0` as nodata and an embedded color table.
The values, names and colors are those of the `classification:classes` in the
publisher's STAC items. The definitions are quoted from the class table in
[Esri's Living Atlas item](https://www.arcgis.com/home/item.html?id=cfcb7609de5f478eb7666240902d4d3d).
Values 3 and 6 are not used.

| Value | Class | Color | Definition |
|---:|---|---|---|
| 0 | No data | transparent | Outside the tile footprint. |
| 1 | Water | `#419BDF` | Areas where water was predominantly present throughout the year; may not cover areas with sporadic or ephemeral water; contains little to no sparse vegetation, no rock outcrop nor built up features like docks; examples: rivers, ponds, lakes, oceans, flooded salt plains. |
| 2 | Trees | `#397D49` | Any significant clustering of tall (~15 feet or higher) dense vegetation, typically with a closed or dense canopy; examples: wooded vegetation, clusters of dense tall vegetation within savannas, plantations, swamp or mangroves (dense/tall vegetation with ephemeral water or canopy too thick to detect water underneath). |
| 4 | Flooded vegetation | `#7A87C6` | Areas of any type of vegetation with obvious intermixing of water throughout a majority of the year; seasonally flooded area that is a mix of grass/shrub/trees/bare ground; examples: flooded mangroves, emergent vegetation, rice paddies and other heavily irrigated and inundated agriculture. |
| 5 | Crops | `#E49635` | Human planted/plotted cereals, grasses, and crops not at tree height; examples: corn, wheat, soy, fallow plots of structured land. |
| 7 | Built area | `#C4281B` | Human made structures; major road and rail networks; large homogenous impervious surfaces including parking structures, office buildings and residential housing; examples: houses, dense villages / towns / cities, paved roads, asphalt. |
| 8 | Bare ground | `#A59B8F` | Areas of rock or soil with very sparse to no vegetation for the entire year; large areas of sand and deserts with no to little vegetation; examples: exposed rock or soil, desert and sand dunes, dry salt flats/pans, dried lake beds, mines. |
| 9 | Snow/ice | `#A8EBFF` | Large homogenous areas of permanent snow or ice, typically only in mountain areas or highest latitudes; examples: glaciers, permanent snowpack, snow fields. |
| 10 | Clouds | `#616161` | No land cover information due to persistent cloud cover. |
| 11 | Rangeland | `#E3E2C3` | Open areas covered in homogenous grasses with little to no taller vegetation; wild cereals and grasses with no obvious human plotting; examples: natural meadows and fields with sparse to no tree cover, open savanna with few to no trees, parks/golf courses/lawns, pastures. Also scrub and sparse bushes, shrubs and grasses. |

Esri notes that the model maps land use, not only land cover: "for the built area
classification, yards, parks, and groves will appear as built area rather than
trees or rangeland classes."

## Quickstart

Find the 2017 and 2024 tiles that cover Nairobi (36.82° E, 1.29° S) with
[DuckDB](https://duckdb.org/) over the item index:

```sql
INSTALL spatial; LOAD spatial;
SELECT id, year, assets.data.href AS cog
FROM read_parquet('https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet')
WHERE year IN (2017, 2024)
  AND ST_Intersects(geometry, ST_Point(36.82, -1.29))
ORDER BY year, id;
```

Read the COG directly with GDAL. No credentials are needed:

```bash
gdalinfo /vsicurl/https://io-10m-annual-lulc.s3.us-west-2.amazonaws.com/37M_2024.tif
```

The [agent guide](AGENTS.md) has more recipes: class areas for a window, change
between two years, and the overviews.

## Uses

- Land cover change between years at 10 m, for example urban growth, cropland
  expansion or forest loss, within the model's accuracy.
- A land cover base layer for a region, for a given year.
- Training or stratifying samples for other land cover work, with the caveats
  below.

## Not suited for

- **Official or legal statistics** of land cover or deforestation for a
  country or a parcel. The maps carry no per-pixel confidence and no per-class
  accuracy, only the publisher's stated "assessed average accuracy of over 75%".
- **Change at the scale of a few pixels.** The publisher gives no per-pixel
  confidence, so a small change between years cannot be told apart from model
  error. Aggregate over an area, or confirm with imagery.
- **Measuring tree cover inside towns.** By Esri's note above, yards, parks and
  groves are mapped as built area.
- **Analysis on the overviews.** They are about 1.2 km pixels, built for maps
  of the world.

## Known biases

- **Built area is broad.** The class follows land use, so in leafy suburbs it
  holds trees and lawns as well as impervious surface. Use a dedicated tree
  canopy dataset for urban tree cover.
- **Bare ground against vegetation.** The AWS registry entry says the July 2023
  time series reduces "the amount of anomalous change between classes,
  particularly between 'Bare' and any of the vegetative classes". Check a
  change between bare ground and rangeland or crops against imagery.
- **2017 has fewer images** (see below), so a change measured from 2017 mixes
  real change with the weaker first map. Prefer 2018 as the baseline where
  that is possible.

## Limitations and known issues

- **Accuracy.** The publisher states an assessed average accuracy of over 75%
  per map. It publishes no per-class or per-region accuracy with the data. Treat
  small year-to-year changes, especially between rangeland, crops and bare
  ground, as uncertain.
- **2017 is weaker.** Esri states that "the year 2017 has a land cover class
  assigned for every pixel, but its class is based upon fewer images than the
  other years", so 2017 "may have less accurate land cover class assignments".
- **Not every tile exists for every year.** Before 2022, some tiles are missing.
  The agent guide has a query that lists them.
  <!-- claim check: from 2022 to the newest year, every tile exists every year; rows disprove it
  WITH t AS (SELECT "io:supercell_id" AS tile, year FROM read_parquet('https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet') WHERE year >= 2022)
  SELECT a.tile, y.year
  FROM (SELECT DISTINCT tile FROM t) a
  CROSS JOIN (SELECT unnest(range(2022, (SELECT max(year) FROM t) + 1)) AS year) y
  WHERE NOT EXISTS (SELECT 1 FROM t WHERE t.tile = a.tile AND t.year = y.year) -->
- **Tiles overlap.** A tile covers its UTM zone plus a margin into the next
  zone, so a point near a zone edge falls in two tiles of the same year. Choose
  one tile, or mosaic them, and do not count a pixel twice.
- **Clouds.** Pixels with persistent cloud cover hold class 10 and no land
  cover.
- **Antimeridian.** Footprints of tiles that cross 180° are split into two
  polygons, and their `bbox` has its west edge greater than its east edge, as
  STAC specifies. The publisher's own API writes such a bbox as
  `[-180, …, 180, …]`. All such tiles are in UTM zones 1 and 60.
  <!-- claim check: only zone 1 and zone 60 tiles have a bbox whose west edge exceeds its east edge; rows disprove it
  SELECT id FROM read_parquet('https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet')
  WHERE bbox.xmin > bbox.xmax AND substr("io:supercell_id", 1, 2) NOT IN ('01', '60') -->
- **Revisions.** Impact Observatory has reprocessed earlier years in place: the
  AWS registry entry says "a new time series was provided July 2023 to reduce
  anomalous change". An item's `updated` is the `LastModified` time of its COG
  in the bucket, so a replaced file shows a later date.
- **Overviews are for display.** They are mode-resampled from about 320 m to
  about 1.2 km. Small classes, such as built area outside large cities, are
  under-represented in them.

## Provenance

- Producer: Impact Observatory, with Esri and Microsoft. Contact for the data:
  hello@impactobservatory.com (from the AWS registry entry).
- The items are built from
  [Impact Observatory's STAC API](https://api.impactobservatory.com/stac-aws/collections/io-10m-annual-lulc)
  (geometry, time interval, projection, classes), checked against an anonymous
  listing of the `io-10m-annual-lulc` bucket (size, `LastModified`). The build
  stops if the two disagree. `proj:transform` is rounded to 6 decimals, because
  a few publisher items write -9.999999999999998 for the -10 m pixel height.
- `file:checksum` is the sha256 multihash of each COG, computed by this mirror
  by reading every COG once, because the bucket's ETags are mostly multipart
  hashes and not MD5 sums.
- The [Planetary Computer copy](https://planetarycomputer.microsoft.com/dataset/io-lulc-annual-v02)
  (`io-lulc-annual-v02`) is not used. Its description covers 2017 to 2023.
- The sync is described in the repository's
  [README](https://github.com/portolan-mirrors/io-lulc-annual#how-this-mirror-stays-current).

## License and citation

The data is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
by Impact Observatory and Esri. The AWS registry entry, the Planetary Computer
collection and Esri's Living Atlas item all state CC BY 4.0. The collection in
the publisher's STAC API states `"license": "proprietary"`, but its description
says "All years are available under a Creative Commons BY-4.0".

Cite the data as the publisher asks:

> Karra, Kontgis, et al. "Global land use/land cover with Sentinel-2 and deep
> learning." IGARSS 2021-2021 IEEE International Geoscience and Remote Sensing
> Symposium. IEEE, 2021. [doi:10.1109/IGARSS47720.2021.9553499](https://doi.org/10.1109/IGARSS47720.2021.9553499)

Training data for the model makes use of the National Geographic Society Dynamic
World training dataset, produced for the Dynamic World Project by National
Geographic Society in partnership with Google and the World Resources Institute.
