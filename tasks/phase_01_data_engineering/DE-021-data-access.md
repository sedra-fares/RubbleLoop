# DE-021 — Shared Spatial Data Access Layer

- Branch: `task/DE-021-data-access`
- Date: 2026-12-03
- Status: Implementation and validation complete. Approved locally. Pull request review pending.
- Pull request: [DE-021 — Shared Spatial Data Access Layer (#17)](https://github.com/sedra-fares/RubbleLoop/pull/17)

Verified the [DE-020 merge](https://github.com/sedra-fares/RubbleLoop/pull/16) and created the branch from updated `main` at `e1f2a11`.

## Implementation

The [shared interface](../../documentation/data_access.md) opens only configured approved outputs. It lists layer availability, reads vector metadata and supports native-CRS bounding boxes and attribute selection. It retains source keys, the native GeoPackage FID and geometry, including Z. Population metadata and bounded reads use band 1. Raster bounds can be supplied in another CRS. Pixel values, validity and the returned window affine use the native grid.

The readers need no raw inputs and use the existing libraries. A vector bounding box filters whole features. A raster query reads a rectangular window of whole pixels. Spatial analysis and application integration are separate work.

## Validation

- Added 18 synthetic test cases for configuration paths, layer names, missing files, bounding boxes, source identifiers, CRS and Z, stored metadata, projected raster requests, NoData and valid zeros.
- The approved local files exposed all nine layers. A bounded OSM road selection returned 55 features in OGC:CRS84. Metadata returned the full 15,547-feature layer count. A 13 × 13 WorldPop window contained 166 valid pixels, including 17 valid zeros, and three NoData pixels. SHA-256 checks matched for all 158 original raw, QGIS reference and processed files before and after the smoke test.
- `python -m pytest -q` passed all 125 tests. `python -m pip check` and `git diff --check` passed. The full preprocessing pipeline was not rerun.
