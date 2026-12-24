# Impact Observatory 10 m Annual Land Use Land Cover: Portolan mirror

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/io-lulc-annual/catalog.json) · [Source repository](https://github.com/portolan-mirrors/io-lulc-annual) · [Report a problem](https://github.com/portolan-mirrors/io-lulc-annual/issues) · [Hosting repository](https://source.coop/portolan-mirrors/io-lulc-annual)

The metadata of a git-backed [Portolan](https://www.portolan-sdi.org/) catalog
of Impact Observatory's global 10 m annual land use and land cover maps (with
Esri and Microsoft, CC BY 4.0). It is published to Source Cooperative and
served at <https://data.source.coop/portolan-mirrors/io-lulc-annual/catalog.json>.
Tracking issue:
[portolan-data#127](https://github.com/portolan-sdi/portolan-data/issues/127).
Contact: nissim@radiant.earth.

The COGs (one per tile and year, about 556 GB in all) are never copied. Items
link them in place in the publisher's public bucket `s3://io-10m-annual-lulc`
(`us-west-2`). This mirror publishes the item JSON, a stac-geoparquet index,
one global overview COG per year (about 31 MB each), two styles, a thumbnail
and the documentation.

The published documentation is in [catalog/README.md](catalog/README.md) and
[catalog/io-lulc-annual/README.md](catalog/io-lulc-annual/README.md).

## Layout

```text
catalog/
├── catalog.json, README.md, AGENTS.md, _assets/logo.png
└── io-lulc-annual/
    ├── collection.json, README.md, AGENTS.md, thumbnail.png, styles/
    ├── items.parquet                  generated
    ├── overviews/io-lulc-<year>-overview.tif   generated
    └── <year>/<zone>/<tile>-<year>/<tile>-<year>.json   generated
```

One collection, because every year is the same product on the same grid. Year
subcatalogs, then UTM zone subcatalogs, keep each list under 20 children
(PORTO-CORE-078). A zone holds at most 19 tiles.

## Rebuild

```bash
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
env -u AWS_PROFILE .venv/bin/python tools/listing.py work/listing.parquet       # list the bucket, anonymous
env -u AWS_PROFILE .venv/bin/python tools/checksums.py work/listing.parquet work/checksums.parquet
.venv/bin/python tools/fetch_stac.py work/io-stac-items.ndjson                  # the publisher's STAC API
.venv/bin/python tools/build_items.py                                           # work/items.ndjson
for y in $(seq 2017 2025); do
  .venv/bin/python tools/make_overview.py $y catalog/io-lulc-annual/overviews/io-lulc-$y-overview.tif
done
.venv/bin/python tools/make_thumbnail.py                                        # before assemble, which hashes it
.venv/bin/python tools/assemble.py                                              # items.parquet, tree, tracked fields
env -u AWS_PROFILE .venv/bin/python tools/validate_cogs.py                      # rio-cogeo check of a sample
.venv/bin/python tests/run_all.py                                               # the gates
```

`tools/checksums.py` streams every COG once (about 556 GB from `us-west-2`;
about 11 minutes on an EC2 instance in that region with 16 workers). Given an
existing checksum table it hashes only new or replaced objects. GDAL
(`gdalwarp`, `gdal_translate`) must be on `PATH`. The gates also need `rashid`
(`pip install 'rashid>=0.5.2,<0.6.0'`) and `stac-node-validator`
(`npm install --global stac-node-validator@2.0.0`).

## How this mirror stays current

`.github/workflows/sync.yml` runs weekly (Tuesday 05:23 UTC) and on demand,
with `force` and `dry_run` inputs. Only a run on `main` publishes; a manual run
from any other branch is a dry run. No agent or person takes part.

1. `tools/sync.py` lists the upstream bucket (about 6,700 objects, seconds,
   anonymous) and compares it on (key, size, ETag) with the listing the
   published catalog was built from, kept at
   `https://data.source.coop/portolan-mirrors/io-lulc-annual/sync/listing.parquet`.
2. No difference: the run stops. Nothing is hashed or published.
3. A difference, such as a new year (about 760 new `<tile>_<year>.tif` keys) or
   a reprocessed tile: it hashes only the new and replaced COGs, reusing
   `sync/checksums.parquet`; fetches the publisher's STAC items; rebuilds the
   items; rebuilds the overview of each year that changed; rewrites the tree
   and `items.parquet`; and re-renders the thumbnail when the newest year
   changed. A new year needs no code change: its subcatalog, overview asset and
   the default style's year are all derived from the items.
4. It runs `tests/run_all.py`, publishes the catalog (only files whose bytes
   changed are uploaded), runs the documented queries against the bucket, and
   last writes the new sync state.
5. A second job, without cloud credentials, commits the tracked files the
   rebuild rewrites. A third opens or updates one "Scheduled sync failed" issue.

Cadence: the AWS registry entry says "A new year is made available annually",
and earlier years have been reprocessed in place, so weekly catches either
within a week.

Credentials: the job assumes the org-wide role
`arn:aws:iam::939788573396:role/source-coop-portolan-mirrors` through GitHub
OIDC (`id-token: write`) and writes
`s3://us-west-2.opendata.source.coop/portolan-mirrors/io-lulc-annual`. No
repository secret is involved.

`check-docs.yml` runs every documented SQL query and claim check against the
published index weekly, and opens an issue when one fails.

What to check when the sync fails:

- **The publisher's STAC API lags the bucket.** `build_items.py` stops when an
  object has no STAC item, or the reverse. Nothing is published, and the next
  run retries. If it persists, report it to Impact Observatory.
- **Gates failed.** Nothing was published. Fix the tools and run the workflow
  with `force`.
- **Commit job failed after a publish.** The bucket is ahead of git, and CI's
  `--from-published` diff fails. Rerun the commit job from the run page.
- **The schedule stopped.** GitHub disables a schedule after 60 days with no
  repository activity. Re-enable it in the Actions tab.

## Publishing by hand

```bash
eval "$(~/.cargo/bin/source-coop creds --format env)"
env -u AWS_PROFILE .venv/bin/python tools/publish.py --via-proxy            # dry run
env -u AWS_PROFILE .venv/bin/python tools/publish.py --via-proxy --confirm
env -u AWS_PROFILE .venv/bin/python tools/publish_state.py --via-proxy --confirm
```

`publish.py` uploads `catalog/` 1:1 and never deletes.

## License

The catalog metadata in this repository is under the [LICENSE](LICENSE) of the
template. The data is CC BY 4.0 by Impact Observatory and Esri.
