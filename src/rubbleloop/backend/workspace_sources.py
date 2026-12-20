"""Source metadata recorded in the project's existing documentation.

Dates describe source editions/model years, not live observations.
"""

from rubbleloop.backend.workspace_schemas import SourceMetadata


def _source(id_, name, date, kind, url, methodology, units, limits):
    return SourceMetadata(
        id=id_, name=name, assessment_date=date, date_kind=kind,
        source_url=url, methodology=methodology, units=units, limitations=limits,
    )


SOURCES = (
    _source("unep", "UNEP debris estimates", "2025-07", "estimate month",
        "https://wedocs.unep.org/items/4342e33e-9298-468b-9ac2-edd103dd1395/full",
        "Grid-cell estimates; retain original estimates at boundary cells.",
        ["metric tonnes", "cells"],
        ["Unknown estimates are null, not zero.", "Boundary-cell attribution is uncertain."]),
    _source("unosat_buildings", "UNITAR–UNOSAT building assessment 4165", "2025-07-08", "imagery date",
        "https://unosat.org/products/4165",
        "Satellite-derived building damage sites grouped by recorded damage class.",
        ["sites", "percent"],
        ["Local dataset counts use different inclusion criteria from published totals.",
         "Not a current field inspection."]),
    _source("unosat_roads", "UNITAR–UNOSAT road assessment 4201", "2025-07-08", "imagery date",
        "https://unosat.org/products/4201",
        "Satellite-derived road assessment; clipped lengths and proximity analyses use metric CRS.",
        ["segments", "metres", "kilometres"],
        ["Unknown damage classes are not undamaged roads.", "No evidence of current passability."]),
    _source("osm", "OpenStreetMap contributors / Geofabrik", "2026-11-26", "snapshot date",
        "https://download.geofabrik.de/asia/israel-and-palestine/index.html",
        "Mapped roads, footprints, explicit residential land use and healthcare/education categories.",
        ["features", "areas", "metres"],
        ["Mapping is incomplete.", "Facility points and polygons may overlap.",
         "Features do not establish occupancy, access or current operation."]),
    _source("ocha", "OCHA COD-AB / HDX", "2023-10-19", "boundary valid-on date",
        "https://data.humdata.org/dataset/cod-ab-pse",
        "Gaza study boundary selected by adm1_pcode PS02.",
        ["geographic areas"],
        ["Lower-level boundaries are provided by separate datasets."]),
    _source("worldpop", "WorldPop R2025A v1 constrained population", "2025", "model year",
        "https://hub.worldpop.org/geodata/listing?id=135",
        "Nominal 100 m modeled population counts; residential zonal estimates use pixel centers.",
        ["estimated people"],
        ["Modeled estimates, not current observed population.",
         "Population raster does not cover the southernmost boundary."]),
    _source("pcbs_localities", "PCBS locality boundaries", "2017", "boundary edition", None,
        "Gaza locality polygons with preserved locality and governorate codes.",
        ["geographic areas"],
        ["Spatial intersections do not imply official administrative assignment."]),
    _source("pcbs_population", "PCBS locality population projections", "2017–2026", "projection years", None,
        "Pre-2023 projected population by locality and year.",
        ["projected people"],
        ["Not post-war observed population."]),
    _source("neighborhoods", "Gaza neighborhood boundaries", "2026-01", "snapshot month", None,
        "Neighborhood polygons and spatial relationships to PCBS localities.",
        ["geographic areas"],
        ["Neighborhoods may intersect multiple localities."]),
)

LAYER_SOURCES = {
    "gaza_boundary": ("ocha",),
    "osm_roads_gaza": ("osm",),
    "osm_buildings_gaza": ("osm",),
    "residential_areas_gaza": ("osm",),
    "critical_facility_points_gaza": ("osm",),
    "critical_facility_polygons_gaza": ("osm",),
    "unosat_buildings_gaza": ("unosat_buildings",),
    "unosat_roads_gaza": ("unosat_roads",),
    "unep_debris_gaza": ("unep",),
    "debris_hotspots": ("unep",),
    "debris_clusters": ("unep",),
    "road_damage_proximity": ("unosat_roads", "unosat_buildings"),
    "population_near_debris_exposure": ("unep", "worldpop"),
    "residential_population_exposure": ("osm", "worldpop"),
    "residential_priority": ("osm", "unep", "unosat_buildings", "worldpop"),
}

AREA_SOURCES = {
    "governorate": ("pcbs_localities",),
    "locality": ("pcbs_localities",),
    "neighborhood": ("neighborhoods",),
}

OVERVIEW_SOURCES = {
    "debris": ("unep", "ocha"),
    "building_damage": ("unosat_buildings",),
    "road_damage": ("unosat_roads",),
    "residential": ("osm",),
    "population_exposure": ("osm", "worldpop"),
    "facility_points": ("osm",),
    "facility_polygons": ("osm",),
}

TOOL_SOURCES = {
    "get_debris_statistics": ("unep", "ocha"),
    "get_debris_by_area": ("unep",),
    "get_debris_clusters": ("unep",),
    "get_building_damage": ("unosat_buildings",),
    "get_road_damage": ("unosat_roads", "unosat_buildings"),
    "get_residential_exposure": ("osm", "unosat_buildings"),
    "get_residential_debris_exposure": ("osm", "unep"),
    "get_population_exposure": ("osm", "worldpop"),
    "get_population_near_debris": ("unep", "worldpop"),
    "find_nearby_features": ("unep", "osm"),
    "get_priority_ranking": ("osm", "unep", "unosat_buildings", "worldpop"),
    "get_cluster_facility_proximity": ("osm", "unep"),
    "get_locality_priority_comparison": (
        "osm", "unep", "unosat_buildings", "worldpop", "pcbs_localities", "pcbs_population",
    ),
    "get_locality_population": ("pcbs_population", "pcbs_localities"),
}


def group_source_ids(areas, layers, tool_names=()):
    sources = []
    for area in areas:
        sources.extend(AREA_SOURCES.get(area.area_type, ()))
    for layer in layers:
        sources.extend(LAYER_SOURCES.get(layer.layer_name, ()))
    for name in tool_names:
        sources.extend(TOOL_SOURCES.get(name, ()))
    return list(dict.fromkeys(sources))
