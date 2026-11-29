# DE-003 — QGIS Reference Preprocessing

**Status:** Core QGIS reference preprocessing completed. Further QGIS and Python validation remains pending.

## Reported results and local evidence

The 29 November 2026 planning debrief reports these results after the earlier [QGIS inventory](DE-002-qgis-inventory.md). The first two numeric columns retain the reported figures. Read-only inspection checked the saved files and did not rerun clipping or masking.

| Dataset | Original count, reported | Gaza reference count, reported | Local evidence |
| --- | ---: | ---: | --- |
| OSM roads | 535,115 | 15,547 | Both saved road layers contain 15,547 features. |
| OSM buildings | 1,023,059 | 18,453 | Both saved building layers contain **184,523** features. The cause of the discrepancy is unresolved. |
| UNOSAT buildings | 192,851 | 192,851 | Raw and reference layers both contain 192,851 sites. The debrief reports no disjoint points. |
| UNOSAT roads | 62,476 | 62,471 | Raw and reference counts agree with the debrief. |
| UNEP debris | 6,939 | 6,939 | Raw and reference counts agree with the debrief. |
| WorldPop valid pixels | 305,701 | 43,593 | Read-only inspection confirmed both counts and the saved georeferencing and storage metadata. |

The debrief reports that vector outputs retained their source CRSs. It describes visual and geometry checks for OSM and UNOSAT buildings, and validity and duplicate-geometry checks for UNEP. Some exact containment and duplicate checks were skipped. UNOSAT road geometry validity counts were unrecorded.

For UNOSAT roads, the debrief reports null `Classification3` values decreasing from 13,342 to 13,337 while all 49,134 classified records were retained. Local inspection confirmed both source and reference null counts and 49,134 classified records in each. The reference breakdown is 20,000 destroyed, 6,847 severely affected, 20,945 moderately affected, 26 obstacles, and 1,316 no visible damage.

## UNEP boundary cells

The earlier inventory records 5,542 known estimates, 1,397 null estimates, and an original known sum of **54,720,544.34 metric tonnes**. The later debrief reports 520 boundary-crossing cells and a clipped known sum of approximately 54,720,500 tonnes, unchanged at the precision displayed. Independent read-only attribute aggregation found 5,542 known and 1,397 null estimates in each saved file and returned a sum of 54,720,544.34 tonnes for each when rounded to two decimals. The aggregation does not establish per-cell equivalence or reproduce the 520-cell intersection count.

The agreed method clips the geometry and retains the original estimate for each cell, including nulls. Proportional area weighting would assume that debris is uniformly distributed within a cell. The underlying estimates are aggregates based on buildings, so the share actually inside the study boundary remains uncertain. Future preprocessing should retain the source identifier, original and clipped areas, and an edge flag.

## WorldPop masking and alignment

The debrief reports that the first pixel-center mask shifted the grid origin slightly. The QGIS workflow corrected the alignment using the explicit original extent and dimensions with nearest-neighbour resampling, then cropped using the source-aligned window `0 1149 420 450` (column offset, row offset, width, height).

| Property | Source | Gaza reference |
| --- | --- | --- |
| Dimensions | 1,627 × 1,599 | 420 × 450 |
| Bounds (west, south, east, north) | 34.218332476460, 31.220000211120, 35.574165804370, 32.552500205790 | 34.218332476460, 31.220000211120, 34.568332475060, 31.595000209620 |
| CRS, storage | EPSG:4326, Float32, LZW | EPSG:4326, Float32, LZW |
| NoData value | `-99999` | `-99999` |
| Valid pixels, reported | 305,701 | 43,593 |
| NoData pixels, reported | — | 145,407 |
| Population sum, reported | 5,540,459.997911571 | 2,293,514.960958527 |

The debrief records matching mask and crop aggregate statistics for the aligned pixel-center result, with minimum 0, maximum 260.6648864746094, and mean 52.61200103132447 estimated people per valid pixel. The all-touched run reported 43,797 valid pixels and a sum of 2,295,499.592566712, an increase of 204 pixels and approximately 0.0865% in the total. Keep the pixel-center rule. Read-only aggregation of the two saved GeoTIFFs confirmed their valid counts and population sums at the precision shown. The earlier mask intermediate and all-touched output were unavailable for independent comparison. The reported sensitivity leaves pixel-by-pixel agreement and population accuracy unverified.

The Gaza boundary extends approximately 3 m beyond the southern edge of the source raster. Preserve the native extent and document the sliver of missing coverage.

## Reference files confirmed locally

All paths below are relative to the legacy workspace.

| File | Saved output |
| --- | --- |
| `data/processed/rubble_loop.gpkg` | `osm_roads_gaza`, `osm_buildings_gaza`, `unosat_buildings_gaza`, and `unosat_roads_gaza` |
| `data/processed/rubble_loop.gpkg\n.gpkg` | `unep_debris_gaza`. The filename contains a literal newline, shown here as `\n`. |
| `data/processed/worldpop_gaza_2025.tif` | Aligned Gaza population raster |
| `data/processed/worldpop_gaza_2025.tif.aux.xml` | WorldPop sidecar |
| `data/clipped_osm_roads.gpkg` and `data/clipped_osm_buildings.gpkg` | Separate clipped OSM layers |
| `data/raw/checking.qgz` | Saved project linking the processed files and filtered Gaza boundary |

The debrief describes five vectors in a single file. The local project and GeoPackage metadata instead place four in the main file and UNEP in the newline-named file. Preserving the actual paths keeps the QGIS references usable.

## Outstanding checks and Python verification

**Open verification issue for DE-009 — OSM Buildings Preprocessing.** The historical debrief reports 18,453 Gaza building features. Read-only inspection found 184,523 features in each saved GeoPackage layer, `osm_buildings_gaza` and `clipped_osm_buildings`. The cause remains unknown. Compare the source snapshot, clipping inputs and settings, and saved layer counts before selecting a reference count for Python validation.

Verify exact containment, geometry validity and duplicate IDs or geometries where unchecked, boundary intersections and clipped lengths, and preservation of source attributes and missing values. Independently compare WorldPop source and output values and masks pixel by pixel on the aligned window. The future Python pipeline should reproduce each method on the original inputs and compare its outputs with these references, documenting any differences and their causes.
