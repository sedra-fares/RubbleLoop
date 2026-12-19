"""Open configured spatial outputs without changing the stored files or CRS."""

from collections.abc import Mapping, Sequence, Set
from math import ceil, floor, isfinite
from numbers import Real

import numpy as np
import pyogrio
from pyogrio.errors import DataLayerError
import rasterio
from rasterio.crs import CRS
from rasterio.errors import CRSError, TransformError
from rasterio.warp import transform_bounds
from rasterio.windows import Window, from_bounds

from rubbleloop.core.config import load_configuration

# The native GeoPackage FID is kept as the GeoDataFrame index for every layer.
# Preserve these source identifiers as attributes even when selecting columns.
_SOURCE_IDS = {
    "gaza_boundary": ("adm1_pcode",),
    "osm_roads_gaza": ("osm_id",),
    "osm_buildings_gaza": ("osm_id",),
    "unosat_buildings_gaza": ("OBJECTID",),
    "unosat_roads_gaza": ("OBJECTID",),
    "residential_areas_gaza": ("osm_id",),
    "critical_facility_points_gaza": ("source_layer", "source_fid", "osm_id"),
    "critical_facility_polygons_gaza": ("source_layer", "source_fid", "osm_id"),
}

# Fields used to construct stable GeoJSON Feature IDs.
# Other layers use their native GeoPackage FID.
_FEATURE_ID_FIELDS = {
    "gaza_boundary": ("adm1_pcode",),
    "osm_roads_gaza": ("osm_id",),
    "osm_buildings_gaza": ("osm_id",),
    "unosat_buildings_gaza": ("OBJECTID",),
    "unosat_roads_gaza": ("OBJECTID",),
    "residential_areas_gaza": ("osm_id",),
    "critical_facility_points_gaza": ("source_layer", "source_fid"),
    "critical_facility_polygons_gaza": ("source_layer", "source_fid"),
}


def _approved_layers(config):
    return dict.fromkeys(
        layer["output_layer"]
        for dataset in config.datasets.values()
        if dataset["kind"] == "vector"
        for layer in dataset["layers"].values()
    )


def _require_file(path, label):
    if not path.is_file():
        raise FileNotFoundError(f"Configured {label} is missing or is not a file: {path}")
    return path


def _vector_path(repository_root, layer_name):
    config = load_configuration(repository_root)
    approved = _approved_layers(config)
    if not isinstance(layer_name, str) or layer_name not in approved:
        raise ValueError(f"Unknown approved vector layer {layer_name!r}. Choose from: {', '.join(approved)}")
    return _require_file(config.python_outputs["vector_path"], "processed GeoPackage")


def _vector_info(path, layer_name, **options):
    try:
        return pyogrio.read_info(path, layer=layer_name, **options)
    except DataLayerError as error:
        raise ValueError(f"Could not open approved vector layer {layer_name!r} in {path}: {error}") from error


def _population_path(repository_root):
    path = load_configuration(repository_root).python_outputs["raster_path"]
    return _require_file(path, "processed WorldPop GeoTIFF")


def _checked_bounds(bounds, label):
    if isinstance(bounds, (str, bytes, Mapping, Set)):
        raise ValueError(f"{label} must be an ordered sequence (minx, miny, maxx, maxy)")
    try:
        values = tuple(bounds)
    except TypeError as error:
        raise ValueError(f"{label} must be (minx, miny, maxx, maxy)") from error
    if len(values) != 4 or any(isinstance(value, bool) or not isinstance(value, Real) for value in values):
        raise ValueError(f"{label} must contain four numbers (minx, miny, maxx, maxy)")
    try:
        left, bottom, right, top = map(float, values)
    except OverflowError as error:
        raise ValueError(f"{label} coordinates must be finite") from error
    if not all(map(isfinite, (left, bottom, right, top))):
        raise ValueError(f"{label} coordinates must be finite")
    if left >= right or bottom >= top:
        raise ValueError(f"{label} must have minx < maxx and miny < maxy")
    return left, bottom, right, top


def _selected_fields(columns, info, required_ids):
    if isinstance(columns, (str, bytes)) or not isinstance(columns, Sequence) or any(
        not isinstance(name, str) or not name for name in columns
    ):
        raise ValueError("columns must be a sequence of nonempty field names, such as ['name']")
    if len(set(columns)) != len(columns):
        raise ValueError("columns must not contain duplicates")
    fid = info["fid_column"]
    unknown = set(columns) - set(info["fields"]) - {fid}
    if unknown:
        raise ValueError(f"Unknown attribute columns: {', '.join(sorted(unknown))}")
    return list(dict.fromkeys([*(name for name in columns if name != fid), *required_ids]))


def list_available_layers(repository_root):
    """Return {configured layer: present}; absent GeoPackage means all False."""
    config = load_configuration(repository_root)
    path = config.python_outputs["vector_path"]
    if not path.exists():
        return dict.fromkeys(_approved_layers(config), False)
    _require_file(path, "processed GeoPackage")
    present = {name for name, _ in pyogrio.list_layers(path)}
    return {name: name in present for name in _approved_layers(config)}


def load_vector_layer(
    repository_root, layer_name, *, bbox=None, columns=None,
    fids=None, read_geometry=True,
):
    """Read an approved layer, retaining source IDs and native GeoPackage FIDs.

    The keyword-only options allow exact native-FID reads and attribute-only
    scans without changing the default behaviour of existing callers.
    """
    path = _vector_path(repository_root, layer_name)
    if bbox is not None:
        bbox = _checked_bounds(bbox, "bbox")
    options = {}
    if fids is not None:
        if bbox is not None:
            raise ValueError("Use either native FIDs or bbox filtering.")
        if not isinstance(fids, Sequence) or isinstance(fids, (str, bytes)) or not fids:
            raise ValueError("fids must be a nonempty sequence of integer FIDs.")
        if any(type(fid) is not int for fid in fids) or len(set(fids)) != len(fids):
            raise ValueError("Native FIDs must be unique integers.")
        options["fids"] = list(fids)
    if not read_geometry:
        options["read_geometry"] = False
    info = _vector_info(path, layer_name)
    required_ids = _SOURCE_IDS.get(layer_name, ())
    missing_ids = set(required_ids) - set(info["fields"])
    if missing_ids:
        raise ValueError(f"{layer_name!r} is missing source identifier columns: {', '.join(sorted(missing_ids))}")
    if columns is not None:
        columns = _selected_fields(columns, info, required_ids)
    return pyogrio.read_dataframe(path, layer=layer_name, bbox=bbox, columns=columns, fid_as_index=True, **options)


def get_vector_info(repository_root, layer_name):
    """Return layer schema, count and native XY extent through GDAL metadata."""
    path = _vector_path(repository_root, layer_name)
    info = _vector_info(path, layer_name, force_feature_count=True, force_total_bounds=True)
    fields = tuple(info["fields"])
    return {
        "crs": info["crs"],
        "geometry_type": info["geometry_type"],
        "feature_count": info["features"],
        "fields": fields,
        "field_types": dict(zip(fields, info["ogr_types"])),
        "field_subtypes": dict(zip(fields, info["ogr_subtypes"])),
        "fid_column": info["fid_column"],
        "geometry_column": info["geometry_name"],
        "source_identifier_fields": _FEATURE_ID_FIELDS.get(
            layer_name,
            (info["fid_column"],),
        ),
        "extent": info["total_bounds"],
    }


def get_population_info(repository_root):
    """Return metadata for band 1 of the processed WorldPop GeoTIFF."""
    with rasterio.open(_population_path(repository_root), mode="r") as raster:
        return {
            "crs": raster.crs,
            "width": raster.width,
            "height": raster.height,
            "transform": raster.transform,
            "bounds": raster.bounds,
            "nodata": raster.nodatavals[0],
            "dtype": raster.dtypes[0],
        }


def _pixel_limits(start, stop, size):
    # Undo tiny floating-point noise at exact pixel edges. Fall back to the
    # unrounded interval when an exceptionally narrow request would collapse.
    lower, upper = floor(round(start, 9)), ceil(round(stop, 9))
    if lower >= upper:
        lower, upper = floor(start), ceil(stop)
    return max(0, lower), min(size, upper)


def read_population_window(repository_root, bounds, *, bounds_crs="EPSG:4326"):
    """Return (values, valid_mask, transform) for intersecting native pixels."""
    bounds = _checked_bounds(bounds, "bounds")
    try:
        requested_crs = CRS.from_user_input(bounds_crs)
    except (CRSError, TypeError, ValueError) as error:
        raise ValueError(f"Invalid bounds_crs: {bounds_crs!r}") from error

    with rasterio.open(_population_path(repository_root), mode="r") as raster:
        transform = raster.transform
        if raster.crs is None or transform.b != 0 or transform.d != 0 or transform.a <= 0 or transform.e >= 0:
            raise ValueError("The processed WorldPop raster must have a declared CRS and a north-up grid")
        if requested_crs != raster.crs:
            try:
                bounds = transform_bounds(requested_crs, raster.crs, *bounds)
            except (CRSError, TransformError) as error:
                raise ValueError("Could not transform bounds into the native WorldPop CRS") from error
            bounds = _checked_bounds(bounds, "transformed bounds")
        left, bottom, right, top = bounds
        native = raster.bounds
        left, bottom = max(left, native.left), max(bottom, native.bottom)
        right, top = min(right, native.right), min(top, native.top)
        if left >= right or bottom >= top:
            raise ValueError(f"Requested bounds do not overlap the WorldPop raster: {native}")

        fractional = from_bounds(left, bottom, right, top, transform=transform)
        col_start, col_stop = _pixel_limits(fractional.col_off, fractional.col_off + fractional.width, raster.width)
        row_start, row_stop = _pixel_limits(fractional.row_off, fractional.row_off + fractional.height, raster.height)
        window = Window(col_start, row_start, col_stop - col_start, row_stop - row_start)
        data = raster.read(1, window=window, masked=True)
        return data.data, ~np.ma.getmaskarray(data), raster.window_transform(window)
