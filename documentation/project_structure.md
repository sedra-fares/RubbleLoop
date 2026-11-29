# Project structure

| Path | Purpose |
| --- | --- |
| `data/raw/` | Original datasets, preserved byte for byte |
| `data/reference/qgis/` | QGIS outputs used for validation |
| `data/processed/` | Python-generated spatial datasets |
| `data/metadata/` | Generated metadata and processing reports |
| `data/outputs/` | Generated analysis outputs |
| `config/` | Dataset registry and agreed preprocessing defaults |
| `src/rubbleloop/` | Python package with directories for core, preprocessing, validation, data access, analysis, MCP, LLM, and backend |
| `frontend/` | Streamlit application and Folium maps |
| `scripts/`, `notebooks/`, `tests/` | Project entry points, exploratory work, and tests |
| `documentation/`, `tasks/` | Shared documentation and phase-based task records |
| `logs/` | Local runtime logs |

Git tracks directory markers for local data paths. Keep validation summaries intended for the team in `documentation/`. Component owners decide how to arrange code inside their directories.

## Data configuration

- [datasets.yaml](../config/datasets.yaml) maps six raw inputs to seven GIS layers and records the QGIS reference paths and planned Python outputs. Raw file and directory names and expected source metadata follow the [source records](data_sources.md). The historical UNEP QGIS reference name contains a literal newline, encoded as `\n` in YAML. Windows file APIs do not support that filename. A portable copy name or mapping remains to be agreed, and the planned Python output has its own path.
- [preprocessing.yaml](../config/preprocessing.yaml) records the Gaza boundary filter, missing-value preservation, retention of original UNEP boundary-cell estimates without area weighting, native-grid pixel-center masking with source NoData for WorldPop, and the GeoPackage and GeoTIFF formats.

Paths use the repository root. The YAML can be loaded before the separately approved data copy. Use `load_configuration(repository_root)` from `rubbleloop.core.config` to validate the settings and resolve paths. Call `missing_raw_inputs(configuration)` separately to report absent raw inputs by dataset ID. A path that exists still needs spatial inventory and validation.

## Pending files

- `documentation/data_pipeline.md`, `documentation/data_dictionary.md`, and `documentation/quality_assurance.md` are pending reproducible inventory, preprocessing, and validation.

See [data sources](data_sources.md), [limitations](limitations.md), and the [historical task records](../tasks/README.md) for the current evidence.
