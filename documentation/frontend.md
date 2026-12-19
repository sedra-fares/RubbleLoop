# RubbleLoop Frontend

> For the merged Phase 5 assistant and workspace interfaces, use the [frontend integration handover](geoai_frontend_handover.md). This guide describes the frontend already on main and does not certify the separate frontend development branch.

## Overview

The RubbleLoop frontend uses Streamlit as the presentation
layer of the spatial decision support system.

The frontend communicates with FastAPI and does not implement
independent spatial analysis algorithms or directly access
restricted spatial datasets.

## Running the Application

Activate the project virtual environment.

Start the backend:

```sh
python -m uvicorn rubbleloop.backend.main:app --reload
```

In a separate terminal, start the frontend:

```sh
python -m streamlit run frontend/app.py
```

Default frontend URL: http://localhost:8501

Default backend URL: http://127.0.0.1:8000

## Frontend Structure

- `frontend/app.py`: Main Streamlit application and navigation.
- `frontend/api_client.py`: Shared HTTP client and error handling.
- `frontend/__init__.py`: Frontend package initialization.
- `frontend/map_view.py`: Interactive geographic maps and layers.
- `frontend/statistics_view.py`: Spatial statistics and charts.
- `frontend/hotspots_view.py`: DBSCAN cluster visualization.
- `frontend/priority_view.py`: Residential priority map and ranking.
- `frontend/assistant_view.py`: AI chat and conversation controls.

## Backend Configuration

The API client uses the RUBBLELOOP_API_URL environment
variable when provided.

Otherwise, it connects to http://127.0.0.1:8000.

## Implemented Features

- Application layout and sidebar navigation.
- Backend health monitoring.
- API version display.
- Approved vector layer availability.
- Dataset availability indicators.
- Connection and API error handling.
- Reusable JSON API client.

## Application Modules

- Overview
- Interactive Map
- Spatial Statistics
- Debris Hotspots
- Priority Analysis
- AI Assistant

The Overview module is implemented in FE-001.

The Interactive Map module is implemented in FE-002.

The Spatial Statistics module is implemented in FE-003.
The Debris Hotspots module is implemented in FE-004.

The Priority Analysis module is implemented in FE-005.
The AI Assistant module is implemented in FE-006.
All six navigation modules are implemented.

## Testing

Run the frontend API client tests:

```sh
python -m pytest tests/test_frontend_api.py -v
```

The tests use mocked HTTP responses and do not require
a running backend or restricted spatial datasets.

## Limitations

Dataset availability refers to the configured vector layers.

Availability does not independently confirm dataset quality,
completeness, or current field conditions.

The frontend supports exploratory analysis and reconstruction
planning and does not certify operational safety.

## Interactive Map — FE-002

The interactive map uses Folium and streamlit-folium
to visualize the approved spatial datasets.

### Implemented Features

- Interactive map with zooming and panning.
- Gaza study boundary.
- Multiple selectable spatial layers.
- Governorate, locality, and neighborhood selection.
- Cascading geographic filters.
- Selected geographic boundary highlighting.
- Automatic map zoom to the selected geographic area.
- Debris quantity visualization.
- Building and road damage classifications.
- Spatial feature tooltips.
- Thematic map legends.
- Configurable feature limits.
- Matching and returned feature counts.
- Truncation warnings.
- Five-minute read-only API response caching.
- Manual map data refresh.
- API error and empty-result handling.

### Backend Integration

The map consumes the following existing endpoints:

- GET `/layers`
- GET `/layers/{layer_name}/features`
- GET `/areas/governorates`
- GET `/areas/localities`
- GET `/areas/neighborhoods`
- GET `/areas/geometry`

The frontend does not directly read spatial datasets
or implement independent spatial analysis algorithms.

All displayed spatial features are retrieved from
the backend as WGS84 GeoJSON.

### Visualization Rules

Debris estimates use fixed visualization intervals.

Missing estimates are displayed in gray and are
not interpreted as zero debris.

Building damage colors use the approved
`Main_Damage_Site_Class_13` classifications.

Road damage colors use the approved
`Classification3` classifications.

### Performance and Limitations

The default displayed feature limit is 1,000 features per limited layer.
Users can select limits between 100 and 5,000.

The **Show all matching debris cells** option is enabled by default and
uses the backend offset pagination to retrieve every matching UNEP debris
cell in pages of at most 5,000. It preserves the selected geographic
filter (or Gaza boundary bounding box), checks page counts and source IDs,
and rejects incomplete results. Turning the option off restores the
selected limit for debris. Other layers always retain their selected limit.
Paging assumes stable source data. Full debris rendering may take longer.

Limited results are explicitly identified and
must not be interpreted as complete datasets.

Geographic filtering selects intersecting features
without clipping their geometries.

Neighborhood and locality relationships represent
spatial intersections rather than official
administrative assignments.

Map panning and zooming do not automatically
request additional features.

External basemap tiles require internet access.

The map does not certify structural safety,
road passability, or safe debris removal.

### Testing

Run:

    python -m pytest tests/test_frontend_map.py -v

The tests use synthetic GeoJSON features and do not
require restricted spatial datasets.

## Spatial Statistics Dashboard (FE-003)

The Spatial Statistics module presents the existing
spatial analysis results through the Streamlit interface.

### Integrated Endpoints

| Section | Endpoint |
| --- | --- |
| Debris Statistics | GET /analysis/debris |
| Building Damage | GET /analysis/building-damage |
| Residential Exposure | GET /analysis/residential-exposure |
| Population Exposure | GET /analysis/population-exposure |

### Features

- Summary metrics and descriptive statistics.
- Debris coverage and percentile charts.
- Building damage classification charts.
- Governorate and municipality distributions.
- Residential-area exposure statistics.
- WorldPop population estimates.
- Population sensitivity comparison.
- Loading states and API error handling.
- Empty-result handling.
- OSM identifiers for unnamed residential areas.

### Implementation Decisions

- Spatial calculations remain in the backend analysis layer.
- The frontend retrieves existing analysis results through
  the shared API client.
- Only the selected statistics category is requested.
- Fixed-axis Vega-Lite charts are rendered through Streamlit without
  introducing additional visualization dependencies.
- Statistics are independent of interactive map feature limits.

### Limitations

- The dashboard reports statistics for the configured
  datasets and mapped residential areas.
- Missing debris estimates are not equivalent to zero.
- Damage classifications do not establish structural safety.
- WorldPop estimates do not represent verified current
  population counts.
- All-touched population estimates are sensitivity results.

### Testing

Run:

```sh
python -m pytest tests/test_frontend_statistics.py -v
```

## Debris Hotspots (FE-004)

- Run existing DBSCAN analysis through GET `/analysis/hotspots`.
- Default parameters: eps 250 metres (configured EPSG:32636), min_samples 5.
- UI bounds: 1–2,000 metres and 1–100 samples, for interactive use.
- Retrieve all debris geometries in pages of at most 5,000 through
  `/layers/unep_debris_gaza/features`, using offset and native FID joins.
- Show summary metrics, cluster selection, optional noise display, map
  tooltips, ranked top-ten known debris chart and detailed cluster table.
- Store the last successful analysis in session state; rerun explicitly
  to refresh. No DBSCAN calculations run in the frontend.
- Cluster colors may repeat; gray denotes noise. Clusters are based on
  centroid proximity, not debris quantity or safety. Unknown-only
  cluster totals are shown as N/A rather than zero.
- Results cover the configured dataset, not the geographic selection
  on the Interactive Map. Geometry paging assumes stable source data.

Run focused tests:

    python -m pytest tests/test_frontend_hotspots.py tests/test_backend_spatial.py tests/test_backend_analysis.py -v

## Priority Analysis (FE-005)

- Read GET `/analysis/priority` and preserve its existing ranks, scores,
  score scale and fixed weights (40/30/20/10 in the current model).
- Retrieve residential polygons through GET
  `/layers/residential_areas_gaza/features` with bounded offset pagination;
  match records by the `osm_id` property, not the native feature ID.
- Validate scores, ranks, counts, weights, complete geometry retrieval
  and one-to-one join identifiers. Display an error instead of incomplete results.
- Show summary metrics, model weights, a score-colored map, selected-area
  rank and criterion breakdown, top-ten chart and complete ranking table.
- All ranked polygons are shown by default; optionally focus the map on the
  selected area. Color intervals are equal-width visualization bands only.
- The ranking chart uses a fixed 0–100 axis and no zoom/pan selection.
- Store results in session state per API URL; refresh explicitly. The map
  selection does not recalculate scores or change the full ranking.
- Weighted points explain the backend result approximately (input scores
  are rounded). No priority scoring algorithm or weights are changed.
- Scope is the configured mapped residential polygons, not all Gaza
  neighborhoods, localities or population. Scores are relative, not
  operational safety or clearance assessments.

Run focused tests:

    python -m pytest tests/test_frontend_priority.py tests/test_frontend_api.py tests/test_backend_analysis.py tests/test_priority_scoring.py -q

## AI Assistant (FE-006)

- Use the existing FastAPI `/assistant/health` and `/assistant/ask`
  endpoints. The frontend does not invoke Gemini or MCP directly.
- Accept Arabic and English questions (up to 4,000 characters), render
  answers and conversation history, and reuse the returned session ID
  for follow-up questions. State is isolated per Streamlit session and API URL.
- Display successful tool names, provider/model, processing rounds, evidence
  and clarification flags, and validation warnings from the API.
- Preserve structured errors, including provider quota and timeout errors;
  requests are never automatically retried. An expired session requires a
  new conversation. New conversation deletes the known backend session
  via `DELETE /assistant/sessions/{session_id}` before clearing the transcript.
- Assistant readiness is local initialization only. Gemini credentials stay
  in the ignored backend `.env`; restart the backend after configuration changes.
- Backend context is bounded and in memory. Browser refresh/disconnect or backend
  restart can lose state; abandoned backend sessions may remain until restart.
  This is a local-development interface, not an authenticated multi-user service.
- The frontend reports backend validation metadata, not independent fact checking.
  Answers support exploratory analysis, not operational or current safety decisions.

Run focused tests:

    python -m pytest tests/test_frontend_assistant.py tests/test_frontend_api.py tests/test_backend_assistant.py -q

## Integration Validation (FE-007)

With the FastAPI server running and the approved local data available, run
from the repository root:

    python -m scripts.check_integration

The checker uses the shared frontend API client and the existing hotspot
and priority geometry joins. It verifies health, required vector layers,
geographic filter responses, limited feature collections, invalid-limit
handling, statistics consistency, complete debris pagination and source-ID
matching, residential priority geometry matching, and assistant readiness.
Checks use configured data rather than fixed snapshot counts. It does not
write datasets, start servers, or send an LLM question. Exit codes: 0 = checks
passed and assistant locally ready; 1 = integration check failed; 2 = spatial
checks passed but assistant locally unavailable. Local readiness does not
verify provider credentials, connectivity or quota.

Run the synthetic checker tests independently of the live server:

    python -m pytest tests/test_frontend_integration.py -q

Then run the existing full regression suite. The GitHub Actions workflow
uses synthetic fixtures; it does not replace local data or browser testing.

### Manual browser and provider checklist

- Overview: verify connection status, API version and layer availability.
- Interactive Map: select a governorate/locality and, where available, a
  neighborhood; toggle layers; compare full debris with limited display;
  verify the returned/matching counts and legends.
- Spatial Statistics: open all four categories, check charts and tables,
  and verify scrolling does not rescale charts.
- Debris Hotspots: run default and alternative DBSCAN parameters; inspect
  cluster tooltips, select a cluster, and toggle noise cells.
- Priority Analysis: select a ranked area, toggle selected-only display,
  compare map tooltips with the ranking and score breakdown.
- AI Assistant: ask an English question, a follow-up, and an Arabic question
  in a new conversation; inspect answer metadata and compare with the
  configured data or direct analysis. Live questions consume provider quota.
- Navigate between modules; confirm no unexpected errors or repeated chat
  requests. Restart the backend as needed and verify connection recovery.

The checklist is a test plan, not a claim that every check has passed.
The application is not an authenticated production service.
