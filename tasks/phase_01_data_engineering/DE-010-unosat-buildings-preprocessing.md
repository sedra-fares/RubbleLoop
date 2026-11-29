# DE-010 — UNOSAT Buildings Damage Preprocessing

- Branch: `task/DE-010-unosat-buildings-preprocessing`
- Date: 2026-11-30
- Status: Implementation and validation complete. Pull request review pending.
- Pull request: [DE-010 — UNOSAT Buildings Damage Preprocessing (#7)](https://github.com/sedra-fares/RubbleLoop/pull/7)

## Method

Verified the [DE-009 merge](https://github.com/sedra-fares/RubbleLoop/pull/6) and branched from updated `main` at `cdb61a5`. Read the configured `Damage_Sites_GazaStrip_20250708` layer and selected points inside or on the saved Gaza boundary using XY only. The boundary is projected to the source's horizontal CRS, WGS 84 (EPSG:4326). The source points and output retain the compound CRS EPSG:9707, including EGM96 gravity-related height (EPSG:5773). No height conversion is applied.

The File Geodatabase's native feature ID is carried into the output as `OBJECTID`. It is unique across the 192,851 sites and matches the saved QGIS identifiers. `SiteID` has nine distinct values and is preserved alongside all other source attributes. Nullable integer fields retain their source storage type and missing values. The command reopens the saved `unosat_buildings_gaza` layer and validates coverage, Point Z geometry, CRS, IDs, XYZ, and attributes against the selected source. The three earlier layers remain in the processed GeoPackage.

## Results

All 192,851 source sites were retained. All output geometries are valid Point Z, all are covered by the boundary, and there were no Python-only or QGIS-only IDs. All 192,851 matched QGIS in XYZ and attributes, including paired missing values. The QGIS export widened six 16-bit integer fields to 32-bit integers while retaining the same values. The Python output preserves the source field types. The historical count was used for comparison only.

| July 2025 class | Python and QGIS counts |
| --- | ---: |
| 1 · Destroyed | 102,067 |
| 2 · Severe damage | 17,421 |
| 3 · Moderate damage | 41,895 |
| 4 · Possible damage | 28,649 |
| 6 · No visible damage | 39 |
| 11 · Possible damage from adjacent impact or debris | 2,780 |
| Missing class | 0 |

The counts describe assessment-site records. See the [historical inventory](DE-002-qgis-inventory.md#unosat-assessments) for the distinction from published damaged-structure counts.

## Reproduce and inspect

```sh
source .venv/bin/activate
python -m rubbleloop.preprocessing.unosat_buildings .
python scripts/plot_spatial_validation.py . --unosat-buildings
python -m pytest -q
python -m pip check
python -c "import pyogrio; print(pyogrio.list_layers('data/processed/rubble_loop.gpkg'))"
```

The plotting script writes `de010-unosat-buildings.png` and `de010-unosat-buildings-zoom.png` under `data/outputs/validation/`. The panels share a class legend, display CRS and extent. The zoom contains 132 sites per output. The overlay uses QGIS rings and Python dots. All 63 tests passed, including four focused checks for inclusive selection, missing values, CRS, Z, and the GeoPackage round-trip. Pip check found no broken requirements.
