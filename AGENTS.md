# Impact Observatory 10 m Annual Land Use Land Cover: git-backed Portolan mirror

Read [README.md](README.md) first: it holds the layout, the rebuild, the sync
and the publishing steps. This file lists the rules for changing the repository.

## What is tracked and what is generated

| Path | Tracked | Published | Made by |
|---|---|---|---|
| `catalog/catalog.json` | yes | yes | hand-written; `tools/assemble.py` owns `updated` and the navigation links |
| `catalog/README.md`, `catalog/AGENTS.md`, `catalog/io-lulc-annual/AGENTS.md` | yes | yes | hand-written |
| `catalog/io-lulc-annual/collection.json` | yes | yes | hand-written; `tools/assemble.py` owns `extent`, `summaries`, `updated`, `io:source_updated`, the year `child` links, the `items` and `overview-<year>` assets, the file metadata of the other local assets and the navigation links |
| `catalog/io-lulc-annual/README.md` | yes | yes | hand-written, except the table between the `assemble:years` markers |
| `catalog/io-lulc-annual/styles/*.json` | yes | yes | hand-written; `tools/assemble.py` owns the overview URL and the name |
| `catalog/io-lulc-annual/thumbnail.png` | yes | yes | `tools/make_thumbnail.py` |
| `catalog/io-lulc-annual/<year>/...` | no (ignored) | yes | `tools/assemble.py` |
| `catalog/io-lulc-annual/items.parquet` | no | yes | `tools/assemble.py` |
| `catalog/io-lulc-annual/overviews/*.tif` | no | yes | `tools/make_overview.py` |
| `work/` | no | no | `tools/listing.py`, `checksums.py`, `fetch_stac.py`, `build_items.py` |

Never commit item JSON, Parquet or COG files. Edit the tools, not their output.

## Rules

- **The publish boundary.** `catalog/` is the published catalog, and nothing
  outside it is published. `tools/publish_state.py` writes only the two sync
  state files under `sync/`.
- **Imagery stays upstream.** Do not copy the COGs. The overviews are derived
  from their internal overviews.
- **Every claim in a `catalog/**/AGENTS.md` or README is quoted from a source
  or measured from the data.** Counts that change at each sync live in the
  generated table or in a query, not in prose.
- **The conformance allow-list** (`ACCEPTED` in `tests/test_conformance.py`)
  stays empty unless `docs/conformance.md` has a row for the entry.
- **Gates.** Run `python3 tests/run_all.py` before each commit. CI runs it with
  `CI_LIGHT=1` after rebuilding the tree from the published `items.parquet`.
- **Publishing** is by CI on each sync, or by hand with `--via-proxy` (README).
  `tools/publish.py` is the only upload path for the catalog; do not use
  `portolan push`.
- Use conventional commits.
