# RubbleLoop Frontend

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

The remaining modules have navigation placeholders
and will be implemented in subsequent tasks.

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

The default displayed feature limit is 1,000
features per layer.

Users can select limits between 100 and 5,000.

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
- Streamlit native charts are used without introducing
  additional visualization dependencies.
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