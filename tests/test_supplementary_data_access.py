
"""Tests for the supplementary data access interface."""

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from rubbleloop.data_access.supplementary import (
    load_localities,
    load_neighborhoods,
    load_pcbs_population,
    load_neighborhood_locality_relationships,
)


@pytest.fixture
def repository(tmp_path):
    """Build a tiny synthetic processed-data snapshot."""
    folder = tmp_path / "data/outputs/supplementary"
    folder.mkdir(parents=True)

    localities = gpd.GeoDataFrame(
        {"locality_code": ["24552790"]},
        geometry=[box(34.0, 31.0, 34.1, 31.1)],
        crs="EPSG:4326",
    )
    localities.to_file(
        folder / "gaza_localities.gpkg",
        layer="gaza_localities",
        driver="GPKG",
        index=False,
    )

    neighborhoods = gpd.GeoDataFrame(
        {"neighborhood_code": ["N001"]},
        geometry=[box(34.01, 31.01, 34.05, 31.05)],
        crs="EPSG:4326",
    )
    neighborhoods.to_file(
        folder / "gaza_neighborhoods.gpkg",
        layer="gaza_neighborhoods",
        driver="GPKG",
        index=False,
    )

    pd.DataFrame({
        "locality_code": ["24552790", "24552790"],
        "year": [2025, 2026],
        "population": [1000, 1100],
    }).to_csv(
        folder / "pcbs_population_by_locality.csv",
        index=False,
    )

    pd.DataFrame({
        "neighborhood_code": ["N001"],
        "locality_code": ["24552790"],
        "intersection_m2": [100.0],
        "neighborhood_share_pct": [100.0],
        "is_dominant": [True],
    }).to_csv(
        folder / "neighborhood_locality_intersections.csv",
        index=False,
    )

    return tmp_path


def test_load_localities(repository):
    result = load_localities(repository)
    assert len(result) == 1
    assert result.crs.to_epsg() == 4326
    assert result.iloc[0]["locality_code"] == "24552790"


def test_load_neighborhoods(repository):
    result = load_neighborhoods(repository)
    assert len(result) == 1
    assert result.iloc[0]["neighborhood_code"] == "N001"


def test_load_population(repository):
    all_years = load_pcbs_population(repository)
    assert len(all_years) == 2

    result = load_pcbs_population(repository, year=2026)
    assert len(result) == 1
    assert result.iloc[0]["population"] == 1100
    assert result.iloc[0]["year"] == 2026
    assert result.iloc[0]["locality_code"] == "24552790"


@pytest.mark.parametrize("year", [2016, 2027, "2026", 2026.0, True])
def test_invalid_population_year(repository, year):
    with pytest.raises(ValueError, match="2017 to 2026"):
        load_pcbs_population(repository, year=year)


def test_load_relationships(repository):
    result = load_neighborhood_locality_relationships(repository)
    assert len(result) == 1
    assert result.iloc[0]["neighborhood_code"] == "N001"
    assert result.iloc[0]["locality_code"] == "24552790"
    assert bool(result.iloc[0]["is_dominant"])


def test_missing_data(tmp_path):
    with pytest.raises(FileNotFoundError, match="snapshot"):
        load_localities(tmp_path)
