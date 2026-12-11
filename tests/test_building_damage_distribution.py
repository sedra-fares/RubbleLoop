import geopandas as gpd
import pytest
from shapely.geometry import box

from rubbleloop.analysis.building_damage_distribution import (
    analyze_building_damage_distribution,
)


def sample_data():
    return gpd.GeoDataFrame(
        {
            "SiteID": [1, 2, 3, 4, 5, 6],
            "Main_Damage_Site_Class_13": [1, 2, 3, 4, 6, 11],
            "Governorate": [
                "Gaza",
                "Gaza",
                "Rafah",
                "Rafah",
                "Khan Yunis",
                "Khan Yunis",
            ],
            "Municipality": [
                "Gaza City",
                "Gaza City",
                "Rafah City",
                "Rafah City",
                None,
                "Khan Yunis City",
            ],
        },
        geometry=[box(i, 0, i + 1, 1) for i in range(6)],
        crs="EPSG:9707",
    )


def test_building_damage_distribution(monkeypatch):
    data = sample_data()

    monkeypatch.setattr(
        "rubbleloop.analysis.building_damage_distribution.load_vector_layer",
        lambda repository_root, layer_name, columns=None: data,
    )

    result = analyze_building_damage_distribution(".")

    assert result["total_buildings"] == 6
    assert len(result["damage_class_distribution"]) == 6
    assert len(result["governorate_distribution"]) == 3
    assert len(result["damage_by_governorate"]) == 6
    assert len(result["damage_by_municipality"]) == 6


def test_damage_class_counts_and_percentages(monkeypatch):
    data = sample_data()

    monkeypatch.setattr(
        "rubbleloop.analysis.building_damage_distribution.load_vector_layer",
        lambda repository_root, layer_name, columns=None: data,
    )

    result = analyze_building_damage_distribution(".")

    distribution = result["damage_class_distribution"]

    assert sum(item["building_count"] for item in distribution) == 6
    assert sum(item["percentage"] for item in distribution) == pytest.approx(100)

    destroyed = next(item for item in distribution if item["damage_class"] == 1)
    assert destroyed["building_count"] == 1
    assert destroyed["damage_label"] == "Destroyed"


def test_missing_municipality_is_preserved(monkeypatch):
    data = sample_data()

    monkeypatch.setattr(
        "rubbleloop.analysis.building_damage_distribution.load_vector_layer",
        lambda repository_root, layer_name, columns=None: data,
    )

    result = analyze_building_damage_distribution(".")

    unknown = next(
        item
        for item in result["municipality_distribution"]
        if item["category"] == "Unknown Municipality"
    )

    assert unknown["building_count"] == 1


def test_empty_layer_is_rejected(monkeypatch):
    data = sample_data().iloc[0:0]

    monkeypatch.setattr(
        "rubbleloop.analysis.building_damage_distribution.load_vector_layer",
        lambda repository_root, layer_name, columns=None: data,
    )

    with pytest.raises(ValueError, match="contains no features"):
        analyze_building_damage_distribution(".")


def test_missing_site_id_is_rejected(monkeypatch):
    data = sample_data()
    data.loc[0, "SiteID"] = None

    monkeypatch.setattr(
        "rubbleloop.analysis.building_damage_distribution.load_vector_layer",
        lambda repository_root, layer_name, columns=None: data,
    )

    with pytest.raises(ValueError, match="missing SiteID"):
        analyze_building_damage_distribution(".")
