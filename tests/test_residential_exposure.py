"""Tests for the residential exposure analysis."""

import geopandas as gpd
import pytest
from shapely.geometry import box

from rubbleloop.analysis.residential_exposure import (
    analyze_residential_exposure,
)


def sample_residential():
    return gpd.GeoDataFrame(
        {
            "osm_id": ["r1", "r2"],
            "fclass": ["residential", "residential"],
            "name": ["Area A", "Area B"],
        },
        geometry=[
            box(0, 0, 10, 10),
            box(20, 20, 30, 30),
        ],
        crs="EPSG:32636",
    )


def sample_buildings():
    return gpd.GeoDataFrame(
        {
            "OBJECTID": [101, 102, 103],
            "SiteID": [1, 2, 3],
            "Main_Damage_Site_Class_13": [1, 2, 3],
        },
        geometry=[
            box(1, 1, 2, 2),
            box(3, 3, 4, 4),
            box(40, 40, 41, 41),
        ],
        crs="EPSG:32636",
    )


def mock_layers(monkeypatch, residential, buildings):
    def mock_load(repository_root, layer_name, columns=None):
        if layer_name == "residential_areas_gaza":
            return residential
        if layer_name == "unosat_buildings_gaza":
            return buildings
        raise ValueError(f"Unexpected layer: {layer_name}")

    monkeypatch.setattr(
        "rubbleloop.analysis.residential_exposure.load_vector_layer",
        mock_load,
    )


def test_residential_exposure_counts_sites(monkeypatch):
    residential = sample_residential()
    buildings = sample_buildings()
    mock_layers(monkeypatch, residential, buildings)

    result = analyze_residential_exposure(".")

    assert result["total_residential_areas"] == 2
    assert result["total_unosat_damage_sites"] == 3
    assert result["exposed_damage_sites"] == 2
    assert result["residential_areas_with_exposure"] == 1


def test_damage_class_distribution(monkeypatch):
    residential = sample_residential()
    buildings = sample_buildings()
    mock_layers(monkeypatch, residential, buildings)

    result = analyze_residential_exposure(".")

    distribution = result["damage_class_distribution"]

    assert sum(item["count"] for item in distribution) == 2
    assert len(distribution) == 2
    assert all(item["count"] == 1 for item in distribution)


def test_exposure_by_residential_area(monkeypatch):
    residential = sample_residential()
    buildings = sample_buildings()
    mock_layers(monkeypatch, residential, buildings)

    result = analyze_residential_exposure(".")

    exposure = result["exposure_by_residential_area"]

    assert len(exposure) == 2
    assert exposure[0]["exposed_site_count"] == 2
    assert exposure[1]["exposed_site_count"] == 0


def test_empty_residential_layer_is_rejected(monkeypatch):
    residential = sample_residential().iloc[0:0]
    buildings = sample_buildings()
    mock_layers(monkeypatch, residential, buildings)

    with pytest.raises(ValueError, match="is empty"):
        analyze_residential_exposure(".")


def test_missing_site_id_is_rejected(monkeypatch):
    residential = sample_residential()
    buildings = sample_buildings()
    buildings.loc[0, "SiteID"] = None
    mock_layers(monkeypatch, residential, buildings)

    with pytest.raises(ValueError, match="missing SiteID"):
        analyze_residential_exposure(".")


def test_nonresidential_class_is_rejected(monkeypatch):
    residential = sample_residential()
    residential.loc[0, "fclass"] = "industrial"
    buildings = sample_buildings()
    mock_layers(monkeypatch, residential, buildings)

    with pytest.raises(ValueError, match="another land-use class"):
        analyze_residential_exposure(".")


def test_inputs_are_not_modified(monkeypatch):
    residential = sample_residential()
    buildings = sample_buildings()

    residential_original = residential.copy()
    buildings_original = buildings.copy()

    mock_layers(monkeypatch, residential, buildings)

    analyze_residential_exposure(".")

    assert residential.equals(residential_original)
    assert buildings.equals(buildings_original)
