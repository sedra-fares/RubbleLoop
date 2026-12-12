"""Tests for locality-level geographic priority comparison."""

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import box

from rubbleloop.analysis.locality_priority_comparison import (
    analyze_locality_priority_comparison,
)


def sample_residential():
    return gpd.GeoDataFrame(
        {
            "osm_id": ["r1", "r2"],
            "name": ["Area A", "Area B"],
        },
        geometry=[
            box(0, 0, 10, 10),
            box(20, 20, 30, 30),
        ],
        crs="EPSG:32636",
    )


def sample_neighborhoods():
    return gpd.GeoDataFrame(
        {
            "neighborhood_code": ["n1", "n2"],
        },
        geometry=[
            box(0, 0, 10, 10),
            box(20, 20, 30, 30),
        ],
        crs="EPSG:32636",
    )


def sample_localities():
    return gpd.GeoDataFrame(
        {
            "locality_code": ["l1", "l2", "l3"],
            "NAMEEN": ["Locality A", "Locality B", "Locality C"],
            "NAMEAR": ["أ", "ب", "ج"],
            "governorate_code": ["g1", "g1", "g2"],
        },
        geometry=[
            box(0, 0, 10, 10),
            box(20, 20, 30, 30),
            box(40, 40, 50, 50),
        ],
        crs="EPSG:32636",
    )


def sample_intersections():
    return pd.DataFrame(
        {
            "neighborhood_code": ["n1", "n2"],
            "locality_code": ["l1", "l2"],
            "is_dominant": [True, True],
        }
    )


def sample_population():
    return pd.DataFrame(
        {
            "locality_code": ["l1", "l2", "l3"],
            "year": [2026, 2026, 2026],
            "population": [1000, 2000, 3000],
        }
    )


def sample_priority_scores():
    return {
        "priority_by_residential_area": [
            {
                "osm_id": "r1",
                "priority_score": 80.0,
                "priority_rank": 1,
            },
            {
                "osm_id": "r2",
                "priority_score": 60.0,
                "priority_rank": 2,
            },
        ]
    }


def mock_data(monkeypatch):
    residential = sample_residential()
    neighborhoods = sample_neighborhoods()
    localities = sample_localities()

    def mock_read_file(path, layer=None, **kwargs):
        if layer == "residential_areas_gaza":
            return residential.copy()

        if layer == "gaza_neighborhoods":
            return neighborhoods.copy()

        if layer == "gaza_localities":
            return localities.copy()

        raise ValueError(f"Unexpected layer: {layer}")

    def mock_read_csv(path, **kwargs):
        path = str(path)

        if "neighborhood_locality_intersections.csv" in path:
            return sample_intersections()

        if "pcbs_population_by_locality.csv" in path:
            return sample_population()

        raise ValueError(f"Unexpected CSV: {path}")

    monkeypatch.setattr(
        "rubbleloop.analysis.locality_priority_comparison.gpd.read_file",
        mock_read_file,
    )

    monkeypatch.setattr(
        "rubbleloop.analysis.locality_priority_comparison.pd.read_csv",
        mock_read_csv,
    )

    monkeypatch.setattr(
        "rubbleloop.analysis.locality_priority_comparison.analyze_priority_scoring",
        lambda repository_root: sample_priority_scores(),
    )


def test_summary_contains_expected_counts(monkeypatch):
    mock_data(monkeypatch)

    result = analyze_locality_priority_comparison(".")

    assert result["summary"]["total_localities"] == 3
    assert result["summary"]["localities_with_residential_areas"] == 2
    assert result["summary"]["total_residential_areas"] == 2


def test_locality_priority_scores_are_aggregated_correctly(monkeypatch):
    mock_data(monkeypatch)

    result = analyze_locality_priority_comparison(".")

    comparison = result["locality_priority_comparison"]

    locality_a = next(
        item for item in comparison
        if item["locality_code"] == "l1"
    )

    locality_b = next(
        item for item in comparison
        if item["locality_code"] == "l2"
    )

    assert locality_a["mean_priority_score"] == pytest.approx(80.0)
    assert locality_a["max_priority_score"] == pytest.approx(80.0)
    assert locality_a["highest_priority_rank"] == 1

    assert locality_b["mean_priority_score"] == pytest.approx(60.0)
    assert locality_b["max_priority_score"] == pytest.approx(60.0)
    assert locality_b["highest_priority_rank"] == 2


def test_all_localities_are_included(monkeypatch):
    mock_data(monkeypatch)

    result = analyze_locality_priority_comparison(".")

    locality_codes = {
        item["locality_code"]
        for item in result["locality_priority_comparison"]
    }

    assert locality_codes == {"l1", "l2", "l3"}


def test_locality_without_residential_areas_has_zero_count(monkeypatch):
    mock_data(monkeypatch)

    result = analyze_locality_priority_comparison(".")

    locality_c = next(
        item for item in result["locality_priority_comparison"]
        if item["locality_code"] == "l3"
    )

    assert locality_c["residential_area_count"] == 0
    assert pd.isna(locality_c["mean_priority_score"])


def test_residential_areas_are_not_duplicated(monkeypatch):
    mock_data(monkeypatch)

    result = analyze_locality_priority_comparison(".")

    assert result["summary"]["total_residential_areas"] == 2

    total_mapped_areas = sum(
        item["residential_area_count"]
        for item in result["locality_priority_comparison"]
    )

    assert total_mapped_areas == 2


def test_population_is_attached_to_correct_locality(monkeypatch):
    mock_data(monkeypatch)

    result = analyze_locality_priority_comparison(".")

    locality_a = next(
        item for item in result["locality_priority_comparison"]
        if item["locality_code"] == "l1"
    )

    assert locality_a["population"] == 1000


def test_mapping_method_is_largest_area_overlap(monkeypatch):
    mock_data(monkeypatch)

    result = analyze_locality_priority_comparison(".")

    assert result["summary"]["mapping_method"] == "Largest Area Overlap"