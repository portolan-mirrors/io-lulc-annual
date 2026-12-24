# Impact Observatory 10 m Annual Land Use Land Cover

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/io-lulc-annual/catalog.json) · [Source repository](https://github.com/portolan-mirrors/io-lulc-annual) · [Report a problem](https://github.com/portolan-mirrors/io-lulc-annual/issues) · [Hosting repository](https://source.coop/portolan-mirrors/io-lulc-annual)

A Portolan mirror of the global 10 m land use and land cover maps that
[Impact Observatory](https://www.impactobservatory.com/global_maps) makes with
Esri and Microsoft from Sentinel-2 imagery: one map per year from 2017, in nine
classes. The maps are licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The 10 m COGs stay in Impact Observatory's public `io-10m-annual-lulc` bucket on
AWS. This catalog adds what the bucket lacks: one STAC item per tile and year
with its size and sha256, a stac-geoparquet index of all items, a global
overview COG per year, styles in the publisher's colors, and documentation. A
scheduled job adds a new year when Impact Observatory publishes one.

Read the [agent guide](AGENTS.md) before querying.

## Contents

| Collection | What it holds | Docs |
|---|---|---|
| [10 m Annual Land Use Land Cover (9-class)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/io-lulc-annual/io-lulc-annual/collection.json) | One item per tile and year, grouped by year and UTM zone, with the item index and the yearly overviews | [README](io-lulc-annual/README.md) · [AGENTS](io-lulc-annual/AGENTS.md) |

## Maintainer

This mirror is maintained by Portolan Mirrors (nissim@radiant.earth). Report a
problem with the mirror in the
[issue tracker](https://github.com/portolan-mirrors/io-lulc-annual/issues). For
questions about the data itself, contact Impact Observatory at
hello@impactobservatory.com.
