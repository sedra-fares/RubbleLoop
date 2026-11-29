# DE-011 — UNOSAT Roads Damage Preprocessing

- Branch: `task/DE-011-unosat-roads-preprocessing`
- Date: 2026-11-30
- Status: Implementation and validation complete. Pull request review pending.
- Pull request: [DE-011 — UNOSAT Roads Damage Preprocessing (#8)](https://github.com/sedra-fares/RubbleLoop/pull/8)

## Method

Verified the [DE-010 merge](https://github.com/sedra-fares/RubbleLoop/pull/7) and branched from updated `main` at `45384bc`. Loaded the configured UNOSAT road assessment. Projected the saved Gaza boundary to EPSG:3857 and intersected it with the source linework, retaining line components as MultiLineString Z. Retained source Z values and used segment interpolation for new intersection endpoints. All Z values in this source and the saved output are zero. The source CRS is horizontal and supplies no vertical datum.

Preserved native `OBJECTID`, all source attribute values and field types, and nullable `Classification3` codes. Source length fields remain source attributes. Wrote only `unosat_roads_gaza` in the configured GeoPackage, preserving the four existing layers.

## Validation

Of 62,476 source features, five entirely outside Gaza were excluded, all with missing classifications. Five retained roads crossed the boundary and were clipped. The saved 62,471 features are valid, non-empty MultiLineString Z in EPSG:3857. All pass exact boundary coverage. The validator allows a 0.0001 m tolerance for numerical noise, but the stored clip uses the unbuffered boundary.

The Python and saved QGIS results match on all 62,471 `OBJECTID`s, XY topology, normalized XYZ coordinates, and shared attribute values, including paired nulls. QGIS widened six 16-bit fields to 32-bit integers. The Python output retained the source field types. The historical counts were used for comparison only.

| Classification3 code | Python and QGIS count |
| --- | ---: |
| 1 · Destroyed | 20,000 |
| 2 · Severely affected | 6,847 |
| 3 · Moderately affected | 20,945 |
| 4 · Obstacles | 26 |
| 5 · No visible damage | 1,316 |
| Missing (null) | 13,337 |
| Classified subtotal | 49,134 |

Missing classifications remain null. The class labels describe the source assessment and do not establish road passability. See the [historical inventory](DE-002-qgis-inventory.md#unosat-assessments).

## Reproduce and inspect

```sh
source .venv/bin/activate
python -m rubbleloop.preprocessing.unosat_roads .
python scripts/plot_spatial_validation.py . --unosat-roads
python -m pytest -q
python -m pip check
python -c "import pyogrio; print(pyogrio.list_layers('data/processed/rubble_loop.gpkg'))"
```

The plot command writes full Gaza and zoomed comparisons under `data/outputs/validation/`. The shared legend displays original class codes and a separate gray swatch for missing classifications. The zoom includes 95 features per output. The GeoPackage and PNGs are ignored by Git. All 67 tests passed, including four new cases for 3D clipping, validation, comparison, and the GeoPackage round-trip. Pip check found no broken requirements.
