# Phase 5 — workspace API contract (BE-006)

Status: proposed backend contract for INT-001 team review. This supplements
[shared_contracts.md](shared_contracts.md); it does not supersede the MCP or LLM
models. No mock value is a real Gaza statistic.

## Assistant response

`POST /assistant/ask` keeps every existing `AssistantResponse` field, status
code, session and validation rule. In the current main snapshot, the existing
LLM response already carries:

- `visualization`: null or `{areas, layers, metrics, limitations}`.
- `analyses`: a list of individual analysis objects (analysis_id, tool_name,
  status, areas, metrics, layers, limitations).
- `analysis_coverage`: completeness/partial/unavailable information, when known.

An area is `{area_type, area_code, name}`. A layer reference is
`{layer_name, id_field, feature_ids: [string, ...]}`, with optional analysis fields `eps`, `min_samples` and `distance_m`.
A metric is `{label, value, unit}`; unknown numbers are null.

A new optional `workspace` object provides **delivery instructions only**:
`{schema_version: "1.0", groups: [...]}`. Each group has `analysis_id` (null
for the aggregate visualization, otherwise the matching analyses entry),
`areas` and `layers` lists of delivery instructions, and `map_action`
(`focus_results` or `none`). Each instruction has an integer `reference_index`
pointing to the corresponding area or layer in the original group, a
`status` (ready or unsupported), an endpoint and HTTP method when ready,
and a reason when unsupported. `source_ids` lists documented dataset IDs.
The frontend reads metrics and limitations from the original group; it may
build charts from those metrics without guessing categories or relationships.
The API does not duplicate large feature IDs or geometry in the chat response.
For individual analyses, show each group separately; prefer them over the
aggregate visualization for display, never add their metrics together.

A successful ordinary conversation or clarification has workspace null.
A partial result may have only some analyses or usable delivery instructions.
An unsupported instruction does not invalidate a grounded text answer.
Ready geometry delivery supports registered raw references, residential
priority, precomputed residential population, DBSCAN hotspots and population
buffers. See `backend_api.md` for source and parameter requirements.
A ready instruction means the reference is supported, not that the dataset
has already been loaded or that a match is guaranteed.

## Geometry requests

- Area instruction: GET `/areas/geometry?area_type=...&area_code=...`.
- Layer instruction: POST `/workspace/features` with the referenced
  `layer_name`, `id_field`, `feature_ids`, all provided analysis fields and optional `limit` and
  `offset`. Only registered layer/identifier combinations are accepted.
- GET `/layers/{layer_name}/features` remains the manual geographic/bbox
  exploration API, with its existing pagination and limits.
- Existing `/analysis/*` and `/analysis/*/geojson` routes remain available
  for manual analysis, with explicitly selected parameters. Do not substitute
  defaults for an assistant's parameter-dependent cluster or buffer ID.

A feature response is a GeoJSON FeatureCollection in EPSG:4326 with
longitude-latitude coordinates; metadata includes feature_count, matched_count,
truncated, offset, next_offset, missing_feature_ids, and bounds for the returned
page (object with west, south, east, north; null if no usable geometry). Empty matches are a successful empty page;
unknown layers, invalid reference fields, and missing datasets are distinct
errors. A source FID is tied to the current processed GeoPackage.
Area boundaries use existing exact area codes, not name guessing.

For references from the current MCP schemas, parameter-free raw feature
delivery can be supported immediately. Derived layers with parameters
(e.g. DBSCAN cluster IDs and road proximity buffers) require explicitly
preserved analysis parameters or a stable result handle before automatic
delivery. Do not invent that context or return unrelated geometries.

## Overview and sources

GET `/workspace/overview` returns compact metrics from the configured data
and existing analyses (not hard-coded historical counts). Each group has
availability status and source IDs; missing datasets do not become zero.
GET `/workspace/sources` returns the source registry, with assessment/model
dates, methods, units and limitations from repository documentation.

## Error and performance conventions

Existing assistant status codes remain unchanged. Invalid request fields or
unsupported ID combinations return 422, an unknown layer 404, unavailable
data 503, processing failures 500. Never report fabricated data.
Geometry retrieval is separate and bounded per request. The frontend must
check missing IDs, pagination, and error responses before claiming it has
shown the entire analysis. No arbitrary paths or URLs from assistant text.

## Team confirmation needed

Sidra: consume the existing structured layer references, workspace delivery
instructions and overview endpoint; align the old synthetic fixtures.
Aya: confirm derived-layer ID fields, scope and parameter/result handles;
supply correctly attributed spatial outputs.
Lana: preserve structured metadata from actual MCP execution, including
per-analysis scope and exact parameters/IDs for derived results.
Existing `tests/fixtures/geoai_responses.json` is illustrative and currently
uses layer strings; do not treat it as a validated production AssistantResponse.
