# DE-019 — Automated Preprocessing Pipeline and GitHub Actions CI

- Branch: `task/DE-019-automated-pipeline-ci`
- Date: 2026-12-02
- Status: Implementation and local validation complete. Approved locally. Pull request review pending.
- Pull request: [DE-019 — Automated Preprocessing Pipeline and GitHub Actions CI (#15)](https://github.com/sedra-fares/RubbleLoop/pull/15)

Verified that [DE-018 PR #14](https://github.com/sedra-fares/RubbleLoop/pull/14) was merged and branched from updated `main` at `6b5abc0`. DE-016 remains deferred.

## Implementation

The pipeline loads the existing configuration and checks the six raw datasets, required vector layers, WorldPop band and metadata, historical QGIS files, output paths and the DE-007 manifest. The manifest covers the configured inputs, including the contents of both File Geodatabases. The historical UNEP reference keeps its literal newline. QGIS software is unnecessary.

Each run copies its inputs and reference files into a fresh ignored workspace. Existing preprocessing functions write the nine vector layers and WorldPop raster there, then the DE-017 diagnostics and DE-018 QA run against those outputs. A failed stage stops downstream processing. An integrated FAIL exits nonzero, while WARNING alone allows the run to finish. A readable log and JSON summary include the outcome, UTC timestamps, elapsed times, paths and errors. An original-file integrity check runs after processing or after a failure following successful preflight. The pipeline leaves all approved outputs in place and provides no automatic publication.

The optional approved-output comparison aligns vector features by their source keys. It checks inventory, feature count, native CRS, stored schema, geometry types, dimensions and attributes including classifications, debris estimates and nulls. It checks XY topological equality and normalized XYZ equivalence for geometries carrying Z. Raster metadata, masks and valid pixel values are compared on the native grid. DE-018 continues to apply the existing numerical tolerances.

## Isolated reproduction

Latest run `data/outputs/pipeline/run-88drtgat/` completed in **52.261 seconds** on macOS arm64 with CPython 3.12.13. This excludes plotting.

| Stage | Seconds |
| --- | ---: |
| Preflight | 0.550 |
| Isolate inputs | 0.210 |
| Gaza boundary | 0.080 |
| OSM roads | 2.316 |
| OSM buildings | 11.345 |
| UNOSAT building damage | 9.783 |
| UNOSAT road damage | 4.759 |
| UNEP debris | 0.566 |
| WorldPop | 0.036 |
| Residential land use | 0.485 |
| Critical facilities | 2.352 |
| DE-017 diagnostics | 0.781 |
| DE-018 integrated validation | 13.095 |
| Compare approved outputs | 5.499 |
| Original file integrity | 0.402 |

All nine vector layers matched the approved package, with no XY or XYZ differences. WorldPop matched its approved 420 × 450 grid, affine transform, resolution, CRS, data type and NoData value, with 43,593 matching valid pixels and zero mask or value differences.

Both DE-017 reports matched the previous JSON results. Summed UNOSAT feature lengths were 4,494.582975 km raw and 4,493.654066 km processed. Five records were excluded and five shortened, for 928.908769 m removed. The UNEP totals were 54,720,544.34 t for full estimates on intersection, 54,664,573.72 t for full estimates on centroid inclusion and 54,633,861.00 t for proportional area weighting. These calculations reproduce the diagnostics. The existing preprocessing policies still apply.

DE-018 reported **111 PASS, 7 WARNING, 0 FAIL**, matching the [documented warning baseline](DE-018-integrated-spatial-validation.md#warnings-and-file-integrity). All 150 manifest entries matched and all 158 original raw, reference and processed files kept their SHA-256 checksums.

## Review commands and limits

From the repository root with the environment active:

```sh
python -m rubbleloop.preprocessing.pipeline . --compare-approved
python scripts/plot_de018.py data/outputs/pipeline/run-d28xb614
python -m pip check
python -m pytest -q
git diff --check
```

Use the newly printed run directory to plot a fresh build. The latest run root holds `pipeline.log` and `pipeline-summary.json`. Its `data/metadata/` contains the DE-017 JSON reports and DE-018 JSON and Markdown QA reports. All seven DE-018 PNGs were regenerated from the earlier reviewed run at `data/outputs/pipeline/run-d28xb614/data/outputs/validation/`. A test run used approximately 916 MiB of local disk space for the staging outputs and input copies. Recover from a failure by inspecting the retained workspace, correcting the issue and rerunning into a new directory.

The full suite passed **107 tests** both from the checkout and in a temporary source tree without GIS datasets or the manifest. Dependency and whitespace checks passed. The GitHub Actions workflow uses Ubuntu and Python 3.12 for PRs targeting `main`, pushes to `main`, and manual runs. It uses read-only repository permissions and runs `pip check` and `pytest` on synthetic test inputs. The workflow YAML was checked locally. Hosted Ubuntu execution remains unverified until the first GitHub Actions run.
