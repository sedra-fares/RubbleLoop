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
| GET | `/analysis/debris` | Debris distribution statistics |
| GET | `/analysis/building-damage` | Building damage statistics |
| GET | `/analysis/hotspots` | DBSCAN debris clustering |
| GET | `/analysis/residential-exposure` | Residential damage exposure |
| GET | `/analysis/population-exposure` | WorldPop population exposure |
| GET | `/analysis/priority` | Multi-criteria priority ranking |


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
- `offset`: Nonnegative number of matching features to skip (default 0).
  Pages are ordered by native feature ID after filtering.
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

`truncated` indicates whether further matching features remain after
`offset + limit`. `matched_count` is the count before pagination.
The response limit does not guarantee a corresponding limit on
source data reads. Pages assume an unchanged dataset during retrieval.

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


## Spatial Analysis APIs

The backend exposes existing spatial analysis functions
through dedicated read-only API endpoints.

Spatial analysis algorithms remain in the analysis layer.
The backend is responsible for execution, parameter
validation, serialization, and error handling.

### Debris Statistics

GET /analysis/debris

Returns descriptive debris statistics, including known
and missing cells, estimated debris quantities,
central tendency, and percentiles.

### Building Damage Statistics

GET /analysis/building-damage

Returns damage class distributions and administrative
area breakdowns from the UNOSAT building damage dataset.

### Debris Hotspots

GET /analysis/hotspots

Uses the existing DBSCAN spatial clustering implementation.

Parameters:

- `eps`: Positive finite distance in projected CRS units.
- Default eps: 250.
- `min_samples`: Positive integer.
- Default min_samples: 5.

Returns cluster statistics, noise counts, and source
feature assignments.

Noise features use cluster ID -1.

Cluster assignments can be matched with the source
debris feature identifiers.

### Residential Exposure

GET /analysis/residential-exposure

Returns residential-area exposure statistics based on
mapped UNOSAT damage sites.

### Population Exposure

GET /analysis/population-exposure

Returns WorldPop zonal population estimates using
pixel-center inclusion and an all-touched sensitivity
comparison.

These estimates must not be interpreted as verified
current population counts.

### Priority Ranking

GET /analysis/priority

Returns residential-area priority scores and ranks.

The existing scoring model uses:

- Building damage: 40%.
- Debris: 30%.
- Population exposure: 20%.
- Critical facilities proximity: 10%.

Scores range from 0 to 100 and represent relative
priority within the analyzed dataset.

Residential analysis records can be associated with
map geometries using `osm_id`.

### Analysis Response Handling

- Analysis output fields are preserved.
- NumPy scalar values are converted to JSON-compatible values.
- CRS objects are converted to strings.
- Missing and non-finite values are serialized as null.
- Missing datasets return HTTP 503.
- Processing failures return HTTP 500.
- Invalid hotspot parameters return HTTP 422.

### Analysis Limitations

Analysis endpoints currently operate on the configured
datasets as a whole.

Geographic feature filters do not automatically
recalculate area-specific analysis statistics.

Analysis results contain statistics and identifiers.
Map geometry is retrieved through existing spatial APIs.

Results are calculated on demand. Caching and additional
performance optimization remain future work.

DBSCAN clusters and priority scores support exploratory
analysis and reconstruction planning. They do not
certify operational safety.

### Analysis API Testing

Run:

    python -m pytest tests/test_backend_analysis.py -v

The API tests use mocked analysis functions and do not
require restricted datasets.

## Integration Status

- MCP and LLM assistant integration is implemented (BE-005).
- The six Streamlit modules are implemented (FE-001 through FE-006).
- Further analysis-result caching and performance optimization remain possible.
- See the [integration checklist](frontend.md#integration-validation-fe-007) for local validation.


## AI Assistant API

The backend integrates the public LLM assistant service
implemented in LLM-004.

The assistant uses Gemini and the existing MCP tools to
answer natural-language questions about spatial datasets
and reconstruction analysis.

### Configuration

Create a local `.env` file using `.env.example`.

Configure `LLM_PROVIDER`, `GEMINI_MODEL`, and
`GEMINI_API_KEY`.

Never commit real API credentials.

### Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/assistant/health` | Local initialization status |
| POST | `/assistant/ask` | Submit an assistant question |
| POST | `/assistant/sessions/{session_id}/reset` | Reset conversation history |
| DELETE | `/assistant/sessions/{session_id}` | Delete conversation session |

### Request Example

```json
{
  "question": "How much debris is in Jabalia?"
}
```

For follow-up questions, include the session identifier
returned by the previous successful request.

### Error Handling

The API preserves the structured AssistantResponse contract
and maps assistant errors to appropriate HTTP status codes.

| Error | HTTP status |
|---|---|
| Invalid question | 422 |
| Invalid session | 404 |
| Session limit | 503 |
| Rate limit | 429 |
| Timeout | 504 |
| Service unavailable | 503 |
| Processing limit | 422 |
| Configuration error | 503 |
| Internal error | 500 |

### Architecture

Frontend -> FastAPI -> AssistantService -> Gemini and MCP
-> Spatial Analysis -> Processed Data

One assistant service is reused per backend process.

Conversation sessions are stored in memory.

### Limitations

- Assistant health reports local initialization only.
- Gemini connectivity and quota availability are external.
- Conversations are lost when the backend restarts.
- Session authentication and ownership are not implemented.
- The current integration is intended for local development.
- AI answers support exploratory decision-making and do not
  certify operational safety or current field conditions.

### Testing

```powershell
python -m pytest tests/test_backend_assistant.py -v
```

Automated backend assistant tests use simulated responses
without consuming Gemini API quota.

## Phase 5 AI Spatial Workspace API (BE-006–BE-014)

See [workspace API contract](workspace_api_contract.md) for the additive
contract and integration responsibilities. Existing
endpoints and assistant request/session semantics remain available.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/assistant/ask` | Existing response plus optional workspace delivery instructions |
| POST | `/workspace/features` | Resolve exact approved source or derived feature IDs |
| GET | `/workspace/overview` | Current compact overview metrics with per-section status |
| GET | `/workspace/sources` | Source editions, methodology, units and limitations |
| GET | `/areas/geometry` | Exact governorate, locality or neighborhood boundary |
| GET | `/layers/{layer_name}/features` | Existing manual geographic/bounding-box exploration |

### Rendering the assistant result

1. Check the HTTP status, `success`, validation and coverage information.
2. If `workspace` is null, do not invent a map result. Otherwise iterate
   over its groups. A null analysis_id refers to `visualization`; a non-null
   analysis_id refers to the matching available object in `analyses`.
3. Render that object's existing metrics/limitations. For each instruction,
   look up its `reference_index` in the corresponding `areas` or `layers`
   array. Only call registered ready instructions. Show unsupported reasons.
4. Request boundaries with the referenced area_type/area_code and exact
   features with the referenced layer_name/id_field/feature_ids.
5. Respect pagination and missing IDs; fit the map to the geometries actually
   returned. For several groups keep the statistics and map results separate.
6. Use source_ids to look up metadata from /workspace/sources. Source
   associations are documented input datasets, not a guarantee that every
   natural-language claim is independently verified.

Synthetic examples in `tests/fixtures/backend_workspace_responses.json`
are complete validated HTTP response shapes. They must not be shown as true
dataset values. The GeoAI fixture collection is also validated against the current response and delivery models. Both collections use synthetic values.

### Exact geometry selection

Example using a **synthetic** native FID:

```json
{
  "layer_name": "unep_debris_gaza",
  "id_field": "fid",
  "feature_ids": ["11", "21"],
  "limit": 500,
  "offset": 0
}
```

IDs are case-sensitive strings; the API matches them exactly. A request may
include at most 5,000 distinct IDs and return at most 500 features per page.
Response contains `type`, `layer_name`, `crs`, `features`, `feature_count`,
`matched_count`, `truncated`, `offset`, `next_offset`,
`missing_feature_ids`, `bounds` and `source_ids`.
Bounds are `{west,south,east,north}` in EPSG:4326, or null; the bounds
describe only the returned page. A point may have equal west/east or
south/north. Continue with next_offset until null. Send the same ID
selection and parameters for every page.

Supported raw ID fields include native processed GeoPackage `fid`,
`feature_id` (the canonical Feature.id from the shared serializer), exact
`OBJECTID`, `osm_id`, and `adm1_pcode` for appropriate source layers.
`source_id` for debris is its native FID; `source_fid` is also accepted
for ordinary raw layers where it unambiguously means the native FID. For
facility layers use `fid` or the canonical composite `feature_id`:
the original source_fid attribute alone is ambiguous.

Derived selectors:

| Layer name | ID field | Required parameters |
|---|---|---|
| residential_priority | osm_id | none (existing fixed global scoring) |
| residential_population_exposure | osm_id | none (existing precomputed export) |
| debris_hotspots | cluster_id | eps and min_samples |
| debris_clusters | source_fid (native FID) | eps and min_samples |
| road_damage_proximity | OBJECTID | distance_m |
| population_near_debris_exposure | feature_id | distance_m |

The final row uses the canonical composite ID emitted by the existing
population-near-debris GeoJSON producer. For derived selectors, the
parameters must match the original analysis; the API cannot prove that a
manual client supplied the original parameters. MCP-008 carries the original
`eps` and `min_samples` for hotspot references or `distance_m` for population
buffers. Forward these fields unchanged on every page. Missing required
parameters remain unsupported. There is no dataset snapshot handle.

Unknown layers return 404, invalid identifiers/parameters 422, missing
datasets 503, and processing or ambiguous source identifiers 500. An empty
selection of matches is HTTP 200 with zero feature_count; unmatched IDs
remain explicit. A valid DBSCAN result with no clusters returns empty
hotspot GeoJSON. These rules do not change assistant error status mapping.

### Performance / operational limits

The assistant API returns compact instructions, not geometry. The raw
reference endpoint scans identifier attributes and loads full geometry only
for requested page FIDs. It does not cache geometry across requests.
Derived endpoints reuse the existing analysis producers, which may still
recalculate or load a full analysis internally; a future result/snapshot
handle would avoid repeated work while preserving analysis identity.
Pages assume unchanged processed datasets. Counts of facility points and
polygons are separate representations, not a unique facility total.
Overview missing sections are explicit; statistics are estimates and
assessments, not live observations. Raw data and Gemini credentials are
not part of the repository.

### Validation

```powershell
python -m pytest tests/test_backend_workspace.py tests/test_backend_assistant.py tests/test_backend_spatial.py tests/test_backend_areas.py tests/test_backend_analysis.py tests/test_spatial_data_access.py -q
```

The workspace tests include synthetic API and GeoPackage fixtures and
do not consume Gemini quota. Live dataset and end-to-end assistant/map
consistency still require INT-002/INT-003 with final teammate changes.
