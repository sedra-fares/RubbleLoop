# DE-003 — QGIS Reference Preprocessing

**Status:** Core QGIS reference preprocessing completed. Validation checks remain outstanding.

This work predates Git initialization and used the [core datasets](DE-001-dataset-collection.md). The following reference outputs remain under `data/` in the legacy workspace.

| Files | Outputs |
| --- | --- |
| `processed/rubble_loop.gpkg` | `osm_roads_gaza`, `osm_buildings_gaza`, `unosat_buildings_gaza`, and `unosat_roads_gaza` |
| `processed/rubble_loop.gpkg\n.gpkg` | `unep_debris_gaza`. The filename contains a literal newline, shown here as `\n`. |
| `processed/worldpop_gaza_2025.tif` and its `.aux.xml` sidecar | Gaza WorldPop raster and its accompanying metadata |
| `clipped_osm_roads.gpkg` and `clipped_osm_buildings.gpkg` | Separate clipped OSM vector files |

## QGIS checks already evidenced

The saved [QGIS project](DE-002-qgis-inventory.md) records the reference layers assembled in QGIS alongside the filtered Gaza administrative boundary. This documents the layer selection and boundary filter used for exploration. The reviewed artifacts contain no complete validation report or exact processing settings, so individual historical pass results remain unverified.

## Outstanding checks

Confirm coordinate system and extent alignment, vector geometry validity and feature counts, and raster grid and NoData handling.

## Future Python verification

After building the reproducible inventory and Python preprocessing, compare the Python-generated datasets with the QGIS references and record the validation results and any differences.
