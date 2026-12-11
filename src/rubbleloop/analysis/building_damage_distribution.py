"""Statistical distribution of building damage classes across Gaza."""

from pathlib import Path

import pandas as pd

from rubbleloop.data_access.spatial import load_vector_layer

BUILDINGS_LAYER = "unosat_buildings_gaza"
DAMAGE_FIELD = "Main_Damage_Site_Class_13"
GOVERNORATE_FIELD = "Governorate"
MUNICIPALITY_FIELD = "Municipality"
SITE_ID_FIELD = "SiteID"

DAMAGE_CLASS_LABELS = {
    1: "Destroyed",
    2: "Severely Damaged",
    3: "Moderately Damaged",
    4: "Possible Damage",
    6: "No Visible Damage",
    11: "Possible Damage from Adjacent Impact or Debris",
}


def _distribution(frame: pd.DataFrame, group_field: str) -> list[dict]:
    """Return counts and percentages grouped by a field."""
    grouped = (
        frame.groupby(group_field, dropna=False)
        .size()
        .sort_index()
    )

    total = len(frame)
    results = []

    for group_value, count in grouped.items():
        if pd.isna(group_value):
            group_value = "Unknown"

        results.append(
            {
                "category": group_value,
                "building_count": int(count),
                "percentage": float(count / total * 100) if total else 0.0,
            }
        )

    return results


def analyze_building_damage_distribution(
    repository_root: str | Path,
) -> dict:
    """Analyze building damage class counts and administrative distributions."""

    buildings = load_vector_layer(
        repository_root,
        BUILDINGS_LAYER,
        columns=[
            SITE_ID_FIELD,
            DAMAGE_FIELD,
            GOVERNORATE_FIELD,
            MUNICIPALITY_FIELD,
        ],
    )

    required_fields = {
        SITE_ID_FIELD,
        DAMAGE_FIELD,
        GOVERNORATE_FIELD,
        MUNICIPALITY_FIELD,
    }
    missing_fields = required_fields - set(buildings.columns)
    if missing_fields:
        raise ValueError(
            f"Building layer is missing required fields: {sorted(missing_fields)}"
        )

    if buildings.empty:
        raise ValueError("Building layer contains no features")

    if buildings[SITE_ID_FIELD].isna().any():
        raise ValueError("Building layer contains missing SiteID values")

    if buildings[DAMAGE_FIELD].isna().any():
        raise ValueError("Building layer contains missing damage class values")

    buildings = buildings.copy()
    buildings[MUNICIPALITY_FIELD] = (
        buildings[MUNICIPALITY_FIELD]
        .fillna("Unknown Municipality")
        .replace("", "Unknown Municipality")
    )

    damage_distribution = _distribution(buildings, DAMAGE_FIELD)
    for item in damage_distribution:
        damage_code = int(item["category"])
        item["damage_class"] = damage_code
        item["damage_label"] = DAMAGE_CLASS_LABELS.get(
            damage_code, "Unclassified"
        )
        del item["category"]

    governorate_distribution = _distribution(
        buildings, GOVERNORATE_FIELD
    )
    municipality_distribution = _distribution(
        buildings, MUNICIPALITY_FIELD
    )

    governorate_damage = (
        buildings.groupby(
            [GOVERNORATE_FIELD, DAMAGE_FIELD],
            dropna=False,
        )
        .size()
        .reset_index(name="building_count")
    )

    municipality_damage = (
        buildings.groupby(
            [MUNICIPALITY_FIELD, DAMAGE_FIELD],
            dropna=False,
        )
        .size()
        .reset_index(name="building_count")
    )

    return {
        "layer": BUILDINGS_LAYER,
        "total_buildings": int(len(buildings)),
        "damage_class_distribution": damage_distribution,
        "governorate_distribution": governorate_distribution,
        "municipality_distribution": municipality_distribution,
        "damage_by_governorate": [
            {
                "governorate": row[GOVERNORATE_FIELD],
                "damage_class": int(row[DAMAGE_FIELD]),
                "damage_label": DAMAGE_CLASS_LABELS.get(
                    int(row[DAMAGE_FIELD]), "Unclassified"
                ),
                "building_count": int(row["building_count"]),
            }
            for _, row in governorate_damage.iterrows()
        ],
        "damage_by_municipality": [
            {
                "municipality": row[MUNICIPALITY_FIELD],
                "damage_class": int(row[DAMAGE_FIELD]),
                "damage_label": DAMAGE_CLASS_LABELS.get(
                    int(row[DAMAGE_FIELD]), "Unclassified"
                ),
                "building_count": int(row["building_count"]),
            }
            for _, row in municipality_damage.iterrows()
        ],
    }
