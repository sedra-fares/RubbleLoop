# DE-009 — OSM Buildings Preprocessing

- Branch: `task/DE-009-osm-buildings-preprocessing`
- Date: 2026-11-30
- Status: Implementation and validation complete. Pull request review pending.
- Pull request: [DE-009 — OSM Buildings Preprocessing (#6)](https://github.com/sedra-fares/RubbleLoop/pull/6)

## Method

Verified the [DE-008 merge](https://github.com/sedra-fares/RubbleLoop/pull/5) and branched from updated `main` at `ff32118`. Read the configured `gis_osm_buildings_a_free` layer using the saved Gaza boundary's bounding box as a read prefilter. Intersected footprints with the actual boundary in OGC:CRS84. Kept polygon components as one MultiPolygon per retained source feature and discarded line-only and point-only touches. Preserved all source attributes, including missing values. Wrote and reopened `osm_buildings_gaza` in `data/processed/rubble_loop.gpkg`. The existing Gaza boundary and OSM roads layers remained present and matched their references.

## Results and historical count

| Check | Result |
| --- | --- |
| Regional source | 1,023,059 footprints |
| Python result | 184,523, all valid non-empty MultiPolygons in OGC:CRS84 |
| Saved QGIS references | 184,523 each in `osm_buildings_gaza` and `clipped_osm_buildings` |
| Comparison by unique OSM ID | All 184,523 IDs, topological geometries, and reference attributes matched in both comparisons |
| Boundary coverage | 184,523 passed with the shared `1e-9°` numerical tolerance |

Exact coverage flags 16 features, whose exterior fragments total about `4.0 × 10⁻⁹ m²` measured in EPSG:32636. The tolerance is used only for validation. The saved geometry was clipped to the unbuffered polygon.

The archived debrief reports **18,453**, but both saved QGIS layers and the independent clip of the configured snapshot support **184,523**. The clipping did not use either historical count as a target. No available artifact establishes how the smaller number was obtained. See the [historical record](DE-003-qgis-reference-preprocessing.md).

## Reproduce and inspect

From the checkout with its virtual environment active:

```sh
python -m rubbleloop.preprocessing.osm_buildings .
python scripts/plot_spatial_validation.py . --buildings
python -m pytest -q
python -m pip check
python -c "import pyogrio; print(pyogrio.list_layers('data/processed/rubble_loop.gpkg'))"
```

The existing plotting script writes QGIS, Python and overlay panels for full Gaza and for a 500 m × 500 m Gaza City sample containing 580 footprints in each output. Both PNGs are local and ignored under `data/outputs/validation/`: `de009-osm-buildings.png` and `de009-osm-buildings-zoom.png`.

All 59 tests passed, including four focused cases for polygon extraction, attribute preservation, CRS, validity and coverage. `pip check` reported no broken requirements.
