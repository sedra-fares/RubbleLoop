# RubbleLoop Backend API

## Overview

The backend uses FastAPI to connect the presentation
layer with the shared spatial data access layer,
spatial analysis engine, and AI assistant.

The backend does not implement independent spatial
analysis algorithms or LLM orchestration.

## Running the API

From the repository root, activate the virtual
environment and run:

```sh
python -m uvicorn rubbleloop.backend.main:app --reload
```

Base URL: http://127.0.0.1:8000

Swagger UI: http://127.0.0.1:8000/docs

OpenAPI schema: http://127.0.0.1:8000/openapi.json

## Available Endpoints

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/` | API information |
| GET | `/health` | Health check |
| GET | `/layers` | Layer availability |
| GET | `/layers/{layer_name}/metadata` | Vector metadata |
| GET | `/layers/{layer_name}/features` | GeoJSON features |
| GET | `/population/metadata` | Raster metadata |

## Coordinate Reference Systems

Source datasets may use different coordinate
reference systems.

Vector metadata preserves the native dataset CRS.

GeoJSON feature responses use EPSG:4326 with
longitude-latitude coordinate order.

Bounding box parameters are provided in EPSG:4326
and transformed into the source layer CRS before
data retrieval.

## Feature Retrieval

Query parameters:

- `limit`: Integer between 1 and 5,000.
- Default limit: 500.
- `bbox`: west,south,east,north.

Layers with more than 20,000 features require a
bounding box.

Feature responses contain:

- `type`
- `features`
- `layer_name`
- `feature_count`
- `matched_count`
- `truncated`

The frontend must check the truncation indicator
before presenting results as complete.

Bounding box filtering selects features without
clipping their geometries.

The response limit does not guarantee a corresponding
limit on source data reads. Pagination and additional
performance improvements remain future work.

## Missing Values

Missing vector attribute values are serialized as null.

Missing debris estimates must not be interpreted
as zero debris.

Raster metadata includes the source NoData value.

## HTTP Status Codes

| Code | Meaning |
| --- | --- |
| 200 | Successful request |
| 404 | Unknown layer |
| 422 | Invalid parameters |
| 500 | Internal processing error |
| 503 | Required dataset unavailable |

## Testing

Run the backend tests using:

```sh
python -m pytest tests/test_backend.py tests/test_backend_spatial.py -v
```

Run the complete project test suite using:

```sh
python -m pytest -q
```

## Data Safety

The API uses the approved local processed datasets.

Restricted spatial datasets, credentials, API keys,
and virtual environments must not be committed.

The system supports reconstruction planning and
decision-making. It does not certify safe debris removal.

## Future Integration

- Geographic area selection.
- Governorate, locality, and neighborhood filters.
- Spatial statistics.
- Hotspot and priority analysis results.
- MCP and LLM assistant integration.
- Streamlit frontend integration.
