# Agent guide: Impact Observatory 10 m Annual Land Use Land Cover

Every claim in a guide in this catalog is quoted from a source or measured from
the data.

This catalog has one collection, [`io-lulc-annual`](io-lulc-annual/AGENTS.md).
Read its agent guide for the columns, quirks and recipes.

- Start from the item index, not from the JSON tree:
  `https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet`.
  The tree holds one JSON file per tile and year, under year and UTM zone
  subcatalogs.
- The pixels are in Impact Observatory's bucket, not here. Asset hrefs point at
  `https://io-10m-annual-lulc.s3.us-west-2.amazonaws.com/`. Reads need no
  credentials.
- The rasters are categorical. Reproject or resample them with `nearest` or
  `mode`, never with an averaging method.

Count the items per year:

```sql
SELECT year, count(*) AS tiles
FROM read_parquet('https://data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/items.parquet')
GROUP BY year ORDER BY year;
```
