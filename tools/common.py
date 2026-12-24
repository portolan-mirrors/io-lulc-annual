"""Paths and constants shared by the tools."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work"
CATALOG = ROOT / "catalog"
COLLECTION_ID = "io-lulc-annual"
COLL = CATALOG / COLLECTION_ID

LISTING = WORK / "listing.parquet"
CHECKSUMS = WORK / "checksums.parquet"
STAC_ITEMS = WORK / "io-stac-items.ndjson"
ITEMS = WORK / "items.ndjson"

UPSTREAM_BUCKET = "io-10m-annual-lulc"
UPSTREAM_HTTPS = f"https://{UPSTREAM_BUCKET}.s3.us-west-2.amazonaws.com"
IO_STAC = "https://api.impactobservatory.com/stac-aws"
IO_COLLECTION = "io-10m-annual-lulc"

PUBLIC_BASE = "https://data.source.coop/portolan-mirrors/io-lulc-annual"
REPO = "https://github.com/portolan-mirrors/io-lulc-annual"
ABOUT = "https://source.coop/portolan-mirrors/io-lulc-annual"
BROWSER = "https://browser.portolan-sdi.org/#/external/"

# Impact Observatory's legend: values, names and colors from the
# classification:classes on every item in the publisher's STAC API, which
# match the color table embedded in each COG. Definitions are quoted from the
# class table in Esri's Living Atlas item for the same data:
# https://www.arcgis.com/home/item.html?id=cfcb7609de5f478eb7666240902d4d3d
CLASSES = [
    {"value": 0, "name": "no_data", "title": "No data", "nodata": True,
     "description": "No data: outside the tile footprint."},
    {"value": 1, "name": "water", "title": "Water", "color_hint": "419BDF",
     "description": "Areas where water was predominantly present throughout the year; may not cover areas with sporadic or ephemeral water; contains little to no sparse vegetation, no rock outcrop nor built up features like docks; examples: rivers, ponds, lakes, oceans, flooded salt plains."},
    {"value": 2, "name": "trees", "title": "Trees", "color_hint": "397D49",
     "description": "Any significant clustering of tall (~15 feet or higher) dense vegetation, typically with a closed or dense canopy; examples: wooded vegetation, clusters of dense tall vegetation within savannas, plantations, swamp or mangroves (dense/tall vegetation with ephemeral water or canopy too thick to detect water underneath)."},
    {"value": 4, "name": "flooded_vegetation", "title": "Flooded vegetation", "color_hint": "7A87C6",
     "description": "Areas of any type of vegetation with obvious intermixing of water throughout a majority of the year; seasonally flooded area that is a mix of grass/shrub/trees/bare ground; examples: flooded mangroves, emergent vegetation, rice paddies and other heavily irrigated and inundated agriculture."},
    {"value": 5, "name": "crops", "title": "Crops", "color_hint": "E49635",
     "description": "Human planted/plotted cereals, grasses, and crops not at tree height; examples: corn, wheat, soy, fallow plots of structured land."},
    {"value": 7, "name": "built_area", "title": "Built area", "color_hint": "C4281B",
     "description": "Human made structures; major road and rail networks; large homogenous impervious surfaces including parking structures, office buildings and residential housing; examples: houses, dense villages / towns / cities, paved roads, asphalt."},
    {"value": 8, "name": "bare_ground", "title": "Bare ground", "color_hint": "A59B8F",
     "description": "Areas of rock or soil with very sparse to no vegetation for the entire year; large areas of sand and deserts with no to little vegetation; examples: exposed rock or soil, desert and sand dunes, dry salt flats/pans, dried lake beds, mines."},
    {"value": 9, "name": "snow_ice", "title": "Snow/ice", "color_hint": "A8EBFF",
     "description": "Large homogenous areas of permanent snow or ice, typically only in mountain areas or highest latitudes; examples: glaciers, permanent snowpack, snow fields."},
    {"value": 10, "name": "clouds", "title": "Clouds", "color_hint": "616161",
     "description": "No land cover information due to persistent cloud cover."},
    {"value": 11, "name": "rangeland", "title": "Rangeland", "color_hint": "E3E2C3",
     "description": "Open areas covered in homogenous grasses with little to no taller vegetation; wild cereals and grasses with no obvious human plotting (i.e., not a plotted field); examples: natural meadows and fields with sparse to no tree cover, open savanna with few to no trees, parks/golf courses/lawns, pastures. Mix of small clusters of plants or single plants dispersed on a landscape that shows exposed soil or rock; scrub-filled clearings within dense forests that are clearly not taller than trees; examples: moderate to sparse cover of bushes, shrubs and tufts of grass, savannas with very sparse grasses, trees or other plants."},
]

BAND = {"name": "lulc", "description": "Land use and land cover class (see classification:classes)",
        "data_type": "uint8", "nodata": 0, "raster:spatial_resolution": 10,
        "raster:sampling": "area"}

EXTENSIONS = [
    "https://stac-extensions.github.io/projection/v2.0.0/schema.json",
    "https://stac-extensions.github.io/file/v2.1.0/schema.json",
    "https://stac-extensions.github.io/classification/v2.0.0/schema.json",
    "https://stac-extensions.github.io/raster/v2.0.0/schema.json",
]


def browser_url(rel: str) -> str:
    """The data browser page for a published JSON document."""
    return BROWSER + f"{PUBLIC_BASE}/{rel}".split("://", 1)[1]


def nav_links(rel: str) -> list[dict]:
    """The four navigation links every catalog and collection carries."""
    return [
        {"rel": "alternate", "href": browser_url(rel), "type": "text/html",
         "title": "Open in the data browser"},
        {"rel": "vcs", "href": REPO, "type": "text/html", "title": "Source repository"},
        {"rel": "issues", "href": REPO + "/issues", "type": "text/html",
         "title": "Report a problem"},
        {"rel": "about", "href": ABOUT, "type": "text/html",
         "title": "Hosting repository on Source Cooperative"},
    ]


def nav_markdown(rel: str) -> str:
    return (f"[Open in data browser]({browser_url(rel)}) · [Source repository]({REPO}) · "
            f"[Report a problem]({REPO}/issues) · [Hosting repository]({ABOUT})")
