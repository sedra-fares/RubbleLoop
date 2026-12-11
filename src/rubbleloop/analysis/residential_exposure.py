"""Residential exposure analysis for UNOSAT building damage data."""

import geopandas as gpd

from rubbleloop.data_access.spatial import load_vector_layer


RESIDENTIAL_LAYER = "residential_areas_gaza"
BUILDINGS_LAYER = "unosat_buildings_gaza"

RESIDENTIAL_ID_FIELD = "osm_id"
RESIDENTIAL_CLASS_FIELD = "fclass"
RESIDENTIAL_NAME_FIELD = "name"

OBJECT_ID_FIELD = "OBJECTID"
SITE_ID_FIELD = "SiteID"
DAMAGE_FIELD = "Main_Damage_Site_Class_13"

METRIC_CRS = "EPSG:32636"


def _validate_layer(layer, layer_name):
    """Validate that a loaded spatial layer is usable."""
    if not isinstance(layer, gpd.GeoDataFrame):
        raise TypeError(f"{layer_name} must be a GeoDataFrame")

    if layer.crs is None:
        raise ValueError(f"{layer_name} has no CRS")

    if layer.empty:
        raise ValueError(f"{layer_name} is empty")

    if layer.geometry.isna().any():
        raise ValueError(f"{layer_name} contains missing geometries")

    if layer.geometry.is_empty.any():
        raise ValueError(f"{layer_name} contains empty geometries")

    if not layer.geometry.is_valid.all():
        raise ValueError(f"{layer_name} contains invalid geometries")


def _distribution(exposed_sites):
    """Calculate the distribution of damage classes."""
    counts = exposed_sites[DAMAGE_FIELD].value_counts(dropna=False)

    total = int(counts.sum())

    distribution = []

    for damage_class, count in counts.items():
        distribution.append(
            {
                "damage_class": str(damage_class),
                "count": int(count),
                "percentage": (
                    float(count / total * 100) if total > 0 else 0.0
                ),
            }
        )

    return distribution


def analyze_residential_exposure(repository_root):
    """
    Analyze UNOSAT damage features located within mapped residential areas.

    OBJECTID identifies each UNOSAT feature uniquely.
    SiteID is retained as a source attribute and is not treated as unique.
    """
    residential = load_vector_layer(
        repository_root,
        RESIDENTIAL_LAYER,
        columns=[
            RESIDENTIAL_ID_FIELD,
            RESIDENTIAL_CLASS_FIELD,
            RESIDENTIAL_NAME_FIELD,
        ],
    )

    buildings = load_vector_layer(
        repository_root,
        BUILDINGS_LAYER,
        columns=[
            OBJECT_ID_FIELD,
            SITE_ID_FIELD,
            DAMAGE_FIELD,
        ],
    )

    _validate_layer(residential, RESIDENTIAL_LAYER)
    _validate_layer(buildings, BUILDINGS_LAYER)

    residential_fields = {
        RESIDENTIAL_ID_FIELD,
        RESIDENTIAL_CLASS_FIELD,
        RESIDENTIAL_NAME_FIELD,
    }

    missing_residential = residential_fields - set(residential.columns)

    if missing_residential:
        raise ValueError(
            "Residential layer is missing required fields: "
            f"{sorted(missing_residential)}"
        )

    building_fields = {
        OBJECT_ID_FIELD,
        SITE_ID_FIELD,
        DAMAGE_FIELD,
    }

    missing_building = building_fields - set(buildings.columns)

    if missing_building:
        raise ValueError(
            "UNOSAT buildings layer is missing required fields: "
            f"{sorted(missing_building)}"
        )

    if not residential[RESIDENTIAL_CLASS_FIELD].eq(
        "residential"
    ).all():
        raise ValueError(
            "Residential layer contains another land-use class"
        )

    if residential[RESIDENTIAL_ID_FIELD].isna().any():
        raise ValueError(
            "Residential layer contains missing osm_id values"
        )

    if residential[RESIDENTIAL_ID_FIELD].duplicated().any():
        raise ValueError(
            "Residential layer contains duplicate osm_id values"
        )

    if buildings[OBJECT_ID_FIELD].isna().any():
        raise ValueError(
            "UNOSAT layer contains missing OBJECTID values"
        )

    if buildings[OBJECT_ID_FIELD].duplicated().any():
        raise ValueError(
            "UNOSAT layer contains duplicate OBJECTID values"
        )

    if buildings[SITE_ID_FIELD].isna().any():
        raise ValueError(
            "UNOSAT layer contains missing SiteID values"
        )

    if buildings[DAMAGE_FIELD].isna().any():
        raise ValueError(
            "UNOSAT layer contains missing damage class values"
        )

    residential = residential.copy()
    buildings = buildings.copy()

    residential_metric = residential.to_crs(METRIC_CRS).copy()
    buildings_metric = buildings.to_crs(METRIC_CRS).copy()

    # Assign a stable row identifier to each residential area.
    residential_metric["_residential_row"] = range(
        len(residential_metric)
    )

    residential_metric["area_km2"] = (
        residential_metric.geometry.area / 1_000_000
    )

    joined = gpd.sjoin(
        buildings_metric,
        residential_metric[
            [
                RESIDENTIAL_ID_FIELD,
                RESIDENTIAL_NAME_FIELD,
                "_residential_row",
                "geometry",
            ]
        ],
        how="inner",
        predicate="within",
    )

    # Each UNOSAT feature is identified by OBJECTID.
    exposed_sites = joined.drop_duplicates(OBJECT_ID_FIELD)

    # Count unique UNOSAT features for each residential area.
    exposed_by_area = (
        joined.groupby("_residential_row")[OBJECT_ID_FIELD]
        .nunique()
        .reindex(
            residential_metric["_residential_row"],
            fill_value=0,
        )
    )

    # Restore residential indices for the result loop.
    exposed_by_area.index = residential_metric.index

    residential_results = []

    for index, area in residential_metric.iterrows():
        residential_results.append(
            {
                "osm_id": area[RESIDENTIAL_ID_FIELD],
                "name": area[RESIDENTIAL_NAME_FIELD],
                "area_km2": float(area["area_km2"]),
                "exposed_site_count": int(
                    exposed_by_area.loc[index]
                ),
            }
        )

    return {
        "residential_layer": RESIDENTIAL_LAYER,
        "buildings_layer": BUILDINGS_LAYER,
        "total_residential_areas": int(
            len(residential_metric)
        ),
        "total_residential_area_km2": float(
            residential_metric.geometry.union_all().area
            / 1_000_000
        ),
        "total_unosat_damage_sites": int(
            len(buildings_metric)
        ),
        "exposed_damage_sites": int(
            exposed_sites[OBJECT_ID_FIELD].nunique()
        ),
        "residential_areas_with_exposure": int(
            (exposed_by_area > 0).sum()
        ),
        "damage_class_distribution": _distribution(
            exposed_sites
        ),
        "exposure_by_residential_area": residential_results,
    }