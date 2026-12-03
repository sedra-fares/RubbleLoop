
"""Prepare PCBS population projections by Gaza locality."""

import argparse
from pathlib import Path

import pandas as pd
import geopandas as gpd
import yaml


YEARS = [str(year) for year in range(2017, 2027)]


def prepare_pcbs_statistics(repository_root: str | Path) -> dict:
    root = Path(repository_root).resolve()

    with (root / "config/supplementary_datasets.yaml").open(
        encoding="utf-8-sig"
    ) as file:
        config = yaml.safe_load(file)["supplementary_datasets"]

    settings = config["pcbs_statistics"]
    folder = root / settings["raw_directory"]
    files = sorted(folder.glob(settings["file_pattern"]))

    if len(files) != 5:
        raise ValueError(f"Expected 5 PCBS files, found {len(files)}")

    tables = []

    for path in files:
        df = pd.read_csv(
            path,
            encoding="utf-8-sig",
            dtype=str,
        )
        df.columns = df.columns.str.strip()

        df = df.rename(columns={
            "Locality  Name": "locality_name",
            "Locality  Code": "statistics_code",
        })

        required = {"locality_name", "statistics_code", *YEARS}
        missing = required - set(df.columns)

        if missing:
            raise ValueError(
                f"{path.name}: missing columns {sorted(missing)}"
            )

        df["statistics_code"] = (
            df["statistics_code"].astype("string").str.strip()
        )

        df["locality_name"] = (
            df["locality_name"].astype("string").str.strip()
        )

        df["source_file"] = path.name
        tables.append(df)

    stats = pd.concat(tables, ignore_index=True)

    # Keep governorate summary rows separate from locality records.
    summaries = stats[stats["statistics_code"].isna()].copy()
    locality_stats = stats[
        stats["statistics_code"].notna()
    ].copy()

    if len(summaries) != 5 or len(locality_stats) != 33:
        raise ValueError("Unexpected PCBS record counts")

    if locality_stats["statistics_code"].duplicated().any():
        raise ValueError("Duplicate locality statistics codes")

    # Read the validated locality layer.
    localities = gpd.read_file(
        root / "data/outputs/supplementary/gaza_localities.gpkg",
        layer="gaza_localities",
    )

    localities["statistics_code"] = (
        localities["locality_code"].astype("string").str[-6:]
    )

    lookup = localities[
        ["locality_code", "statistics_code"]
    ].copy()

    if lookup["statistics_code"].duplicated().any():
        raise ValueError("Duplicate geographic statistics codes")

    matched = locality_stats.merge(
        lookup,
        on="statistics_code",
        how="left",
        validate="one_to_one",
        indicator=True,
    )

    if not matched["_merge"].eq("both").all():
        raise ValueError("Unmatched PCBS locality codes")

    if set(matched["locality_code"]) != set(
        localities["locality_code"]
    ):
        raise ValueError("Incomplete locality code coverage")

    # Convert wide year columns to long format.
    result = matched.melt(
        id_vars=[
            "locality_code",
            "statistics_code",
            "locality_name",
            "source_file",
        ],
        value_vars=YEARS,
        var_name="year",
        value_name="population",
    )

    population = pd.to_numeric(
        result["population"],
        errors="raise",
    )

    if (
        population.isna().any()
        or (population < 0).any()
        or (population % 1 != 0).any()
    ):
        raise ValueError("Invalid population values")

    result["population"] = population.astype("int64")
    result["year"] = result["year"].astype("int64")
    result["source"] = "PCBS"
    result["data_type"] = "pre_2023_population_projection"

    result = result[
        [
            "locality_code",
            "statistics_code",
            "locality_name",
            "year",
            "population",
            "source",
            "data_type",
            "source_file",
        ]
    ].sort_values(
        ["locality_code", "year"]
    ).reset_index(drop=True)

    if len(result) != 330:
        raise ValueError("Expected 330 locality-year records")

    if result.duplicated(["locality_code", "year"]).any():
        raise ValueError("Duplicate locality-year records")

    output = (
        root /
        "data/outputs/supplementary/pcbs_population_by_locality.csv"
    )

    output.parent.mkdir(parents=True, exist_ok=True)

    if output.exists():
        raise FileExistsError(
            f"Staged output already exists: {output}"
        )

    result.to_csv(output, index=False, encoding="utf-8")

    saved = pd.read_csv(
        output,
        dtype={
            "locality_code": str,
            "statistics_code": str,
        }
    )

    if len(saved) != 330 or saved["population"].isna().any():
        raise ValueError("Saved PCBS statistics failed validation")

    return {
        "status": "PASS",
        "source_files": len(files),
        "governorate_summary_rows": len(summaries),
        "matched_localities": matched["locality_code"].nunique(),
        "population_records": len(saved),
        "years": f"{min(saved['year'])}-{max(saved['year'])}",
        "output": str(output),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    args = parser.parse_args()

    result = prepare_pcbs_statistics(args.repository_root)

    for key, value in result.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
