# Shared spatial data access

Aya and Lana can use `rubbleloop.data_access.spatial` to read the approved GeoPackage and WorldPop GeoTIFF. Pass the repository root so the functions can resolve `python_outputs` from the configured registry. Raw inputs and QGIS references are unnecessary for these reads. See the [data dictionary](data_dictionary.md) for source keys, classes, units and coverage.

## Example

Run from the repository root with the [Python environment](setup.md) active.

```python
from pathlib import Path

from rubbleloop.data_access.spatial import (
    get_population_info,
    get_vector_info,
    list_available_layers,
    load_vector_layer,
    read_population_window,
)

root = Path.cwd()
bounds = (34.40, 31.48, 34.41, 31.49)  # west, south, east, north

available = list_available_layers(root)
road_info = get_vector_info(root, "osm_roads_gaza")
roads = load_vector_layer(root, "osm_roads_gaza", bbox=bounds, columns=["fclass"])
roads_metric = roads.to_crs("EPSG:32636")  # temporary copy for metre-based work

population_info = get_population_info(root)
values, valid, transform = read_population_window(root, bounds)
valid_values = values[valid]
```

## Interface

- `list_available_layers(repository_root)` returns a mapping from configured vector names to presence in the approved GeoPackage. If the file is missing, all values are false.
- `get_vector_info(repository_root, layer_name)` returns the native CRS, geometry type, feature count, attribute names, GDAL field types and subtypes, native XY extent, and identifier and geometry column names using layer metadata.
- `load_vector_layer(repository_root, layer_name, *, bbox=None, columns=None)` returns a GeoDataFrame. The bounding box is `(minx, miny, maxx, maxy)` in the layer's **native horizontal CRS**, even for layers with Z. It filters features without clipping their geometries. Longitudes and latitudes suit the example's OGC:CRS84 roads. UNOSAT roads require EPSG:3857 coordinates. Omit `bbox` only when you need the entire layer. Attribute selection always retains geometry, the native GeoPackage FID as the index, and source identifier attributes where applicable. Facility selections retain original OSM IDs as well as the provenance pair. UNEP cell IDs are the `fid` index.
- `get_population_info(repository_root)` returns native CRS, width, height, affine transform, bounds, NoData and band 1 data type.
- `read_population_window(repository_root, bounds, *, bounds_crs="EPSG:4326")` transforms the requested bounds when necessary, intersects their envelope with the raster extent, and reads the enclosing whole native pixels. It rejects bounds with no area inside the raster. It returns the pixel array, a boolean mask with `True` for valid pixels, and the native window affine. Raster values are read without resampling.

Use temporary horizontal copies in EPSG:32636 for planar distances, lengths and areas. For a compound CRS, use its horizontal component for XY measurements and preserve the original geometry and Z for storage. WorldPop values are modelled people per pixel. Keep the native grid and use the returned validity mask. Stored NoData stays `-99999`, and a valid zero counts as a known model estimate. A window selects a rectangle of pixels, so use separate spatial logic for polygon statistics.
