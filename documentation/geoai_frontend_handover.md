# GeoAI frontend integration handover

19 December 2026 · Upstream baseline `b3411e2b6ce13a9cf1aac499f51bc2d8c1d38fbc`

This handover describes the merged upstream implementation and the remaining frontend and system integration work. Examples in `tests/fixtures` are synthetic and must never be presented as Gaza data. The production models, routes and configured datasets are authoritative. Earlier frontend reviews based on local MCP edits or earlier main revisions must be revalidated against this baseline.

## Architecture and responsibility

The flow is **Frontend → FastAPI → LLM assistant → MCP subprocess → spatial analysis → processed data**. The assistant returns grounded text, validation, references, metrics and optional display profiles. The backend adds workspace delivery instructions. The client separately requests supported geometries. It does not execute the spatial analysis or infer features from prose. Manual exploration and analysis endpoints do not require a provider question.

Aya owns spatial analyses and outputs, Omar owns backend API delivery, Lana owns MCP and LLM integration, and Sidra owns frontend integration. SP-EXT-005/007/008, BE-006–014, MCP-008/009 and LLM-010 have merged upstream. Their merger does not certify frontend behavior or final system acceptance.

## Setup and data

Use Python 3.12 and the pinned `requirements.txt`. From this checkout's root:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e .
python -m pip check
```

Copy `.env.example` to `.env` and configure `LLM_PROVIDER`, `GEMINI_MODEL` and `GEMINI_API_KEY` locally. Never commit the key. The assistant starts the MCP server as a stdio subprocess using the active Python interpreter. A separate MCP server process is not required for the assistant. For standalone tool inspection, use `python -m rubbleloop.mcp_server.server`; it is a stdio protocol server, not an HTTP server.

Run the services in separate terminals from the same checkout:

```sh
python -m uvicorn rubbleloop.backend.main:app --reload
python -m streamlit run frontend/app.py
```

The default API is `http://127.0.0.1:8000`, with interactive API documentation at `/docs`. The frontend defaults to that API. Set `RUBBLELOOP_API_URL` before starting Streamlit if the API uses another address. Assistant health checks local initialization. A live question also requires a reachable provider and quota. Deterministic tests use synthetic providers and do not need a Gemini call.

The processed vector package is `data/processed/rubble_loop.gpkg`. It contains the Gaza boundary, UNEP debris, UNOSAT building and road assessments, OSM buildings and roads, residential zones and separate point and polygon facility layers. Population analyses require `data/processed/worldpop_gaza_2025.tif`. Geographic filters and comparisons need `data/outputs/supplementary/gaza_localities.gpkg`, `gaza_neighborhoods.gpkg`, `pcbs_population_by_locality.csv` and, for relationship-dependent analyses, `neighborhood_locality_intersections.csv`. These local datasets are distributed separately and are ignored by Git. Check `config/` and [the data pipeline guide](data_pipeline.md) for exact input and generation requirements.

Residential population **feature delivery** requires the exported GeoJSON generated from the same current residential package and WorldPop raster:

```sh
python -m rubbleloop.analysis.export_population_exposure
```

Run this from the repository root after the inputs are in place and regenerate it when either input changes. It writes the ignored `data/processed/residential_population_exposure.geojson`. The population GeoJSON route and corresponding workspace selector return 503 if this export is missing. The export is separate from the JSON population analysis. Estimates are for mapped residential zones and do not establish Gaza-wide population.

## API endpoints

| Purpose | Method and endpoint |
| --- | --- |
| Assistant and session | `GET /assistant/health`, `POST /assistant/ask`, `POST /assistant/sessions/{session_id}/reset`, `DELETE /assistant/sessions/{session_id}` |
| Geographic selection | `GET /areas/governorates`, `/areas/localities`, `/areas/neighborhoods`, `/areas/geometry`, `/areas/population` |
| Manual exploration | `GET /layers`, `/layers/{layer_name}/metadata`, `/layers/{layer_name}/features` |
| Exact referenced features | `POST /workspace/features` |
| Overview and attribution | `GET /workspace/overview`, `GET /workspace/sources` |
| Analysis and GeoJSON | `/analysis/debris`, `/analysis/building-damage`, `/analysis/hotspots`, `/analysis/residential-exposure`, `/analysis/population-exposure`, `/analysis/priority` and the `/analysis/{buildings,roads,debris,hotspots,population-exposure,population-near-debris,priority}/geojson` GET routes |

The precise query fields, limits, supported selectors and error codes are in [the backend API guide](backend_api.md#phase-5-ai-spatial-workspace-api-be-006be-014) and `/docs`. The area population route supplies PCBS locality projections. The WorldPop raster metadata endpoint is `/population/metadata`. Neither is a Gaza-wide WorldPop estimate.

## Assistant-to-map workflow

1. Submit `{question, session_id?}` to `/assistant/ask`. Store the returned session ID for subsequent turns and keep the transcript in the frontend. Handle the structured error and HTTP status. Session storage is in memory on the backend and can expire or disappear after restart.
2. Display the answer, warnings and clarification state. Respect `validation`, `analysis_coverage` and each analysis status. Coverage concerns identified requirements and does not guarantee complete fulfillment of every possible interpretation. A successful ordinary conversation or unresolved clarification may have no workspace result.
3. Prefer individual `analyses` for per-analysis scope, metrics and limitations. `workspace.groups[].analysis_id` links to an available analysis. A null ID links to aggregate `visualization`. Display groups independently rather than summing unrelated metrics.
4. Each delivery instruction has a `reference_index` into its own group's `areas` or `layers`. A ready area instruction selects the area type and code for `GET /areas/geometry`. A ready layer instruction selects the complete reference for `POST /workspace/features`. Display an unsupported instruction's reason. A ready instruction confirms a supported contract, not that a dataset or feature is present.
5. In the same group's `map_profiles`, associate a `returned_features` profile using its `layer_index`, not its position in the profiles list. A `referenced_areas` profile applies to each area. Profiles provide display hints such as geometry families, units and source properties. Their `truncated` field concerns the tool's selected result, independent of API page truncation. A profile may be absent. Do not send display-only profile fields as retrieval arguments.
6. For feature requests send the referenced `layer_name`, `id_field`, `feature_ids` and any supplied `eps`, `min_samples` and `distance_m`, plus optional `limit` and `offset`. Keep the selection and parameters identical on every page. DBSCAN cluster IDs depend on dataset, epsilon and minimum samples. Population buffer IDs depend on distance. Do not substitute defaults. The backend-only road proximity selector also requires its original distance.
7. Render returned GeoJSON in EPSG:4326, longitude then latitude. Use actual returned geometry types and attributes. Inspect `feature_count`, `matched_count`, `truncated`, `next_offset` and `missing_feature_ids`. Collect successive pages until `next_offset` is null. A page's `{west,south,east,north}` bounds cover that page only. Combine page bounds as needed for a complete displayed selection. Area profile `area_bbox` refers to the matching area geometry. Missing bounds are valid.
8. Show metrics, units, limitations and missing data. Preserve null separately from zero. Use delivery `source_ids` to look up assessment or model dates, source URLs, methods, units and limitations in `/workspace/sources`. Attribution alone does not independently verify every statement. A map built from a boundary and contextual layers must be labeled as context when exact analysis features are absent.

References permit up to 5,000 distinct IDs and feature pages up to 500. They are case-sensitive. Native `fid`, canonical `feature_id`, `OBJECTID` and `osm_id` are valid only for registered layer/field combinations. Facility source FIDs alone can be ambiguous. See the [selector matrix](backend_api.md#exact-geometry-selection). Each page assumes unchanged source data. Some derived requests can reload or recompute a full existing analysis. There is no dataset snapshot handle.

## Known limitations and integration decisions

- Exact feature geometry is supported for registered selectors. A summary does not imply feature-level relationships, a passability determination, a site-suitability result or an exact feature list. Road summaries do not currently expose segment-level references through MCP-008. Preserve the producer's limitations.
- An unavailable dataset, failed analysis, unsupported instruction, missing identifier and an empty successful match are distinct states. Do not replace missing values with zero. A 404 identifies an unknown layer or session as appropriate, 422 an invalid selector or parameter, 503 an unavailable dataset or service, and 500 a processing or ambiguous-ID failure. Assistant error codes retain their own HTTP mapping.
- Raw nearby facility features and cluster footprints do not encode facility-to-cluster relationship geometries. Point and polygon facility representations are separate datasets and should not be counted as a unique combined total without supporting methodology.
- Current spatial outputs and area boundaries depend on the configured processed and supplementary files. The population export is derived and must match its input snapshot. WGS84 is used for delivered geometry, while existing projected analyses use metric CRS where appropriate.
- A provider can return an ordinary answer, clarification, partial analysis, or fail independently of spatial endpoint availability. Use deterministic API tests for routine checks. Paid live provider calls are appropriate only when explicitly required to verify live behavior.
- Frontend map rendering and deployment are not claimed by this cleanup. The existing uncommitted frontend is a separate development branch and must be integrated and tested against these newer contracts by Sidra.

## Acceptance checklist

- [ ] Configure the local environment and approved data. Confirm API health, dataset availability, assistant readiness and source metadata without exposing credentials.
- [ ] Send Arabic and English questions and follow-ups in one session. Verify clarification, current geographic scope, errors and resetting the session.
- [ ] For each available analysis, match the displayed metrics, unit, source and limitation to that exact analysis. Handle partial and unavailable results independently.
- [ ] Resolve all ready area and layer instructions by index. Associate profiles by `layer_index`, preserve analysis parameters and do not send profile fields to retrieval.
- [ ] Verify feature IDs, WGS84 geometry, page bounds, all pages and missing IDs. Show a clear partial or unavailable state when results cannot be delivered.
- [ ] Test two analysis groups, multiple areas, zero and null metrics, parameter-dependent clusters and population buffers. Confirm the map and statistics describe the same group.
- [ ] Verify manual boundary and layer exploration without invoking the assistant. Check source and method disclosure, browser navigation, session state and responsive behavior.
- [ ] Run deterministic integration and regression tests. Make a live provider request only when needed for final integration and record its scope and limitations.

## Audit evidence and verification

The upstream `tests/test_llm_integration.py` exercises bilingual routing, clarification, distinct parameter sets and the stdio-to-workspace route when datasets are available. `tests/test_mcp_visualization.py` covers profile associations, invalid hints, null and zero, and reference remapping. `tests/test_backend_workspace.py` covers exact ID selection, pagination, missing IDs, unsupported references, error states, WGS84 page bounds, multiple analyses and the synthetic workspace fixtures. The additional `tests/test_integration_handover_fixtures.py` validates the separate GeoAI examples against the production assistant schema and delivery builder.

The clean upstream baseline in the isolated macOS checkout passed 2,289 tests, skipped 7 and emitted one joblib physical-core warning. The post-cleanup suite passed 2,292 tests, skipped the same 7 for missing local processed and supplementary data, and emitted the same warning. The increase is the three fixture validation tests. No tests were deselected. The focused MCP, LLM, backend workspace and frontend run passed 352 tests and skipped one dataset-dependent integration test. The separately reported Windows run used a different platform and exclusions. No claim of live production-data or frontend browser verification follows from these synthetic tests.

### Contract audit findings

- `shared_contracts.md` and `workspace_api_contract.md` described the merged workspace as proposed and listed hypothetical chart fields. They now describe the implemented response, group and profile fields. The backend guide and historical MCP and LLM sections now point readers to the current implementation.
- The earlier `geoai_responses.json` contained bare layer strings, presentation actions and partial response objects. It now uses fictional complete responses with typed references, supported delivery instructions, map profiles and distinct null and zero values. Existing `backend_workspace_responses.json` remains unchanged and continues to be validated by its existing test.
- `AssistantService` preserves profiles in per-analysis results and remaps aggregate `layer_index` values after deduplication. The backend builder maps each available analysis or the aggregate to indexed instructions. Registered selectors and parameter requirements live in `workspace_delivery.py`. `/workspace/features` validates and pages actual geometries through `workspace_schemas.py` and `workspace.py`.
- Existing tests cover projected analysis measurements, WGS84 serialization, exact IDs, zero and null, missing data, pagination, map profile association, partial analysis and error behavior. The end-to-end stdio test was skipped because the isolated checkout has no processed datasets. The remaining checks use synthetic data or mocked producers and do not establish live provider or real-data behavior.
- No production defect was reproduced during this cleanup. Unverified real-data paths and live-provider behavior remain integration checks, rather than confirmed production defects.
