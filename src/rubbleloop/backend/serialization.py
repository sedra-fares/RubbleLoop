"""Shared JSON serialization for spatial and analysis outputs."""

import json
from datetime import date, datetime
from math import isfinite
from typing import Any

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import CRS as PyprojCRS
from rasterio.crs import CRS as RasterioCRS


def json_safe(value: Any) -> Any:
    """Convert spatial and scientific Python values into JSON-safe values."""

    if value is None or value is pd.NA or value is pd.NaT:
        return None

    if isinstance(value, (date, datetime)):
        return value.isoformat()

    if isinstance(value, (RasterioCRS, PyprojCRS)):
        return value.to_string()

    if isinstance(value, np.generic):
        return json_safe(value.item())

    if isinstance(value, float):
        return value if isfinite(value) else None

    if isinstance(value, (str, int, bool)):
        return value

    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}

    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]

    raise TypeError(
        f"Unsupported JSON value type: {type(value).__name__}"
    )


def serialize_feature_collection(
    gdf: gpd.GeoDataFrame,
    *,
    layer_name: str,
    id_fields: tuple[str, ...] | list[str],
    index_field: str | None = None,
) -> dict:
    """Serialize a GeoDataFrame using stable source feature identifiers."""

    if gdf.crs is None:
        raise ValueError("Missing spatial CRS")

    if not id_fields:
        raise ValueError("At least one feature identifier field is required")

    gdf = gdf.copy()
    gdf.geometry = gdf.geometry.force_2d()
    gdf = gdf.to_crs("EPSG:4326")

    result = json.loads(
        gdf.to_json(
            na="null",
            drop_id=True,
            default=json_safe,
        )
    )

    identifiers = []

    for position, feature in enumerate(result["features"]):
        values = []

        for field in id_fields:
            if field in gdf.columns:
                value = gdf[field].iloc[position]
            elif field == index_field:
                value = gdf.index[position]
            else:
                raise ValueError(
                    f"Identifier field '{field}' is unavailable "
                    f"for layer '{layer_name}'"
                )

            value = json_safe(value)

            if value is None:
                raise ValueError(
                    f"Null feature identifier '{field}' "
                    f"in layer '{layer_name}'"
                )

            values.append(value)

        feature_id = (
            values[0]
            if len(values) == 1
            else json.dumps(values, separators=(",", ":"), ensure_ascii=False)
        )

        identifiers.append(
            json.dumps(feature_id, separators=(",", ":"), ensure_ascii=False)
        )
        feature["id"] = feature_id

    if len(identifiers) != len(set(identifiers)):
        raise ValueError(
            f"Duplicate feature identifiers found in layer '{layer_name}'"
        )

    return {
        "type": "FeatureCollection",
        "features": result["features"],
        "layer_name": layer_name,
        "feature_count": len(result["features"]),
    }
