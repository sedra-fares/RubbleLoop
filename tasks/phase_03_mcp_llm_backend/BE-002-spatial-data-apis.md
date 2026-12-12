# BE-002 — Spatial Data APIs & GeoJSON

- Author: Omar Haj Daoud
- Phase: Backend Development
- Branch: `task/BE-002-spatial-data-apis`
- Date: 2026-12-11
- Status: Implementation and local validation complete.
- Pull request: [#27](https://github.com/sedra-fares/RubbleLoop/pull/27) (Merged).

## Objective

Extend the FastAPI backend to provide access to
spatial layer metadata, vector features, and
population raster metadata through REST endpoints.

## Implementation

- Added Pydantic response schemas.
- Implemented vector layer metadata retrieval.
- Implemented spatial feature retrieval as GeoJSON.
- Reused the existing shared spatial data access layer.
- Transformed vector geometries to EPSG:4326.
- Converted geometries to 2D for map visualization.
- Implemented bounding box filtering.
- Added configurable response feature limits.
- Preserved missing attribute values as JSON null.
- Implemented population raster metadata retrieval.
- Added input validation and HTTP error handling.
- Extended Swagger API documentation.

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| GET | `/layers/{layer_name}/metadata` | Vector layer metadata |
| GET | `/layers/{layer_name}/features` | Spatial features as GeoJSON |
| GET | `/population/metadata` | WorldPop raster metadata |

## Query Parameters

The spatial features endpoint supports:

- `layer_name`: Approved spatial layer name.
- `limit`: Maximum returned feature count.
- `bbox`: Geographic bounding box in EPSG:4326.

The default feature limit is 500.
The maximum feature limit is 5,000.

Layers containing more than 20,000 features
require a bounding box.

## Error Handling

- 404: Unknown spatial layer.
- 422: Invalid request parameters.
- 503: Spatial dataset unavailable.
- 500: Spatial data processing error.

## Manual Validation

The endpoints were tested through Swagger UI
using the shared project datasets.

Observed results:

- Debris metadata: 6,939 features.
- Debris geometry type: MultiPolygon.
- Debris source CRS: EPSG:32636.
- Debris GeoJSON request: 5 returned features
  out of 6,939 matched features.
- Truncation indicator: true.
- Road bounding box request: HTTP 200.
- Unknown layer request: HTTP 404.
- WorldPop raster dimensions: 420 x 450.
- WorldPop CRS: EPSG:4326.
- WorldPop NoData value: -99999.
- WorldPop data type: float32.

## Automated Testing

Added 18 automated test cases covering:

- Metadata retrieval.
- GeoJSON serialization.
- CRS transformation.
- Two-dimensional geometries.
- Bounding box filtering.
- Feature limits and truncation.
- Missing and zero attribute values.
- Empty spatial results.
- Invalid request parameters.
- Unknown and unavailable layers.
- Population metadata.
- Missing datasets.

Synthetic data and mocked data access functions
allow the tests to run without restricted datasets.

## Test Results

Environment: Windows, Python 3.12.0.

Commands:

```sh
python -m pytest tests/test_backend_spatial.py -v
python -m pytest -q
```

Results:

- Spatial API tests: 18 passed.
- Full test suite: 196 passed.
- 1 skipped test.
- 1 dependency warning.
- No failed tests or execution errors.

## Files Created or Modified

- `src/rubbleloop/backend/main.py`
- `src/rubbleloop/backend/schemas.py`
- `tests/test_backend_spatial.py`
- `documentation/backend_api.md`
- `tasks/README.md`
- `tasks/phase_03_mcp_llm_backend/BE-002-spatial-data-apis.md`

## Limitations

- Feature limits restrict response size but do not
  necessarily restrict the number of features read.
- Large spatial layers require bounding box filtering.
- Returned features are not clipped to the bounding box.
- Full-layer pagination is not yet implemented.
- Truncated responses must not be treated as complete
  datasets or used to calculate regional statistics.
- Population metadata does not include population
  exposure calculations.
- Restricted spatial datasets remain local.

## Next Steps

BE-003 — Geographic Filters & Area Selection APIs.
