
"""Read staged supplementary Gaza data without modifying source files."""

from pathlib import Path

import geopandas as gpd
import pandas as pd


def _output_directory(repository_root="."):
    root = Path(repository_root).resolve()
    return root / "data" / "outputs" / "supplementary"


def _require_file(path):
    if not path.is_file():
        raise FileNotFoundError(
            f"Supplementary data file is missing: {path}. "
            "Obtain the processed data snapshot before using this loader."
        )
    return path


def load_localities(repository_root="."):
    """Return the 33 PCBS Gaza locality polygons."""
    path = _require_file(
        _output_directory(repository_root) / "gaza_localities.gpkg"
    )

    return gpd.read_file(path, layer="gaza_localities")


def load_neighborhoods(repository_root="."):
    """Return the 193 Gaza neighborhood polygons."""
    path = _require_file(
        _output_directory(repository_root) / "gaza_neighborhoods.gpkg"
    )

    return gpd.read_file(path, layer="gaza_neighborhoods")


def load_pcbs_population(repository_root=".", year=None):
    """Read PCBS pre-2023 population projections, 2017-2026."""
    path = _require_file(
        _output_directory(repository_root)
        / "pcbs_population_by_locality.csv"
    )

    data = pd.read_csv(
        path,
        dtype={"locality_code": str},
    )

    if year is not None:
        if type(year) is not int or year not in range(2017, 2027):
            raise ValueError("year must be an integer from 2017 to 2026")

        data = data.loc[data["year"] == year].copy()

    return data


def load_neighborhood_locality_relationships(repository_root="."):
    """Read spatial intersection relationships, not official assignments."""
    path = _require_file(
        _output_directory(repository_root)
        / "neighborhood_locality_intersections.csv"
    )

    return pd.read_csv(
        path,
        dtype={
            "neighborhood_code": str,
            "locality_code": str,
        },
    )
