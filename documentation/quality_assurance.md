# Quality assurance

The approved snapshot passed integrated validation with **111 PASS, 7 WARNING, 0 FAIL** across all nine vector layers and the WorldPop raster. All **150 DE-007 manifest entries** matched, and SHA-256 inventories confirmed **158 original files unchanged** across raw inputs, QGIS references and processed data.

## What was checked

- Vector checks cover expected layers, counts, native CRS, stored field types, source identifiers, geometry types and dimensions, validity and Gaza boundary coverage. Containment uses the approved numerical tolerances where needed.
- Raster checks cover the native grid, dimensions, data type, NoData, pixel-centre masking, valid zero values and pixel-wise agreement with the QGIS reference.
- Regression checks compare against QGIS references where available and filtered raw sources for the boundary, residential land use and facility representations. Cross-layer alignment statistics describe intersections without asserting that overlapping features refer to the same real-world object.
- The latest accepted isolated reproduction took **52.261 seconds** excluding figures. It rebuilt the nine layers with zero XY or XYZ differences, reproduced WorldPop with zero mask or pixel-value differences, and reproduced both DE-017 reports. The approved package stayed unchanged. [DE-018 results](../tasks/phase_01_data_engineering/DE-018-integrated-spatial-validation.md) · [DE-019 reproduction](../tasks/phase_01_data_engineering/DE-019-automated-pipeline-ci.md)
- **107 tests** passed locally and in a source tree without GIS datasets. Ubuntu and Python 3.12 CI also passed installation, dependency and pytest checks. CI runs with synthetic fixtures. The Gaza snapshot and file integrity checks run locally. [PR CI run](https://github.com/sedra-fares/RubbleLoop/actions/runs/46976265087) · [Main CI run](https://github.com/sedra-fares/RubbleLoop/actions/runs/46977156500)

Use the [pipeline guide](data_pipeline.md) to find the run logs and JSON and Markdown reports. The integrated validator can check the approved package directly with `python -m rubbleloop.validation.integrated .`. An integrated FAIL returns exit code 1. Warnings alone allow exit code 0.

## Seven known warnings

| Warning | Implication |
| --- | --- |
| UNEP missing estimates and uncovered area | 1,397 cells have unknown estimates and 3.501648 km² has no cell coverage. Partially clipped cells retain their full original estimates. |
| Unknown UNOSAT road damage | 13,337 NULL classifications remain unknown. Classified segments also need separate passability evidence. |
| Incomplete OSM building types | 95.70% of footprints have no explicit type. Generic tags cannot support comprehensive building classification. DE-016 remains deferred. |
| Incomplete residential coverage | Explicit polygons cover about 1.51% of Gaza and provide supplementary context. |
| Unresolved facility representations | The 1,640 point and polygon rows describe mapped features, with possible overlap between representations of the same facility. A unique facility count remains unverified. |
| Different source dates | July 2025 assessments and November 2026 OSM may describe changed conditions. Spatial overlap alone cannot establish correspondence. |
| WorldPop model and source coverage | The raster estimates people per pixel and has a southern source gap of about 7.95 m². It cannot verify current population or displacement. |

These checks establish reproducibility and agreement with the selected inputs and references. Real-world accuracy still depends on source coverage, observation dates, mapping quality and independent verification. Structural safety, road passability, facility operation and accessibility require separate evidence. See [limitations](limitations.md).
