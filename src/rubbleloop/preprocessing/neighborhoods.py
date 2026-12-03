
"""Prepare provisional Gaza neighborhoods and locality intersections."""

import argparse
from pathlib import Path

import geopandas as gpd
import pandas as pd
import yaml


METRIC_CRS = "EPSG:32636"


def prepare_neighborhoods(repository_root: str | Path) -> dict:
    root = Path(repository_root).resolve()

    with (root / "config/supplementary_datasets.yaml").open(
        encoding="utf-8-sig"
    ) as file:
        config = yaml.safe_load(file)["supplementary_datasets"]

    settings = config["neighborhoods"]
    source_path = root / settings["raw_path"]

    neighborhoods = gpd.read_file(source_path)

    if len(neighborhoods) != 193:
        raise ValueError("Expected 193 neighborhoods")

    if neighborhoods.crs is None or neighborhoods.crs.to_epsg() != 4326:
        raise ValueError("Unexpected neighborhood CRS")

    required = {
        "PCODE_Neig",
        "Neighbourh",
        "PCOE_Munic",
        "Name_Munic",
        "PCODE_Gove",
        "Governorat",
    }

    if not required.issubset(neighborhoods.columns):
        raise ValueError("Missing neighborhood attributes")

    neighborhoods["neighborhood_code"] = (
        neighborhoods["PCODE_Neig"].astype("string").str.strip()
    )

    codes = neighborhoods["neighborhood_code"]

    if (
        codes.isna().any()
        or codes.eq("").any()
        or codes.duplicated().any()
    ):
        raise ValueError("Invalid neighborhood codes")

    if not (
        neighborhoods.geom_type.isin(["Polygon", "MultiPolygon"])
        & neighborhoods.geometry.notna()
        & ~neighborhoods.geometry.is_empty
        & neighborhoods.geometry.is_valid
    ).all():
        raise ValueError("Invalid neighborhood geometries")

    localities = gpd.read_file(
        root / "data/outputs/supplementary/gaza_localities.gpkg",
        layer="gaza_localities",
    )

    if (
        len(localities) != 33
        or localities["locality_code"].nunique() != 33
        or localities.crs is None
        or not localities.geometry.is_valid.all()
    ):
        raise ValueError("Invalid staged localities")

    # Keep original geographic boundaries unchanged.
    nb_metric = neighborhoods.to_crs(METRIC_CRS)
    loc_metric = localities.to_crs(METRIC_CRS)

    nb_areas = pd.Series(
        nb_metric.geometry.area.to_numpy(),
        index=nb_metric["neighborhood_code"].to_numpy(),
    )

    # Spatial relationships are not official administrative joins.
    intersections = gpd.overlay(
        nb_metric[["neighborhood_code", "geometry"]],
        loc_metric[["locality_code", "geometry"]],
        how="intersection",
        keep_geom_type=False,
    )

    intersections["intersection_m2"] = intersections.geometry.area

    # Ignore zero-area contacts and tiny numerical slivers.
    intersections = intersections.loc[
        intersections["intersection_m2"] > 1
    ].copy()

    intersections["neighborhood_area_m2"] = (
        intersections["neighborhood_code"].map(nb_areas)
    )

    intersections["neighborhood_share_pct"] = (
        100
        * intersections["intersection_m2"]
        / intersections["neighborhood_area_m2"]
    )

    # Most extensive locality intersection for each neighborhood.
    intersections = intersections.sort_values(
        ["neighborhood_code", "intersection_m2"],
        ascending=[True, False],
    )

    intersections["is_dominant"] = ~intersections.duplicated(
        "neighborhood_code"
    )

    if intersections["neighborhood_code"].nunique() != 193:
        raise ValueError("Some neighborhoods have no locality intersection")

    if (
        intersections["intersection_m2"].le(0).any()
        or intersections["neighborhood_share_pct"].gt(100.001).any()
    ):
        raise ValueError("Invalid intersection measurements")

    # Stage outputs separately from the approved snapshot.
    folder = root / "data/outputs/supplementary"

    vector_output = folder / "gaza_neighborhoods.gpkg"
    table_output = folder / "neighborhood_locality_intersections.csv"

    if vector_output.exists() or table_output.exists():
        raise FileExistsError("A staged neighborhood output already exists")

    folder.mkdir(parents=True, exist_ok=True)

    neighborhoods.to_file(
        vector_output,
        layer=settings["output_layer"],
        driver="GPKG",
        engine="pyogrio",
        index=False,
    )

    table_columns = [
        "neighborhood_code",
        "locality_code",
        "intersection_m2",
        "neighborhood_area_m2",
        "neighborhood_share_pct",
        "is_dominant",
    ]

    intersections[table_columns].to_csv(
        table_output,
        index=False,
    )

    # Verify saved files.
    saved = gpd.read_file(
        vector_output,
        layer=settings["output_layer"],
    )

    relations = pd.read_csv(
        table_output,
        dtype={
            "neighborhood_code": str,
            "locality_code": str,
        },
    )

    if (
        len(saved) != 193
        or saved["neighborhood_code"].nunique() != 193
        or not saved.geometry.is_valid.all()
        or not saved.geometry.reset_index(drop=True).geom_equals(
            neighborhoods.geometry.reset_index(drop=True)
        ).all()
        or relations["neighborhood_code"].nunique() != 193
        or relations.duplicated(
            ["neighborhood_code", "locality_code"]
        ).any()
    ):
        raise ValueError("Saved neighborhood outputs failed validation")

    counts = relations.groupby("neighborhood_code")[
        "locality_code"
    ].nunique()

    dominant = relations.loc[relations["is_dominant"]]

    return {
        "status": "PASS",
        "neighborhoods": len(saved),
        "locality_intersection_records": len(relations),
        "multi_locality_neighborhoods": int((counts > 1).sum()),
        "dominant_below_95_pct": int(
            (dominant["neighborhood_share_pct"] < 95).sum()
        ),
        "approval": "PROVISIONAL",
        "vector_output": str(vector_output),
        "relationship_output": str(table_output),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    args = parser.parse_args()

    result = prepare_neighborhoods(args.repository_root)

    for key, value in result.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
