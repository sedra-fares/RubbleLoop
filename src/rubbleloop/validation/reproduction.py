"""Compare isolated preprocessing outputs by their spatial and tabular contents."""

import numpy as np
from pandas.testing import assert_frame_equal
from pyogrio import list_layers, read_dataframe, read_info
import rasterio
from shapely import equals, equals_exact, normalize, to_wkb

from rubbleloop.preprocessing.worldpop import compare_pixels
from rubbleloop.validation.integrated import LAYERS, identifiers


def _indexed(path, layer, keys):
    frame = read_dataframe(path, layer=layer, fid_as_index=True)
    if any(identifiers(frame, keys).values()):
        raise ValueError(f"{layer}: incomplete or repeated comparison identifiers in {path}")
    return frame.reset_index(drop="fid" not in keys).set_index(list(keys)).sort_index()


def _compare_layer(approved, rebuilt, name, keys):
    left_info = read_info(approved, layer=name)
    right_info = read_info(rebuilt, layer=name)
    for field in ("fields", "dtypes", "geometry_type"):
        if not np.array_equal(left_info[field], right_info[field]):
            raise ValueError(f"{name}: different stored {field}")

    left = _indexed(approved, name, keys)
    right = _indexed(rebuilt, name, keys)
    if left.crs != right.crs or len(left) != len(right) or not left.index.equals(right.index):
        raise ValueError(f"{name}: different native CRS, feature count, or identifiers")
    assert_frame_equal(left.drop(columns=left.geometry.name), right.drop(columns=right.geometry.name),
                       check_exact=True, obj=f"{name} attributes and missing values")
    a, b = left.geometry, right.geometry
    if not a.geom_type.equals(b.geom_type) or not a.has_z.equals(b.has_z):
        raise ValueError(f"{name}: different geometry types or dimensions")
    xyz = a.has_z.to_numpy()
    # Topological equality on XY ignores representation order. Check Z separately.
    exact = equals_exact(a.array, b.array, tolerance=0)
    xy_differences = int((~equals(a.array[~exact], b.array[~exact])).sum())
    z_differences = int(np.count_nonzero(
        to_wkb(normalize(a.array[xyz]), output_dimension=3) !=
        to_wkb(normalize(b.array[xyz]), output_dimension=3)
    ))
    if xy_differences or z_differences:
        raise ValueError(f"{name}: {xy_differences} XY and {z_differences} XYZ geometry differences")
    return {"features": len(left), "native_crs": left.crs.to_string(),
            "geometry": left_info["geometry_type"], "xy_differences": 0, "xyz_differences": 0}


def compare_outputs(approved, rebuilt):
    """Verify all configured outputs against the approved spatial package."""
    left = approved.python_outputs["vector_path"]
    right = rebuilt.python_outputs["vector_path"]
    for path in (left, right):
        inventory = {name for name, _ in list_layers(path)}
        if inventory != LAYERS.keys():
            raise ValueError(f"{path}: unexpected vector inventory {sorted(inventory)}")
    vectors = {name: _compare_layer(left, right, name, spec.ids) for name, spec in LAYERS.items()}

    with rasterio.open(approved.python_outputs["raster_path"]) as left_raster, rasterio.open(
        rebuilt.python_outputs["raster_path"]
    ) as right_raster:
        for field in ("crs", "shape", "transform", "res", "count", "dtypes", "nodatavals"):
            if getattr(left_raster, field) != getattr(right_raster, field):
                raise ValueError(f"WorldPop: different {field}")
        pixels = compare_pixels(left_raster, right_raster)
        if pixels["mask_mismatches"] or pixels["value_mismatches"]:
            raise ValueError(f"WorldPop: pixel differences: {pixels}")
        raster = {"width": right_raster.width, "height": right_raster.height, **pixels}
    return {"vectors": vectors, "raster": raster}
