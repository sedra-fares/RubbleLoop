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
| GET | `/areas/governorates` | Governorate codes and bilingual names |
| GET | `/areas/localities` | Localities filtered by governorate |
| GET | `/areas/neighborhoods` | Neighborhoods filtered by locality |
| GET | `/areas/geometry` | Selected area geometry and bounding box |
| GET | `/areas/population` | PCBS locality population projections |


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


## Geographic Area Selection

The geographic area APIs use the existing supplementary
data access layer.

Supported geographic levels:

- Governorate
- Locality
- Neighborhood

Governorates include their PCBS codes, Arabic and
English names, and locality counts.

Localities can be filtered using `governorate_code`.

Neighborhoods can be filtered using `locality_code`.
These relationships represent spatial intersections,
not official administrative assignments.

### Area Geometry

GET /areas/geometry

Required parameters:

- `area_type`: governorate, locality, or neighborhood.
- `area_code`: Identifier of the selected area.

Returns a GeoJSON Feature in EPSG:4326, including its
geometry and bounding box.

### Geographic Feature Filtering

The spatial features endpoint supports two additional
query parameters:

- `area_type`
- `area_code`

Both parameters must be supplied together.

Example:

GET /layers/unep_debris_gaza/features?area_type=governorate&area_code=2455&limit=100

The API first uses the selected area's bounding box
to retrieve spatial candidates, then applies a spatial
intersection filter using the actual area geometry.

The feature limit is applied after spatial filtering.

Bounding box filtering and area filtering cannot be
combined in the same request.

Features are selected by intersection and are not
clipped to the selected geographic boundary.

### Locality Population

GET /areas/population

Parameters:

- `locality_code`: Required PCBS locality identifier.
- `year`: Integer between 2017 and 2026.
- Default year: 2025.

Population values are historical pre-2023 PCBS
projections, not observed post-war population figures.

Population values must not be presented as verified
current population estimates.

### Geographic API Error Handling

- 404: Unknown geographic area or unavailable record.
- 422: Invalid or incompatible request parameters.
- 500: Geographic data processing error.
- 503: Required supplementary dataset unavailable.

### Geographic API Testing

Run:

```sh
python -m pytest tests/test_backend_areas.py -v
```

The tests use synthetic data and mocked data access
functions to avoid requiring restricted datasets.

## Future Integration

- Spatial statistics.
- Hotspot and priority analysis results.
- MCP and LLM assistant integration.
- Streamlit frontend integration.
