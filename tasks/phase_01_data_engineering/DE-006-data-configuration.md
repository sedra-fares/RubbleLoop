# DE-006 — Data Configuration

- Author: Sidra
- Phase: Data Engineering
- Branch: `task/DE-006-data-configuration`
- Start date: 2026-11-29
- Status: Implementation and validation complete. Pull request review pending.
- Pull request: [DE-006 — Data Configuration (#3)](https://github.com/sedra-fares/RubbleLoop/pull/3)

## Objective and motivation

Establish a small, repository-relative configuration that upcoming Python data engineering tasks can validate before opening any spatial files.

## Inputs and dependencies

Verified that [DE-005 PR #2](https://github.com/sedra-fares/RubbleLoop/pull/2) merged into `main` at `697a0f0`. Fetched `origin`, fast-forwarded local `main` with `git pull --ff-only origin main`, and branched from the updated commit. Reviewed [DE-001](DE-001-dataset-collection.md), [DE-002](DE-002-qgis-inventory.md), [DE-003](DE-003-qgis-reference-preprocessing.md), the [source guide](../../documentation/data_sources.md), and the [project decisions](../../documentation/important_decisions.md).

## Implementation and decisions

- [datasets.yaml](../../config/datasets.yaml) maps six raw datasets to seven GIS layers. It uses the source names from the historical records, including the two OSM layers in a single source GeoPackage and WorldPop band 1. Expected raw CRS, vector geometry, key source attributes, and raster NoData were cross-checked against DE-001 through DE-003 and the source guide. QGIS references use the planned repository reference directory and preserve the observed names, including the UNEP filename's literal newline. The boundary has no separate QGIS reference file because the saved project filters the raw Admin 1 layer.
- [preprocessing.yaml](../../config/preprocessing.yaml) records `adm1_pcode = PS02`, source missing-value preservation, retention of original UNEP boundary-cell estimates without area weighting, pixel-center WorldPop masking on the native grid with source NoData, and GeoPackage/GeoTIFF formats. Planned output paths appear separately in the registry.
- `load_configuration(repository_root)` uses PyYAML's safe loader, validates required values and boundary references, and resolves data paths within the repository. `missing_raw_inputs(configuration)` explicitly reports absent raw paths and handles File Geodatabases stored as directories.
- Installed and pinned PyYAML 6.0.4 in the existing Python 3.12.13 environment. Declared the runtime dependency in the package metadata and refreshed the editable install with `python -m pip install -e .`.

## Validation and testing

- `python -m pytest -q` passed all 46 tests on macOS arm64 with Python 3.12.13. The 29 configuration cases used temporary YAML files and paths and covered valid loading, invalid values and YAML, missing keys and raw inputs, and paths outside the checkout.
- The first final run caught a stale error-message expectation for the string `"true"`. Updated the test to match the mandatory Boolean rule and verified both preservation flags reject strings, false, integers, and missing keys. The loader validation stayed unchanged.
- `python -m pip check` reported no broken requirements. Installed package metadata declared the PyYAML requirement.
- Relative Markdown links and anchors, Git whitespace, and ignore checks passed. The configuration YAML remains trackable, and local datasets, credentials, environments, and caches remain ignored.

## Limitations and pending decisions

The repository paths describe planned local placement. Data distribution, copy approval, source checksum and schema verification, and a portable mapping for the UNEP reference remain open. Windows file APIs do not support the original newline-containing filename. The historical OSM building count discrepancy stays open for DE-009. Target vector CRSs, clipping methods and analysis assumptions remain outside this configuration. No datasets were moved or opened by the loader. No preprocessing or DE-007 implementation was started.

See the [project structure](../../documentation/project_structure.md#data-configuration) for loading and availability checks.
