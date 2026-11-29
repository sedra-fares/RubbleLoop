# DE-008 — OSM Roads Preprocessing

- Branch: `task/DE-008-osm-roads-preprocessing`
- Date: 2026-11-30
- Status: Local implementation and validation complete. Review pending.
- Pull request: [DE-008 — OSM Roads Preprocessing (#5)](https://github.com/sedra-fares/RubbleLoop/pull/5)

## Method

Verified the [DE-007 merge](https://github.com/sedra-fares/RubbleLoop/pull/4) and branched from updated `main` at `8589590`. Read `gis_osm_roads_free` from the configured OSM GeoPackage and used the saved `gaza_boundary` as the clip mask. Intersected the source features with the polygon in the source CRS (OGC:CRS84). Kept line components, discarded point-only touches, and stored single and multipart linework as MultiLineString with one row per retained source feature. All source attributes, including nulls, were retained. The configured output layer is `osm_roads_gaza` in `data/processed/rubble_loop.gpkg`. The existing boundary layer remains in that GeoPackage.

## Validation

| Check | Result |
| --- | --- |
| Regional source roads | 535,115 |
| Python and historical QGIS outputs | 15,547 features each |
| ID comparison | 15,547 shared unique IDs, 0 Python-only, 0 QGIS-only |
| Geometry and attributes | All 15,547 pairs topologically equal, with matching reference attributes |
| Output CRS and geometry | OGC:CRS84, 15,547 valid non-empty MultiLineStrings |
| Boundary coverage | 15,547 of 15,547 inside with a 0.000000001° numerical tolerance |
| Comparison length | Both outputs approximately 3,869.905 km in EPSG:32636 |

Exact coverage flags the same 49 features in each output. The exterior fragments total approximately `4.3 × 10⁻⁸ m` for the Python output when measured in EPSG:32636. The tolerance applies only to the coverage check. It does not buffer or change the stored clip mask or roads. The reference counts were never used to filter or adjust the Python output. EPSG:32636 is used for comparison measurements and display. The roads retain their source CRS.

## Reproduce and inspect

From the repository root with its virtual environment active:

```sh
python -m pip install -r requirements.txt
python -m rubbleloop.preprocessing.osm_roads .
python scripts/plot_spatial_validation.py .
python -m pytest -q
python -m pip check
python -c "import pyogrio; print(pyogrio.list_layers('data/processed/rubble_loop.gpkg'))"
```

The plotting script writes `data/outputs/validation/de008-osm-roads.png` and `data/outputs/validation/de007-gaza-boundary.png`. The latter uses filtered OCHA Admin 1 as the reference because the historical QGIS project filtered the raw boundary without saving a separate layer. Each comparison shares a display CRS, extent, and scale across its panels. Use the images alongside the numerical checks. The PNGs are ignored by Git.

All 55 tests passed, including three focused cases for clipping, coverage errors, and reference differences. Pip check reported no broken requirements.
