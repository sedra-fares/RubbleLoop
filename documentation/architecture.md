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

Existing QGIS outputs provide comparison points during validation. See [project structure](project_structure.md) for data locations.
