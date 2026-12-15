# FE-005 — Priority Analysis

## Status

Implemented and validated through automated tests and local browser testing.

## Objective

Visualize the existing multi-criteria reconstruction priority results
for mapped residential areas through the Streamlit application.

## Implemented Features

- Integration with the existing `/analysis/priority` endpoint.
- Summary metrics, backend model weights and relative score scale.
- Complete residential geometry retrieval via the spatial feature API.
- One-to-one geometry join using `osm_id`.
- Interactive Folium map with score colors, rank and score tooltips,
  a legend and selected-area highlighting/focus.
- Selected-area score, rank and breakdown of the four criteria.
- Top-ten priority chart and complete ranked table.
- Explicit refresh, session-state storage, and API/invalid-response handling.

## Technical Implementation

The spatial analysis remains in the existing backend. The frontend does
not change weights or perform independent spatial analysis. Current model
weights: building damage 40%, debris 30%, population exposure 20%,
critical facilities proximity 10%. Weighted points in the selected-area
table explain the result using rounded criterion scores; the authoritative
final score and rank are supplied by the API.

The map shows all ranked mapped residential polygons by default. A focus
option changes only the displayed polygons. Equal-width 20-point bands
are visualization intervals, not validated priority categories. Missing
or mismatched geometry identifiers are reported rather than silently
omitted. Data are retrieved in pages of at most 5,000.

## Testing

### Automated Testing

The combined frontend and backend regression tests completed successfully.

- 177 tests passed.
- 0 failed tests.
- 1 existing OpenTelemetry deprecation warning.
- No broken package requirements.
- Git diff validation passed.

### Manual Validation

- Priority Analysis page loaded successfully.
- All 22 ranked residential polygons were displayed.
- Average priority score: 40.44 / 100.
- Highest priority score: 70.73 / 100.
- Backend scoring weights were displayed correctly.
- Map tooltips displayed residential area, rank, and priority score.
- Residential area selection and map focus worked correctly.
- Weighted criterion contributions matched the final priority score.
- The top-10 chart displayed the correct ranking order.
- The complete ranking table contained all 22 residential areas.

## Limitations

- The model ranks only mapped residential polygons in the configured data.
- Relative normalized scores are not absolute measures of need.
- Unmapped space is not scored; missing source evidence is not proof of
  low need or safety.
- Population estimates are modeled, not verified current counts.
- Results are exploratory and do not establish safe removal or access.

## Data Sources

- Existing spatial analysis outputs and configured OSM, UNOSAT, UNEP,
  and WorldPop datasets; OpenStreetMap basemap.

## Pull Request

- [PR #53 — FE-005 Priority Analysis](https://github.com/sedra-fares/RubbleLoop/pull/53) (Merged).
