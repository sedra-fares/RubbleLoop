# Architecture

```text
Raw data
  → Python preprocessing
  → Validation
  → Approved processed datasets
  → Shared data access layer
  → Spatial analysis engine
      ├── MCP tools → LLM orchestration ──┐
      └── Direct API queries ─────────────┤
                                          ↓
                                       FastAPI
                                          ↓
                                   Streamlit + Folium
```

The proposed analysis functions will run independently of the LLM. For natural-language requests, the LLM will select tools and explain the statistics returned by those tools.

In the proposed application, the frontend will request map layers and statistics through FastAPI, and the shared data access layer will read the approved files. The preprocessing pipeline is implemented and runs as a separate local command.

The dataset registry separates original inputs, QGIS comparison references, and approved Python output paths. Configuration can load before spatial inputs are available. Preprocessing tasks can check input availability separately. See the [configuration and data locations](project_structure.md#data-configuration).

Spatial preprocessing validation pairs numerical checks with comparison PNGs when a reference is available. Use the same display CRS, extent, and scale for the reference, result, and overlay. Keep generated images under `data/outputs/validation/`. See [DE-008](../tasks/phase_01_data_engineering/DE-008-osm-roads-preprocessing.md#reproduce-and-inspect) for the plotting command.

## Automated preprocessing and validation

The [local preprocessing pipeline](data_pipeline.md) checks source availability and integrity before creating spatial outputs. It copies the configured inputs and QGIS comparison assets into a new run directory, then calls the existing layer functions in dependency order. The DE-017 diagnostics and DE-018 integrated validation consume the rebuilt package in that directory. Numerical checks use the existing thresholds. Historical QGIS files support validation of Python outputs. The existing approved package stays in place throughout the run.

Each run records timestamps, durations, output paths and errors. A failed stage stops subsequent processing. An integrated FAIL causes a nonzero exit, while known warnings are available in the QA reports. An optional reproduction comparison checks the rebuilt spatial and tabular contents against the approved package. The existing QA plotting script can render figures from any completed run. The [GitHub Actions workflow](setup.md#github-actions-tests) exercises the Python tests independently of the local spatial data.
