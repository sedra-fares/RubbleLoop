# Project structure

| Path | Purpose |
| --- | --- |
| `data/raw/` | Original datasets, preserved byte for byte |
| `data/reference/qgis/` | QGIS outputs used for validation |
| `data/processed/` | Python-generated spatial datasets |
| `data/metadata/` | Generated metadata and processing reports |
| `data/outputs/` | Local validation figures, isolated pipeline runs and future analysis outputs |
| `config/` | Dataset registry and agreed preprocessing defaults |
| `src/rubbleloop/` | Python package with directories for core, preprocessing, validation, data access, analysis, MCP, LLM, and backend |
| `frontend/` | Streamlit application and Folium maps |
| `scripts/`, `notebooks/`, `tests/` | Project entry points, exploratory work, and tests |
| `documentation/`, `tasks/` | Shared documentation and phase-based task records |
| `logs/` | Local runtime logs |

Git tracks directory markers for local data paths. Keep validation summaries intended for the team in `documentation/`. Component owners decide how to arrange code inside their directories.

## Data configuration

- [datasets.yaml](../config/datasets.yaml) maps six datasets to nine vector inputs and one raster band and records the QGIS references and Python output paths. Raw file and directory names and expected source metadata follow the [source records](data_sources.md). The historical UNEP QGIS reference name contains a literal newline, encoded as `\n` in YAML. Windows file APIs do not support that filename. A portable copy name or mapping remains to be agreed, and the processed Python layer is stored in the shared GeoPackage.
- [preprocessing.yaml](../config/preprocessing.yaml) records the Gaza boundary filter, missing-value preservation, retention of original UNEP boundary-cell estimates without area weighting, native-grid pixel-center masking with source NoData for WorldPop, and the GeoPackage and GeoTIFF formats.

Paths use the repository root. The YAML can load without the separately managed local inputs. Use `load_configuration(repository_root)` from `rubbleloop.core.config` to validate the settings and resolve paths. Call `missing_raw_inputs(configuration)` separately to report absent raw inputs by dataset ID. A path that exists still needs spatial inventory and validation.

The [data dictionary](data_dictionary.md) describes the approved processed files. The [pipeline guide](data_pipeline.md) explains the ignored run layout and safe cleanup. [Quality assurance](quality_assurance.md) records the validated baseline.

See [data sources](data_sources.md), [limitations](limitations.md), and the [historical task records](../tasks/README.md) for the current evidence.
