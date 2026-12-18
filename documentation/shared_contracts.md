# RubbleLoop — Shared GeoAI Contracts

**Task:** INT-001 — Shared Contracts and Mock Fixtures  
**Status:** Proposed — pending team review

## 1. Purpose

Define the communication contracts required for the new RubbleLoop GeoAI workspace, where the AI assistant, interactive map, spatial layers and analysis results work together.

The existing spatial analysis, MCP, LLM and backend implementations will be reused.

## 2. Existing Contracts

The following existing components remain the foundation of the system:

- Spatial analysis outputs for calculations and statistics.
- MCP schemas for structured tool results.
- AssistantResponse for conversational responses.
- Backend APIs for geographic data, GeoJSON and analysis results.
- Frontend API client for backend communication.

## 3. Proposed Assistant Response Extension

Extend the existing assistant response with an optional `visualization` object.

| Field | Purpose |
|---|---|
| areas | Selected geographic areas |
| layers | Spatial layers to display |
| metrics | Numerical analysis results and units |
| charts | Structured chart data |
| map_action | Map navigation and highlighting |
| limitations | Data and analysis limitations |

Visualization information must be derived from validated tool results and existing spatial data, not generated independently by the LLM.

Ordinary conversational responses do not require visualization.

## 4. Shared Conventions

- Map geometries use EPSG:4326.
- GeoJSON coordinates follow longitude-latitude order.
- Debris quantities use metric tonnes.
- Distances use metres.
- Priority scores range from 0 to 100.
- Missing values are represented as null, not zero.
- Existing geographic and spatial identifiers are preserved.

## 5. Feature Identifiers

| Feature | Identifier |
|---|---|
| Governorate | governorate_code |
| Locality | locality_code |
| Neighborhood | neighborhood_code |
| Residential area | osm_id |
| UNOSAT damage feature | OBJECTID |
| Source spatial feature | source_fid |
| Debris cluster | cluster_id |

Cluster identifiers depend on analysis parameters and are not permanent geographic identifiers.

The debris-cell identifier mapping between analysis results and GeoJSON requires confirmation.

## 6. Error Handling

The frontend must support:

- Successful responses with or without visualization.
- Questions requiring clarification.
- Empty analysis results.
- Missing or unavailable datasets.
- Truncated feature results.
- API and assistant errors.

Existing HTTP status codes and assistant error contracts remain unchanged.

## 7. Mock Fixtures

Synthetic JSON responses will support independent frontend development.

The fixtures will cover debris analysis, hotspots, reconstruction priority, geographic comparisons, ordinary conversation, clarification, empty results and errors.

Mock values must not be presented as real analysis results.

## 8. Integration Responsibilities

- Spatial Analysis: provide reliable calculations and feature identifiers.
- MCP and LLM: expose validated results and conversational explanations.
- Backend API: provide structured responses and spatial data.
- Frontend: render conversations, maps, layers, metrics and charts.

## 9. Pending Decisions

- Confirm the visualization response structure with the team.
- Confirm feature identifier mappings.
- Decide when to return geometry directly and when to retrieve it through existing APIs.
- Confirm which analysis scenarios are supported by the live system.

## 10. Scope

INT-001 defines shared contracts and mock fixtures. Implementation of live visualization integration and frontend redesign belongs to subsequent tasks.