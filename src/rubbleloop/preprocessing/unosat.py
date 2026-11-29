"""Read UNOSAT layers while preserving native IDs and nullable integers."""

import geopandas as gpd
from pyogrio import read_info


def read_damage_layer(path, layer: str) -> gpd.GeoDataFrame:
    # Pyogrio exposes OpenFileGDB's native OBJECTID as the feature index.
    source = gpd.read_file(path, layer=layer, fid_as_index=True)
    source = source.rename_axis("OBJECTID").reset_index()
    schema = read_info(path, layer=layer)
    # GDAL reads integer fields with nulls as floats by default. Restore their
    # native integer width with pandas nullable integers before writing.
    nullable_integers = {
        name: dtype.capitalize()
        for name, dtype in zip(schema["fields"], schema["dtypes"])
        if dtype in {"int16", "int32", "int64"} and source[name].isna().any()
    }
    source = source.astype(nullable_integers)
    return source
