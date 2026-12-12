"""Tests for residential debris exposure analysis."""

import geopandas as gpd
import pytest
from shapely.geometry import box

from rubbleloop.analysis import residential_debris_exposure as analysis


@pytest.fixture
def sample_layers():
    debris = gpd.GeoDataFrame(
        {
            "debris_0725": [100.0, 50.0],
            "geometry": [
                box(0, 0, 10, 10),
                box(10, 0, 20, 10),
            ],
        },
        crs="EPSG:32636",
    )

    residential = gpd.GeoDataFrame(
        {
            "osm_id": [1, 2],
            "name": ["Area A", "Area B"],
            "geometry": [
                box(0, 0, 10, 10),
                box(10, 0, 20, 10),
            ],
        },
        crs="EPSG:32636",
    )

    return debris, residential


def test_allocates_debris_to_residential_areas(
    monkeypatch, sample_layers
):
    debris, residential = sample_layers

    def mock_load_vector_layer(repository_root, layer_name):
        if layer_name == analysis.DEBRIS_LAYER:
            return debris.copy()
        if layer_name == analysis.RESIDENTIAL_LAYER:
            return residential.copy()
        raise ValueError(f"Unexpected layer: {layer_name}")

    monkeypatch.setattr(
        analysis, "load_vector_layer", mock_load_vector_layer
    )

    result = analysis.analyze_residential_debris_exposure(".")

    assert len(result) == 2
    assert result["allocated_debris_tonnes"].sum() == pytest.approx(150.0)

    area_a = result.loc[result["osm_id"] == 1].iloc[0]
    area_b = result.loc[result["osm_id"] == 2].iloc[0]

    assert area_a["allocated_debris_tonnes"] == pytest.approx(100.0)
    assert area_b["allocated_debris_tonnes"] == pytest.approx(50.0)

    assert area_a["debris_cell_count"] == 1
    assert area_b["debris_cell_count"] == 1


def test_calculates_area_and_debris_density(
    monkeypatch, sample_layers
):
    debris, residential = sample_layers

    def mock_load_vector_layer(repository_root, layer_name):
        if layer_name == analysis.DEBRIS_LAYER:
            return debris.copy()
        return residential.copy()

    monkeypatch.setattr(
        analysis, "load_vector_layer", mock_load_vector_layer
    )

    result = analysis.analyze_residential_debris_exposure(".")

    area_a = result.loc[result["osm_id"] == 1].iloc[0]

    assert area_a["residential_area_km2"] == pytest.approx(0.0001)
    assert area_a["debris_tonnes_per_km2"] == pytest.approx(1_000_000.0)


def test_rejects_missing_debris_field(monkeypatch, sample_layers):
    debris, residential = sample_layers
    debris = debris.drop(columns=["debris_0725"])

    def mock_load_vector_layer(repository_root, layer_name):
        if layer_name == analysis.DEBRIS_LAYER:
            return debris.copy()
        return residential.copy()

    monkeypatch.setattr(
        analysis, "load_vector_layer", mock_load_vector_layer
    )

    with pytest.raises(ValueError, match="Missing debris field"):
        analysis.analyze_residential_debris_exposure(".")


def test_overlapping_residential_areas_do_not_double_count(
    monkeypatch,
):
    debris = gpd.GeoDataFrame(
        {
            "debris_0725": [100.0],
            "geometry": [box(0, 0, 10, 10)],
        },
        crs="EPSG:32636",
    )

    residential = gpd.GeoDataFrame(
        {
            "osm_id": [1, 2],
            "name": ["Area A", "Area B"],
            "geometry": [
                box(0, 0, 7, 10),
                box(5, 0, 10, 10),
            ],
        },
        crs="EPSG:32636",
    )

    def mock_load_vector_layer(repository_root, layer_name):
        if layer_name == analysis.DEBRIS_LAYER:
            return debris.copy()
        return residential.copy()

    monkeypatch.setattr(
        analysis, "load_vector_layer", mock_load_vector_layer
    )

    result = analysis.analyze_residential_debris_exposure(".")

    assert result["allocated_debris_tonnes"].sum() == pytest.approx(100.0)

    area_a = result.loc[result["osm_id"] == 1].iloc[0]
    area_b = result.loc[result["osm_id"] == 2].iloc[0]

    assert area_a["allocated_debris_tonnes"] == pytest.approx(58.333333)
    assert area_b["allocated_debris_tonnes"] == pytest.approx(41.666667)
