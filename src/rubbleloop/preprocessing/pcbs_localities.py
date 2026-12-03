
"""Prepare Gaza PCBS locality boundaries without changing approved data."""

import argparse
from pathlib import Path

import geopandas as gpd
import yaml

EXPECTED_LOCALITIES = 33
EXPECTED_GOVERNORATES = 5
EXPECTED_CRS = "EPSG:4326"


def prepare_pcbs_localities(repository_root: str | Path) -> dict:
    root = Path(repository_root).resolve()

    # Read the supplementary dataset configuration.
    config_path = root / "config/supplementary_datasets.yaml"

    with config_path.open(encoding="utf-8-sig") as file:
        config = yaml.safe_load(file)["supplementary_datasets"][
            "pcbs_localities"
        ]

    source_path = root / config["raw_path"]

    if not source_path.is_file():
        raise FileNotFoundError(source_path)

    # Load the complete original PCBS dataset.
    source = gpd.read_file(source_path)

    required = {
        config["region_field"],
        config["locality_code_field"],
        config["governorate_code_field"],
        "NAMEAR",
        "NAMEEN",
    }

    missing = required - set(source.columns)
    if missing:
        raise ValueError(f"Missing source fields: {sorted(missing)}")

    if source.crs is None or source.crs.to_epsg() != 4326:
        raise ValueError("Unexpected source CRS")

    # Select Gaza localities.
    region = source[config["region_field"]].astype("string").str.strip()

    localities = source.loc[
        region == str(config["region_value"])
    ].copy()

    # Preserve PCBS codes as strings.
    localities["locality_code"] = (
        localities[config["locality_code_field"]]
        .astype("string")
        .str.strip()
    )

    localities["governorate_code"] = (
        localities[config["governorate_code_field"]]
        .astype("string")
        .str.strip()
    )

    codes = localities["locality_code"]

    if len(localities) != EXPECTED_LOCALITIES:
        raise ValueError("Unexpected Gaza locality count")

    if codes.isna().any() or codes.eq("").any():
        raise ValueError("Missing locality codes")

    if codes.duplicated().any():
        raise ValueError("Duplicate locality codes")

    if localities["governorate_code"].nunique() != EXPECTED_GOVERNORATES:
        raise ValueError("Unexpected governorate count")

    if not localities.geom_type.isin(
        ["Polygon", "MultiPolygon"]
    ).all():
        raise ValueError("Unexpected geometry types")

    if (
        localities.geometry.isna().any()
        or localities.geometry.is_empty.any()
        or not localities.geometry.is_valid.all()
    ):
        raise ValueError("Invalid or missing geometries")

    # Stage outputs separately from approved data.
    output = (
        root / "data/outputs/supplementary/gaza_localities.gpkg"
    )

    output.parent.mkdir(parents=True, exist_ok=True)

    # Prevent accidental replacement of earlier outputs.
    if output.exists():
        raise FileExistsError(
            f"Staged output already exists: {output}"
        )

    localities.to_file(
        output,
        layer=config["output_layer"],
        driver="GPKG",
        engine="pyogrio",
        index=False,
    )

    # Read back and validate the saved output.
    saved = gpd.read_file(
        output,
        layer=config["output_layer"],
        engine="pyogrio",
    )

    if (
        len(saved) != len(localities)
        or saved.crs.to_epsg() != 4326
        or set(saved["locality_code"]) != set(codes)
        or not saved.geometry.is_valid.all()
        or not saved.geometry.geom_equals(
            localities.reset_index(drop=True).geometry
        ).all()
    ):
        raise ValueError("Saved output failed validation")

    return {
        "status": "PASS",
        "source_features": len(source),
        "gaza_localities": len(saved),
        "governorates": saved["governorate_code"].nunique(),
        "unique_codes": saved["locality_code"].nunique(),
        "output": str(output),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    args = parser.parse_args()

    result = prepare_pcbs_localities(args.repository_root)

    for key, value in result.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
