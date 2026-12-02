# DE-018 — Integrated Spatial Validation

- Branch: `task/DE-018-integrated-spatial-validation`
- Date: 2026-12-02
- Status: Implementation and validation complete. Pull request review pending.
- Pull request: [DE-018 — Integrated Spatial Validation (#14)](https://github.com/sedra-fares/RubbleLoop/pull/14)

Verified the [DE-017 merge](https://github.com/sedra-fares/RubbleLoop/pull/13) and branched from updated `main` at `8211691`. DE-016 remains deferred. The integrated validator reads the configured originals, QGIS references, and prepared package. It writes only local reports. PASS records a satisfied check, WARNING records a known limitation or extra layer, and FAIL makes the command exit nonzero.

## Package and vector results

**111 PASS · 7 WARNING · 0 FAIL.** All six raw inputs were available. The processed GeoPackage and GeoTIFF were readable. No expected vector layers were missing and no unexpected layers were found. All required storage types and identifier checks passed. No vector geometry was missing, empty, or invalid. The facility key was checked across both layers, and UNOSAT uses `OBJECTID` for uniqueness. Native extents below are west, south, east and north.

| Layer | Count | Native CRS | Geometry | Native extent (rounded) | Exact containment exceptions |
| --- | ---: | --- | --- | --- | ---: |
| `gaza_boundary` | 1 | EPSG:4326 | Polygon | 34.218773, 31.219972, 34.568024, 31.594919 | 0 |
| `osm_roads_gaza` | 15,547 | OGC:CRS84 | MultiLineString | 34.219813, 31.219989, 34.567975, 31.594436 | 49 |
| `osm_buildings_gaza` | 184,523 | OGC:CRS84 | MultiPolygon | 34.222306, 31.221442, 34.546068, 31.588296 | 16 |
| `unosat_buildings_gaza` | 192,851 | EPSG:9707 | Point Z | 34.219775, 31.227320, 34.564569, 31.592444 | 0 |
| `unosat_roads_gaza` | 62,471 | EPSG:3857 | MultiLineString Z | 3809327.252400, 3662261.742100, 3848054.524900, 3709889.581700 | 0 |
| `unep_debris_gaza` | 6,939 | EPSG:32636 | MultiPolygon | 616972.990400, 3455986.678000, 648655.086422, 3495861.678000 | 377 |
| `residential_areas_gaza` | 22 | OGC:CRS84 | MultiPolygon | 34.279653, 31.343652, 34.493048, 31.557620 | 0 |
| `critical_facility_points_gaza` | 585 | OGC:CRS84 | Point | 34.271875, 31.337074, 34.509106, 31.554968 | 0 |
| `critical_facility_polygons_gaza` | 1,055 | OGC:CRS84 | MultiPolygon | 34.242609, 31.275476, 34.515220, 31.558453 | 0 |

All vectors passed containment at their approved tolerances. The 49 OSM road, 16 OSM building and 377 UNEP exact exceptions are the previously recorded numerical slivers. Temporary masks allow `1e-9°` for OSM line and polygon outputs and `0.0001 m` for projected UNOSAT roads and UNEP polygons. The boundary, UNOSAT building sites and facility points use exact coverage. Production geometries are never buffered or rewritten.

## Regression checks

- **Gaza boundary:** `PS02`, with geodesic area 365.013250 km². The DE-007 comparison tolerance is 0.01 km².
- **OSM:** Raw clips yielded the same 15,547 road and 184,523 footprint IDs as the saved outputs.
- **UNOSAT building sites:** Codes 1, 2, 3, 4, 6 and 11 have counts 102,067, 17,421, 41,895, 28,649, 39 and 2,780. All 192,851 native OBJECTIDs are complete and unique.
- **UNOSAT roads:** Codes 1 through 5 have counts 20,000, 6,847, 20,945, 26 and 1,316. The 13,337 null classes remain null. Summed planar feature length is 4,493.654066 km, using a 0.000001 km comparison tolerance. It does not establish unique network length or passability.
- **UNEP:** 5,542 known estimates, 1,397 missing, zero recorded zeros, and a known total of 54,720,544.34 t (0.01 t tolerance). The 3.501648 km² without cell coverage is distinct from cells with missing estimates (0.000001 km² area tolerance).
- **Residential land use:** 22 explicit polygons with union area 5.514889 km² in EPSG:32636 (0.000001 km² tolerance).
- **Facilities:** Verified 585 POI points, 453 POI polygons, and 602 typed building polygons against raw source FIDs, OSM IDs and tags. Categories contain 642 healthcare and 998 education representations. The 1,640 rows do not establish a unique facility count.
- **WorldPop:** EPSG:4326, 420 × 450, Float32, NoData `-99999`, and resolution `0.00083333333°`. The affine and all output cells match the native pixel-center selection. There are 43,593 valid, 145,407 NoData, and 603 valid zero pixels. The sum is 2,293,514.960959 (0.00001 tolerance). QGIS has zero mask or value mismatches. The 7.95 m² southern source gap is preserved (0.05 m² comparison tolerance).

## Integrated alignment

Temporary XY copies in EPSG:32636 have finite extents intersecting Gaza. The native-grid check found zero valid WorldPop centers outside Gaza. Intersection counts are exploratory diagnostics only, with no minimum matching rate or arbitrary proximity distance.

| Left / right | Left features intersecting | Intersecting pairs |
| --- | ---: | ---: |
| osm_roads_gaza / unosat_roads_gaza | 11,651 of 15,547 | 28,784 |
| osm_buildings_gaza / unosat_buildings_gaza | 77,596 of 184,523 | 83,161 |
| unep_debris_gaza / unosat_buildings_gaza | 5,536 of 6,939 | 192,552 |
| critical_facility_points_gaza / osm_roads_gaza | 0 of 585 | 0 |
| critical_facility_points_gaza / osm_buildings_gaza | 374 of 585 | 374 |
| critical_facility_polygons_gaza / osm_roads_gaza | 22 of 1,055 | 78 |
| critical_facility_polygons_gaza / osm_buildings_gaza | 1,044 of 1,055 | 3,300 |

Mapped residential polygons cover 752 native WorldPop pixel centers, all valid. No facility point lies exactly on a road line in the projected copies. This does not imply lack of nearby roads, access, or operation.

## Warnings and file integrity

The QA report records seven individual source warnings. Warnings alone leave the command exit code at 0. Any FAIL makes the command exit with code 1.

1. **UNEP unknown and uncovered estimates.** The grid contains 1,397 missing estimates and leaves 3.501648 km² without cells. Partial cells retain their full estimates.
2. **UNOSAT unknown road damage.** The 13,337 NULL classes remain unknown. Damage classes cannot establish passability.
3. **Incomplete OSM building types.** DE-014 found that 95.70% of footprints lack an explicit type. Generic tags do not establish function.
4. **Incomplete residential land-use coverage.** Explicitly mapped polygons cover about 1.51% of Gaza. The layer is supplementary.
5. **Unresolved facility representations.** DE-015 retains separate source features. The inventory does not establish a unique facility count or accessibility.
6. **Different source dates.** The July 2025 damage assessments and November 2026 OSM snapshot describe different dates. Overlap does not establish correspondence.
7. **WorldPop model and source coverage.** The model does not verify current population or displacement. The 7.95 m² southern gap remains uncovered.

All 150 DE-007 manifest entries matched, including the QGIS filename with a literal newline. No manifest file was missing. Before-and-after SHA-256 inventories matched for 158 raw, reference and processed files, including directory markers. The validator did not rewrite the spatial inputs or change preprocessing policies.

## Reproduce and inspect

```sh
source .venv/bin/activate
python -m rubbleloop.validation.integrated .
python scripts/plot_de018.py .
python -m pytest -q
python -m pip check
git diff --check
```

Machine-readable JSON and a Markdown report are written to `data/metadata/de018-integrated-validation.{json,md}`. Seven figures in `data/outputs/validation/` show the vector overview, population and boundary, road damage, building damage, debris coverage and damage, population with residential land use, and facilities with OSM context. Figures share a Gaza extent and EPSG:32636. The population raster is resampled only in memory for display.

All 101 tests, pip check, and whitespace checks passed. Seven synthetic test cases cover inventory, field, geometry, feature count, identifier, report and CLI failure behavior. Local reports and figures are ignored by Git.
