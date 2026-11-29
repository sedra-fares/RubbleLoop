# Project structure

| Path | Purpose |
| --- | --- |
| `data/raw/` | Original datasets, preserved byte for byte |
| `data/reference/qgis/` | QGIS outputs used for validation |
| `data/processed/` | Python-generated spatial datasets |
| `data/metadata/` | Generated metadata and processing reports |
| `data/outputs/` | Generated analysis outputs |
| `config/` | Future dataset and preprocessing configuration |
| `src/rubbleloop/` | Python package with directories for core, preprocessing, validation, data access, analysis, MCP, LLM, and backend |
| `frontend/` | Streamlit application and Folium maps |
| `scripts/`, `notebooks/`, `tests/` | Project entry points, exploratory work, and tests |
| `documentation/`, `tasks/` | Shared documentation and phase-based task records |
| `logs/` | Local runtime logs |

Git tracks directory markers for local data paths. Keep validation summaries intended for the team in `documentation/`. Component owners decide how to arrange code inside their directories.

## Pending files

- `config/` contains a directory marker. The dataset registry and preprocessing settings files are pending source and method verification.
- Dataset source documentation, the data dictionary, quality-check documentation, and a data limitations document are pending under `documentation/`. The [historical task records](../tasks/README.md) capture the available evidence in the meantime.
