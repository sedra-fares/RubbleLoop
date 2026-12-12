
# MCP-002 — Spatial Analysis Tools

## Status

Implementation and testing completed.
Pull request pending.

## Objective

Expose the existing RubbleLoop spatial analysis functions
as callable MCP tools for subsequent LLM integration.

## Implementation

Created `src/rubbleloop/mcp_server/analysis_tools.py`
and registered nine spatial analysis tools in the MCP server.

| MCP Tool | Purpose |
|---|---|
| get_debris_statistics | Gaza-wide debris statistics |
| get_debris_by_area | Debris quantities by locality or neighborhood |
| get_building_damage | Building damage distributions |
| get_debris_clusters | Spatial debris clustering |
| find_nearby_features | Features near positive debris cells |
| get_road_damage | Road damage and building proximity |
| get_residential_exposure | Building assessment exposure within residential polygons |
| get_population_exposure | Estimated population within residential zones |
| get_priority_ranking | Relative reconstruction priority scores |

## Technical Decisions

- Reuse existing spatial analysis functions rather than
  duplicate GIS calculations inside the MCP server.
- Validate tool parameters and restrict result sizes.
- Preserve source information, units, and methodological
  limitations in tool responses.
- Convert NumPy, Pandas, datetime, and CRS objects into
  JSON-compatible values.
- Convert non-finite numeric values into JSON null.
- Support structured MCP responses and JSON-encoded
  text responses in protocol integration tests.
- Use the existing stdio MCP transport.

## SA-009 Integration Correction

Updated `debris_quantity_by_locality_neighborhood.py`
to use the shared supplementary data access functions:

- load_localities
- load_neighborhoods

The original implementation referenced a different
supplementary data directory.

The correction aligns SA-009 with the established
supplementary data engineering interface without
changing the spatial allocation methodology.

All five existing SA-009 tests passed.

## Testing

### Direct Real-Data Execution

All nine spatial tools executed successfully using
the local processed datasets.

### Automated MCP Tests

Command:

    python -m pytest tests/test_mcp_server.py tests/test_mcp_analysis_tools.py -v -s

Result:

    71 passed in 27.84s

Coverage includes:

- Server initialization and health check.
- Tool registration and discovery.
- Input validation.
- Ranking and geographic identifier filtering.
- JSON serialization.
- Execution of all nine spatial tools through MCP.

### Project Regression Testing

Result:

    350 passed, 1 skipped, 2 deselected in 42.45s

Two existing symlink-related tests were excluded
because of Windows permission limitations:

- test_symlink_cannot_escape_repository
- test_configuration_file_cannot_escape_repository

Real-data protocol tests skip when the required
private processed datasets are unavailable.

## Environment Issue

A conflict between PostgreSQL/PostGIS PROJ data
and Rasterio's PROJ installation caused CRS errors.

Resolved for the current PowerShell session using:

    Remove-Item Env:PROJ_LIB -ErrorAction SilentlyContinue
    Remove-Item Env:PROJ_DATA -ErrorAction SilentlyContinue

This is a local environment issue and does not require
changes to the spatial analysis implementation.

## Known Limitations

- Geographic name resolution is not yet implemented.
- Several tools currently provide Gaza-wide results.
- Residential analysis uses mapped OSM residential
  polygons rather than complete locality boundaries.
- Residential exposure measures building assessment
  features, not direct debris exposure.
- Population exposure estimates population within
  residential zones, not people near debris.
- Debris clustering uses spatial proximity rather
  than debris-weighted clustering.
- Unknown debris quantities are not equivalent to zero.
- Facility proximity does not establish accessibility,
  operational status, or safety.
- Priority scores are relative planning indicators.
- Analysis result caching is not yet implemented.
- LLM integration remains outside this task's scope.

## Deliverables

- Spatial analysis MCP wrappers.
- Nine registered spatial analysis tools.
- Automated wrapper tests.
- Real-data MCP protocol integration tests.
- SA-009 supplementary data access correction.
- MCP spatial tool documentation.

## Pull Request

Pending.
