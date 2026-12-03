
"""Validation tests for staged supplementary datasets."""

from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data/outputs/supplementary"



@pytest.fixture(scope="module")
def supplementary():
    paths = {
        "localities": OUTPUT / "gaza_localities.gpkg",
        "population": OUTPUT / "pcbs_population_by_locality.csv",
        "neighborhoods": OUTPUT / "gaza_neighborhoods.gpkg",
        "relationships": OUTPUT / "neighborhood_locality_intersections.csv",
    }

    missing = [
        str(path)
        for path in paths.values()
        if not path.is_file()
    ]

    if missing:
        pytest.skip(
            "Supplementary processed-data snapshot is not installed. "
            "Missing: " + ", ".join(missing)
        )

    return {
        "localities": gpd.read_file(
            paths["localities"], layer="gaza_localities"
        ),
        "population": pd.read_csv(
            paths["population"], dtype={"locality_code": str}
        ),
        "neighborhoods": gpd.read_file(
            paths["neighborhoods"], layer="gaza_neighborhoods"
        ),
        "relationships": pd.read_csv(
            paths["relationships"],
            dtype={
                "locality_code": str,
                "neighborhood_code": str,
            },
        ),
    }

def test_localities(supplementary):
    gdf = supplementary["localities"]

    assert len(gdf) == 33
    assert gdf["locality_code"].nunique() == 33
    assert gdf["governorate_code"].nunique() == 5
    assert gdf.crs.to_epsg() == 4326
    assert gdf.is_valid.all()
    assert not gdf.geometry.is_empty.any()


def test_population(supplementary):
    df = supplementary["population"]
    codes = set(supplementary["localities"]["locality_code"])

    assert len(df) == 330
    assert set(df["locality_code"]) == codes
    assert set(df["year"]) == set(range(2017, 2027))
    assert not df.duplicated(["locality_code", "year"]).any()
    assert df["population"].notna().all()
    assert (df["population"] >= 0).all()
    assert (df["population"] % 1 == 0).all()


def test_neighborhoods(supplementary):
    gdf = supplementary["neighborhoods"]

    assert len(gdf) == 193
    assert gdf["neighborhood_code"].nunique() == 193
    assert gdf.crs.to_epsg() == 4326
    assert gdf.is_valid.all()
    assert not gdf.geometry.is_empty.any()


def test_relationships(supplementary):
    relations = supplementary["relationships"]
    neighborhoods = supplementary["neighborhoods"]
    localities = supplementary["localities"]

    assert len(relations) == 245

    assert set(relations["neighborhood_code"]) == set(
        neighborhoods["neighborhood_code"]
    )

    assert set(relations["locality_code"]).issubset(
        set(localities["locality_code"])
    )

    assert not relations.duplicated(
        ["neighborhood_code", "locality_code"]
    ).any()

    assert (relations["intersection_m2"] > 1).all()
    assert relations["neighborhood_share_pct"].between(
        0, 100.001
    ).all()

    counts = relations.groupby("neighborhood_code")[
        "locality_code"
    ].nunique()

    assert (counts > 1).sum() == 45
    assert relations.groupby("neighborhood_code")[
        "is_dominant"
    ].sum().eq(1).all()
