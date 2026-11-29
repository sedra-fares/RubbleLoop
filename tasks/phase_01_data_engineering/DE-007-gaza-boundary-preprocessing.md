# DE-007 — Gaza Boundary Preprocessing

- Branch: `task/DE-007-gaza-boundary-preprocessing`
- Date: 2026-11-30
- Status: Implementation and validation complete. Pull request review pending.
- Pull request: [DE-007 — Gaza Boundary Preprocessing (#4)](https://github.com/sedra-fares/RubbleLoop/pull/4)

## Inputs and preparation

Verified that [DE-006 PR #3](https://github.com/sedra-fares/RubbleLoop/pull/3) merged and fast-forwarded local `main` to `2603ad5`. Compared 144 existing raw files with the legacy workspace using SHA-256, including 71 and 61 files in the building and road File Geodatabases, respectively. Copied and verified six QGIS reference files, including the standalone OSM clips and the WorldPop sidecar. The UNEP reference retains its literal newline at the configured destination. No name mapping or configuration change was needed on macOS. The checksum manifest is local at `data/metadata/de007-copy-sha256.json`. The explicit availability check reports all six configured raw datasets present.

## Implementation and validation

Run from the checkout with its virtual environment active.

```sh
python -m rubbleloop.preprocessing.boundary .
python -m pytest -q
python -m pip check
```

The command reads the configured OCHA Admin 1 source, selects `adm1_pcode = PS02`, retains the source CRS and geometry, and writes `gaza_boundary` to `data/processed/rubble_loop.gpkg`. It validates count, CRS, geometry type, validity, and geodesic area before writing and after reopening the output. The local GeoPackage is ignored by Git.

| Check | Result |
| --- | --- |
| Selected and saved features | 1 |
| CRS and geometry | EPSG:4326, valid non-empty Polygon |
| WGS 84 geodesic area | 365.013250 km² |
| Historical reference | Approximately 365.0133 km² |
| Difference | About −0.000050 km² (−50 m²), within the 0.01 km² comparison tolerance |
| Source `area_sqkm` attribute | 365.01327829 km², preserved |

Area is computed independently of the source attribute. No geometry repair or coordinate change was applied to reconcile the small difference. The [historical inventory](DE-002-qgis-inventory.md#ocha-boundary) documents the boundary selection and area attribute.

All 52 tests passed, including six new synthetic cases for the output round-trip, missing or duplicate matches, invalid geometry, area mismatch, and wrong CRS. `pip check` found no broken requirements.
