"""Mask WorldPop to Gaza on the native grid and validate it against QGIS."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import geopandas as gpd
import numpy as np
import rasterio
from pyproj import Geod
from rasterio.features import geometry_mask, geometry_window
from shapely import orient_polygons
from shapely.geometry import box

from rubbleloop.core.config import load_configuration


def population_masks(source, geometry, band: int):
    """Return the source window and the pixel-center and all-touched arrays."""
    window = geometry_window(source, [geometry])
    transform = source.window_transform(window)
    data = source.read(band, window=window, masked=True)
    outputs = []
    for all_touched in (False, True):
        inside = geometry_mask(
            [geometry], data.shape, transform, all_touched=all_touched, invert=True
        )
        outputs.append(np.where(inside & ~np.ma.getmaskarray(data), data.data, source.nodata))
    return window, *outputs


def population_stats(values, nodata: float) -> dict:
    valid = values[values != nodata]
    return {
        "total_pixels": values.size,
        "valid_pixels": valid.size,
        "zero_pixels": int(np.count_nonzero(valid == 0)),
        "nodata_pixels": values.size - valid.size,
        "minimum": float(valid.min()) if valid.size else None,
        "maximum": float(valid.max()) if valid.size else None,
        "sum": float(valid.sum(dtype=np.float64)),
    }


def compare_pixels(output, reference) -> dict:
    """Compare aligned rasters by index and count mask and value differences separately."""
    if (
        output.crs != reference.crs
        or output.shape != reference.shape
        or not np.allclose(
            tuple(output.transform), tuple(reference.transform),
            atol=min(output.res) * 1e-8, rtol=0,
        )
    ):
        raise ValueError("QGIS and Python rasters are not on the same grid")
    left, right = output.read(1, masked=True), reference.read(1, masked=True)
    left_mask, right_mask = np.ma.getmaskarray(left), np.ma.getmaskarray(right)
    common = ~left_mask & ~right_mask
    differences = np.abs(left.data[common].astype(np.float64) - right.data[common])
    return {
        "mask_mismatches": int(np.count_nonzero(left_mask ^ right_mask)),
        "common_valid_pixels": int(np.count_nonzero(common)),
        "value_mismatches": int(np.count_nonzero(differences)),
        "maximum_absolute_difference": float(differences.max()) if differences.size else None,
    }


def _validate_saved(saved, source, window, band, expected):
    values = saved.read(1)
    if (
        saved.crs != source.crs or saved.transform != source.window_transform(window)
        or saved.res != source.res or saved.shape != expected.shape
        or saved.dtypes[0] != source.dtypes[band - 1] or saved.nodata != source.nodata
        or saved.compression != rasterio.enums.Compression.lzw
    ):
        raise ValueError("Saved raster did not preserve the configured source grid and data format")
    valid = values != source.nodata
    original = source.read(band, window=window, masked=True)
    if (
        not np.array_equal(values, expected)
        or np.ma.getmaskarray(original)[valid].any()
        or not np.array_equal(values[valid], original.data[valid])
    ):
        raise ValueError("Saved pixels or mask differ from the source-window selection")
    return values


def prepare_worldpop(repository_root: str | Path) -> dict:
    config = load_configuration(repository_root)
    dataset = config.datasets["worldpop"]
    layer = dataset["layers"]["population"]
    band = layer["band"]
    selection = config.preprocessing["boundary"]
    boundary_layer = config.datasets[selection["dataset"]]["layers"][selection["layer"]]
    boundary = gpd.read_file(config.python_outputs["vector_path"], layer=boundary_layer["output_layer"])
    if len(boundary) != 1 or boundary.crs is None or not (
        boundary.geom_type.isin(["Polygon", "MultiPolygon"])
        & boundary.geometry.is_valid & ~boundary.geometry.is_empty
    ).all():
        raise ValueError("Expected the valid Gaza polygon produced by DE-007")

    output = config.python_outputs["raster_path"]
    output.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(dataset["raw_path"]) as source:
        if source.crs != rasterio.crs.CRS.from_user_input(layer["source_crs"]):
            raise ValueError("WorldPop source CRS differs from configuration")
        if source.nodata != layer["source_nodata"]:
            raise ValueError("WorldPop source NoData differs from configuration")
        geometry = boundary.to_crs(source.crs).geometry.iloc[0]
        window, center, touched = population_masks(source, geometry, band)
        transform = source.window_transform(window)
        profile = source.profile.copy()
        profile.update(count=1, dtype=source.dtypes[band - 1], transform=transform,
                       width=int(window.width), height=int(window.height), compress="lzw")
        with TemporaryDirectory(dir=output.parent) as scratch:
            staged = Path(scratch) / output.name
            with rasterio.open(staged, "w", **profile) as destination:
                destination.write(center, 1)
            reference = layer["qgis_reference"]
            with rasterio.open(staged) as saved, rasterio.open(reference["path"]) as historical:
                values = _validate_saved(saved, source, window, band, center)
                agreement = compare_pixels(saved, historical)
                historical_stats = population_stats(historical.read(1), historical.nodata)
            staged.replace(output)

        center_stats = population_stats(values, source.nodata)
        touched_stats = population_stats(touched, source.nodata)
        geod = Geod(ellps="WGS84")
        gap = geometry.difference(box(*source.bounds))
        south = max(0.0, source.bounds.bottom - geometry.bounds[1])
        return {
            "Source": population_stats(source.read(band), source.nodata),
            "Python pixel-center": center_stats,
            "QGIS": historical_stats,
            "All-touched sensitivity": touched_stats,
            "Valid-pixel increase": touched_stats["valid_pixels"] - center_stats["valid_pixels"],
            "Population sum increase": touched_stats["sum"] - center_stats["sum"],
            "Source window (column, row, width, height)": tuple(int(x) for x in window.flatten()),
            "Output affine (a, b, c, d, e, f)": tuple(transform)[:6],
            "QGIS pixel comparison": agreement,
            "Outside source raster (m²)": abs(geod.geometry_area_perimeter(orient_polygons(gap))[0]),
            "Southern shortfall (m)": geod.inv(
                geometry.bounds[0], source.bounds.bottom - south,
                geometry.bounds[0], source.bounds.bottom,
            )[2],
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    for label, value in prepare_worldpop(parser.parse_args().repository_root).items():
        print(f"{label}: {value}")


if __name__ == "__main__":
    main()
