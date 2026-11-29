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

Spatial calculations are deterministic Python functions independent of the LLM. For natural-language requests, the LLM selects tools and explains their returned results. The statistics in its responses must come from those results.

The frontend can request map layers and statistics through FastAPI without invoking the LLM. Preprocessing runs separately from application startup. The application reads approved files through the shared data access layer.

The dataset registry separates original inputs, QGIS comparison references, and planned Python outputs. Configuration can load before spatial inputs are available. Preprocessing tasks can check input availability separately. See the [configuration and data locations](project_structure.md#data-configuration).

Spatial preprocessing validation pairs numerical checks with comparison PNGs when a reference is available. Use the same display CRS, extent, and scale for the reference, result, and overlay. Keep generated images under `data/outputs/validation/`. See [DE-008](../tasks/phase_01_data_engineering/DE-008-osm-roads-preprocessing.md#reproduce-and-inspect) for the plotting command.
