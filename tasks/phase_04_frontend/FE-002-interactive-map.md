# FE-002 — Interactive Map & Geographic Filters

- Author: Omar Haj Daoud
- Phase: Frontend Development
- Branch: `task/FE-002-interactive-map`
- Date: 2026-12-15
- Status: Implementation and local validation complete.
- Pull request: https://github.com/sedra-fares/RubbleLoop/pull/50.

## Objective

Implement an interactive spatial map for RubbleLoop
that allows users to explore spatial datasets and
filter features by geographic area.

The map integrates with the existing FastAPI backend
and uses Folium and Streamlit for interactive
geospatial visualization.

## Implemented Features

- Interactive map with OpenStreetMap basemap.
- Gaza boundary visualization.
- Governorate, locality, and neighborhood selection.
- Cascading geographic filters.
- Automatic map positioning for selected areas.
- Multiple spatial layer selection.
- Layer visibility controls.
- Debris estimate visualization.
- Building and road damage visualization.
- Building footprint visualization.
- Residential area visualization.
- Critical facility visualization.
- Feature tooltips.
- Color-coded map legends.
- Configurable feature display limits.
- Matching and returned feature counts.
- Truncation warnings.
- Empty layer and empty result handling.
- Bilingual geographic labels.

## Backend Integration

The frontend communicates with the existing spatial
data and geographic area APIs.

The integration supports geographic filtering,
GeoJSON retrieval, layer availability, and feature
display limits.

## Backend Bug Fix

During manual integration testing, the Gaza boundary
endpoint returned HTTP 500 because temporal spatial
attributes contained Timestamp objects that could
not be serialized into JSON.

A dedicated spatial attribute serializer was added
to convert supported temporal values into ISO 8601
strings.

A regression test was added to verify the fix.

The existing endpoint behavior and geographic
filtering functionality were preserved.

## Basemap

OpenStreetMap is used as the default basemap.

The previous CARTO basemap was replaced after
manual testing showed that an API key was required.

Map attribution is preserved.

## Files Added

- `frontend/map_view.py`
- `tests/test_frontend_map.py`
- `tasks/phase_04_frontend/FE-002-interactive-map.md`

## Files Updated

- `frontend/app.py`
- `requirements.txt`
- `src/rubbleloop/backend/main.py`
- `tests/test_backend_spatial.py`
- `documentation/frontend.md`
- `tasks/README.md`

## Automated Testing

Targeted backend and frontend integration tests:

- 90 passed.
- 1 dependency deprecation warning.

Project-wide validation before the final basemap update:

- 1319 passed.
- 1 skipped.
- 2 deselected due to previously identified local
  testing limitations.
- 1 dependency deprecation warning.

Final frontend validation after the basemap update:

- 44 passed.

Additional checks:

- No broken Python requirements.
- No whitespace errors reported by git diff --check.

## Manual Validation

The following functionality was successfully tested
using the running backend and Streamlit frontend:

- Gaza boundary rendering.
- Governorate selection.
- Locality selection.
- Neighborhood selection.
- Debris estimates.
- Building footprints.
- Building damage.
- Road damage.
- Critical facility points and polygons.
- Multiple layer visualization.
- Feature tooltips.
- Map legends.
- Feature display limits.
- Empty layer selection.
- Empty geographic query results.
- OpenStreetMap basemap rendering.

The Gaza boundary and debris feature endpoints
returned HTTP 200 after the serialization fix.

## Limitations

- Feature limits are applied to maintain responsive
  browser performance.
- Displayed features may represent only a subset
  of the matching dataset.
- The returned subset is not necessarily spatially
  representative of the selected area.
- Features are selected through spatial intersection
  and are not clipped to geographic boundaries.
- Empty results do not establish the absence of
  real-world infrastructure.
- Debris estimates and damage observations do not
  establish operational or structural safety.
- Basemap tiles require an internet connection.

## Result

The interactive map is implemented and integrated
with the RubbleLoop backend.

Users can explore spatial datasets through
geographic selection, interactive visualization,
layer controls, and configurable feature limits.

## Next Steps

- Spatial statistics dashboard.
- Debris hotspot visualization.
- Reconstruction priority visualization.
- AI assistant frontend integration.