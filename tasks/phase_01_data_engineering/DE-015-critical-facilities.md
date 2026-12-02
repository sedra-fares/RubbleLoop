# DE-015 — Critical Facilities Extraction

- Branch: `task/DE-015-critical-facilities`
- Date: 2026-12-02
- Status: Implementation and validation complete. Pull request review pending.
- Pull request: [DE-015 — Critical Facilities Extraction (#12)](https://github.com/sedra-fares/RubbleLoop/pull/12)

Verified the [DE-014 merge](https://github.com/sedra-fares/RubbleLoop/pull/11) and branched from updated `main` at `06d50ec`. Used the [DE-014 exploration](DE-014-residential-areas.md) and the configured Geofabrik OSM snapshot of 26 November 2026.

## Extraction and validation

The configured POI points and polygons use `fclass`. Buildings use only explicit `type` tags. Healthcare includes hospital, clinic, doctors and pharmacy. Education includes school, kindergarten, college and university. Pharmacy remains a distinct facility type. No facility type is inferred for unclassified buildings. Points are kept inside or on the saved Gaza boundary. Polygon intersections retain polygonal components.

The output layers are `critical_facility_points_gaza` and `critical_facility_polygons_gaza`. The polygon layer retains POI areas and typed footprints as separate representations. All original attributes, including missing names, are preserved alongside `source_layer`, `source_fid`, `representation`, `facility_category`, and `facility_type`. The pair `(source_layer, source_fid)` identifies a representation within this snapshot. All seven previous GeoPackage layers remain present.

| Facility type | Regional POI points | Regional POI polygons | Regional typed buildings | Gaza POI points | Gaza POI polygons | Gaza typed buildings |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Hospital | 250 | 156 | 308 | 15 | 42 | 50 |
| Clinic | 617 | 289 | 8 | 59 | 30 | 0 |
| Doctors | 329 | 29 | 0 | 33 | 9 | 0 |
| Pharmacy | 1,349 | 93 | 0 | 331 | 73 | 0 |
| School | 1,790 | 4,178 | 4,253 | 83 | 256 | 503 |
| Kindergarten | 1,150 | 954 | 885 | 44 | 23 | 2 |
| College | 116 | 128 | 205 | 17 | 10 | 12 |
| University | 40 | 63 | 591 | 3 | 10 | 35 |
| Total representations | 5,641 | 5,890 | 6,250 | **585** | **453** | **602** |

The output contains 1,640 facility representations. The number of unique facilities remains unverified. An independent lookup by source layer and native FID confirmed that all 1,640 original `osm_id` values were preserved. None of the selected polygons needed partial clipping. Saved IDs, attribute values and geometries match the filtered raw selections. All 585 Points and 1,055 MultiPolygons are valid, nonempty, in OGC:CRS84, and exactly covered by the Gaza boundary. Names are blank or missing in six points, 50 POI polygons, and 567 building footprints. No historical QGIS reference exists.

## Duplicate and overlap investigation

There were zero repeated OSM ID rows within any of the three selected source subsets, regionally or in Gaza. The broader DE-014 inventory included repeated IDs outside these selected tags. Pair counts below use coincident locations for point pairs, point/polygon intersections including the boundary, and positive area overlap for polygon pairs. Names were compared using Unicode normalization, case-folding and collapsed whitespace. Blank names supply no identity evidence.

| Pair of representations | Spatial pairs | Same type | Same type and nonblank normalized name | Shared numeric ID across layers |
| --- | ---: | ---: | ---: | ---: |
| POI point / POI point | 0 | 0 | 0 | — |
| POI point / POI polygon | 69 | 45 | 2 | 0 |
| POI point / typed building | 36 | 26 | 0 | 0 |
| POI polygon / POI polygon | 18 | 13 | 1 | — |
| POI polygon / typed building | 537 | 524 | 9 | 10 |
| Typed building / typed building | 1 | 1 | 0 | — |

The ten cross-layer shared-ID pairs also match in geometry and facility type. Nine match in nonblank normalized name, and one has two blank names. These are strong representation links, but the output preserves both source rows. Of 158 POI polygons with an overlapping typed building, 104 overlap multiple typed buildings. The highest count is 15, which illustrates why a campus footprint count cannot establish a facility count. All unresolved spatial and ID candidates, including their source provenance, are saved separately in `data/metadata/de015-facility-matches.json`. No proximity-only merges, consolidated inventory, or unique-facility total were produced.

If later review supports consolidation, use a facility table with a stable `facility_id`, reviewed type and name, plus a link table carrying snapshot, source layer, FID, original OSM ID, evidence and review status. Confirm identity with agreement across independent clues such as the source object, type, nonblank name, and matching geometry. Treat campus sub-buildings and unresolved links separately.

## PR #12 review follow-up

Spatial candidate matching now uses both geometry types and works in either source order. Point pairs must be coincident. Point–polygon pairs may intersect the interior or boundary. Polygon pairs must overlap with positive area, so edge-only and corner-only contacts are excluded.

Rechecking the saved Gaza layers reproduced the same 1,640 source representations, 661 spatial candidate records and 10 shared numeric-ID candidate records. Reversing the source order produced the same candidate pairs. No source rows were dropped or consolidated. Six new cases cover the three geometry rules in both source orders. All 86 tests passed, and pip check found no broken requirements.

## Limitations

These are mapped OSM features, and the inventory may be incomplete. Multiple representations can describe the same facility. The November 2026 snapshot and July 2025 damage datasets describe different dates. Facility proximity cannot establish physical accessibility or operational status. See [project limitations](../../documentation/limitations.md). No additional data, operational inference, or scoring was introduced.

## Reproduce locally

```sh
source .venv/bin/activate
python -m rubbleloop.preprocessing.critical_facilities .
python scripts/plot_spatial_validation.py . --critical-facilities
python -m pytest -q
python -m pip check
python -c "import pyogrio; print(pyogrio.list_layers('data/processed/rubble_loop.gpkg'))"
```

The plotting command writes healthcare and education overviews and a zoom showing overlapping source representations under `data/outputs/validation/`. The GeoPackage, candidate report, and PNGs are ignored by Git. All 80 tests passed, including four focused cases for selection, clipping and boundary inclusion, duplicate handling and provenance, and the GeoPackage round-trip. Pip check found no broken requirements.
