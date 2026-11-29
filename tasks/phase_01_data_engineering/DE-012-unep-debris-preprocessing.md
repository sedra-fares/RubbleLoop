# DE-012 — UNEP Debris Preprocessing

- Branch: `task/DE-012-unep-debris-preprocessing`
- Date: 2026-11-30
- Status: Implementation and validation complete. Pull request review pending.
- Pull request: [DE-012 — UNEP Debris Preprocessing (#9)](https://github.com/sedra-fares/RubbleLoop/pull/9)

## Method

Verified the [DE-011 merge](https://github.com/sedra-fares/RubbleLoop/pull/8) and branched from `main` at `bab7dff`. Projected the saved Gaza boundary to EPSG:32636 and clipped the configured UNEP hexagons to the polygon. Kept polygonal parts as MultiPolygons, preserved native feature IDs, and retained all source estimates and nulls. Saved and reopened `unep_debris_gaza` in the configured GeoPackage. The five earlier layers remain present.

Partially clipped cells retain their full recorded estimates, as agreed. A clipped cell's estimate can therefore include debris outside the boundary, and the retained total cannot establish how much debris is inside Gaza. No area weighting, imputation, or coverage filling was applied. See [DE-003](DE-003-qgis-reference-preprocessing.md#unep-boundary-cells).

The configured QGIS reference filename contains a literal newline. GDAL strips it when opening the file directly, so the workflow reads a temporary byte-for-byte copy with a plain filename. The original path stays unchanged, and the source and reference SHA-256 hashes still match the data-copy manifest.

## Results

| Check | Source | Python output | QGIS reference |
| --- | ---: | ---: | ---: |
| Cells | 6,939 | 6,939 | 6,939 |
| Known estimates | 5,542 | 5,542 | 5,542 |
| Missing estimates | 1,397 | 1,397 | 1,397 |
| Recorded zeros | 0 | 0 | 0 |
| Minimum known estimate (t) | 0.900607 | 0.900607 | 0.900607 |
| Maximum known estimate (t) | 256,575.558619 | 256,575.558619 | 256,575.558619 |
| Total known estimates (t) | 54,720,544.34 | 54,720,544.34 | 54,720,544.34 |

520 cells were partially clipped and none were excluded. The output contains 6,939 valid, non-empty MultiPolygons in EPSG:32636. All IDs, topological geometries, and attributes match QGIS. For exact coverage, 377 cells have minute exterior slivers totaling about `2.94 × 10⁻⁷ m²`. All pass the 0.0001 m validation tolerance. Clipping uses the unbuffered boundary.

The hexagon union leaves 3.501648 km² (0.960%) of the boundary area without cell coverage, across four gaps larger than 1 m². This matches the pre-clip source grid within the boundary. Cells with missing estimates count as grid coverage. The coastal zoom illustrates this distinction.

## Reproduce and inspect

```sh
source .venv/bin/activate
python -m rubbleloop.preprocessing.unep_debris .
python scripts/plot_spatial_validation.py . --unep-debris
python -m pytest -q
python -m pip check
python -c "import pyogrio; print(pyogrio.list_layers('data/processed/rubble_loop.gpkg'))"
```

The plot command writes `de012-unep-debris.png` and `de012-unep-debris-zoom.png` under `data/outputs/validation/`. The panels share a log scale for positive estimates and separate swatches for missing estimates, valid zero, and no cell coverage. The GeoPackage and PNGs are ignored. All 70 tests passed, including three new cases for partial cells, null versus zero, CRS and coverage, and the GeoPackage round-trip with the newline-named reference. Pip check found no broken requirements.
