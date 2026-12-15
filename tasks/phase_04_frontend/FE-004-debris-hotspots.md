# FE-004 — Debris Hotspots

## Status

Implemented and locally validated.

## Objective

Implement an interactive debris hotspot visualization page using
the existing DBSCAN spatial analysis backend, and improve debris
coverage in the Interactive Map.

## Implemented Features

### Debris Hotspots

- Integrated the existing `/analysis/hotspots` API endpoint.
- Added configurable DBSCAN parameters:
  - Neighborhood distance (eps).
  - Minimum samples.
- Displayed summary metrics:
  - Total debris cells.
  - Number of clusters.
  - Clustered cells.
  - Noise cells.
- Implemented an interactive Folium map displaying cluster membership.
- Added cluster selection and noise visibility controls.
- Added tooltips showing cluster ID, source ID, and debris estimates.
- Added individual cluster details.
- Added a top-10 clusters chart ranked by known debris estimates.
- Added a cluster statistics table.
- Implemented paginated debris geometry retrieval.
- Added session-state caching and API error handling.

### Interactive Map Improvement

- Added the "Show all matching debris cells" option.
- Enabled complete debris visualization by default.
- Implemented paginated retrieval of matching debris cells.
- Preserved geographic filtering by governorate, locality, and neighborhood.
- Preserved the existing API request limit of 5,000 features.
- Preserved feature limits for other map layers.
- Added pagination and response consistency validation.
- Updated displayed layer information to distinguish complete
  and limited results.

## Technical Implementation

The frontend uses Streamlit, Folium, and the existing FastAPI backend.

DBSCAN clustering is performed by the backend. The frontend
retrieves the analysis results and joins cluster assignments
with debris cell geometries using source identifiers.

Complete debris visualization retrieves multiple pages rather
than increasing the maximum number of features per API request.

## Validation Results

### Default DBSCAN Parameters

- EPS: 250 metres.
- Minimum samples: 5.
- CRS: EPSG:32636.
- Total debris cells: 6,939.
- Clusters: 443.
- Clustered cells: 6,333.
- Noise cells: 606.

### Alternative DBSCAN Parameters

- EPS: 500 metres.
- Minimum samples: 3.
- Clusters: 1.
- Clustered cells: 6,939.
- Noise cells: 0.

### Complete Debris Visualization

When complete debris visualization is enabled for All Gaza:

- Returned features: 6,939.
- Matching features: 6,939.
- Limited: False.

When disabled, the selected feature limit applies normally.

Building Damage and Road Damage remain limited independently
to preserve browser performance.

## Testing

Validated through automated tests and manual browser testing.

Manual validation covered:

- Default and alternative DBSCAN parameters.
- Cluster selection.
- Noise visibility.
- Map tooltips.
- Cluster statistics and charts.
- Complete and limited debris visualization.
- Geographic filtering.
- Multiple map layers.
- Feature limit behavior.

## Limitations

- Cluster colors may repeat and do not represent debris severity.
- DBSCAN groups spatially nearby cell centroids, including cells
  with missing debris estimates.
- Noise does not indicate the absence of debris.
- Missing estimates are not equivalent to zero debris.
- Results are intended for exploratory spatial analysis,
  not operational safety decisions.

## Data Sources

- UNEP debris estimates, 8 July 2025.
- Existing project spatial analysis outputs.
- OpenStreetMap basemap.

## Pull Request

- [PR #52 — FE-004 Debris Hotspots and Complete Debris Visualization](https://github.com/sedra-fares/RubbleLoop/pull/52)
