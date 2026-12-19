
# RubbleLoop MCP Tools Documentation

> Historical task sections describe their original implementation milestones. For the current merged contracts and outstanding integration work, see the [frontend integration handover](geoai_frontend_handover.md) and the later MCP-008, MCP-009 and LLM-010 sections.

## 1. Overview

The RubbleLoop MCP server exposes existing spatial
analysis functions through the Model Context Protocol.

These tools allow an LLM to request spatial statistics
and analysis results without implementing GIS
calculations independently.

## 2. Server Configuration

- Server name: RubbleLoop
- MCP SDK: 2.3.0
- Transport: stdio
- Server module: rubbleloop.mcp_server.server
- Tool implementation: rubbleloop.mcp_server.analysis_tools

Start the server using:

    python -m rubbleloop.mcp_server.server

## 3. Available Tools

### 3.1 health_check

Purpose:
Verify MCP server availability.

Inputs:
None.

Outputs:
- status
- service

### 3.2 get_debris_statistics

Purpose:
Retrieve Gaza-wide estimated debris statistics.

Inputs:
None.

Outputs:
- Total debris cells
- Known and missing debris cells
- Total known debris quantity
- Mean, median and standard deviation
- Minimum and maximum quantities
- Percentiles

Source: UNEP July 2025.
Unit: Metric tonnes.

Limitations:
- Does not provide locality-specific statistics.
- Unknown quantities are not equivalent to zero.

### 3.3 get_debris_by_area

Purpose:
Retrieve estimated debris quantities by locality
or neighborhood.

Inputs:
- area_type: locality or neighborhood (required)
- area_code: string (optional)
- limit: integer, default 10, range 1-193

Outputs:
- Geographic identifiers and names
- Estimated debris quantities
- Ranked geographic results
- Source, method, unit and limitations

Example arguments:

    {
        "area_type": "locality",
        "area_code": "24552790"
    }

Source: UNEP July 2025 and supplementary boundaries.
Unit: Metric tonnes.

Limitations:
- Uses proportional spatial intersection.
- Assumes uniform debris distribution within cells.
- Unknown debris quantities are excluded.
- Zero estimates do not confirm absence of debris.

### 3.4 get_building_damage

Purpose:
Retrieve recorded building damage distributions.

Inputs:
- group_by: damage_class, governorate or municipality
  (default: damage_class)
- area_name: string (optional)

area_name requires governorate or municipality grouping.

Outputs:
- Building assessment feature counts
- Damage distributions
- Selected geographic results
- Gaza-wide recorded feature count

Source: UNOSAT.

Limitations:
Counts represent recorded assessment features,
not necessarily all existing buildings.

### 3.5 get_debris_clusters

Purpose:
Retrieve spatial debris clusters ranked by
total known debris quantities.

Inputs:
- eps: float, default 250.0, positive and finite
- min_samples: integer, default 5, minimum 1
- limit: integer, default 10, range 1-100

Outputs:
- Clustering algorithm and parameters
- Cluster count
- Noise cell count
- Ranked cluster statistics
- Known and missing debris cell counts
- Total known debris per cluster

Method: DBSCAN.
Source: UNEP July 2025.

Limitations:
- Clustering is based on cell centroid proximity.
- Clustering is not weighted by debris quantity.
- Cells with unknown quantities participate.
- Noise cells are excluded from ranked clusters.

### 3.6 find_nearby_features

Purpose:
Identify spatial features near cells containing
positive known debris quantities.

Inputs:
- target_layer: string (required)
- distance_m: float, default 500.0, positive and finite
- limit: integer, default 20, range 1-100

Supported target layers:

- critical_facility_points_gaza
- critical_facility_polygons_gaza
- unosat_roads_gaza
- unosat_buildings_gaza
- residential_areas_gaza

Outputs:
- Source and target layers
- Proximity distance
- Total target features
- Matched feature count
- Returned feature attributes

Limitations:
- Only positive known debris cells are considered.
- Returned records are not ranked by distance.
- Geometry is excluded from returned records.
- Facility records may contain duplicates.
- Proximity does not establish damage or safety.
- Geographic and cluster-specific filtering
  are not currently supported.

### 3.7 get_road_damage

Purpose:
Retrieve road damage statistics and nearby
building assessment counts.

Inputs:
- distance_m: float, default 100.0, positive and finite

Outputs:
- Total road segments
- Total road length
- Nearby building assessment counts
- Statistics grouped by road type
- Statistics grouped by damage code

Source: UNOSAT.
Length unit: Metres.

Limitations:
- Nearby building counts may repeat across roads.
- Road damage codes retain their original values.
- Proximity refers to building assessment features.
- Results do not establish current road passability.

### 3.8 get_residential_exposure

Purpose:
Retrieve building assessment exposure within
mapped residential polygons.

Inputs:
- osm_id: string (optional)
- limit: integer, default 10, range 1-100

Outputs:
- Residential exposure summary
- Residential polygon identifiers
- Residential area attributes
- Recorded building assessment counts
- Ranked residential areas

Sources: UNOSAT and OSM.

Limitations:
- Only mapped residential polygons are analyzed.
- Exposure refers to building assessment features.
- Does not directly measure debris exposure.
- Counts may overlap across residential polygons.

### 3.9 get_population_exposure

Purpose:
Estimate population within mapped residential zones.

Inputs:
- osm_id: string (optional)
- limit: integer, default 10, range 1-100

Outputs:
- Population summary
- Raster coordinate reference system
- Estimated population per residential zone
- Valid, zero and NoData pixel counts
- All-touched sensitivity estimates

Sources: WorldPop 2025 and OSM.
Unit: Estimated people.

Primary method: Pixel-center inclusion.
Sensitivity method: All-touched inclusion.

Limitations:
- Population values are modeled estimates.
- Only mapped residential zones are included.
- NoData pixels are excluded.
- Population totals may overlap across zones.
- Results do not represent the entire Gaza population.
- Does not directly estimate population near debris.

### 3.10 get_priority_ranking

Purpose:
Retrieve relative reconstruction priority rankings
for mapped residential areas.

Inputs:
- osm_id: string (optional)
- limit: integer, default 10, range 1-100

Outputs:
- Residential polygon identifiers
- Individual criterion scores
- Final priority scores
- Priority ranks
- Model weights and summary

Priority criteria:

| Criterion | Weight |
|---|---:|
| Building damage | 40% |
| Debris quantity | 30% |
| Population exposure | 20% |
| Critical facility proximity | 10% |

Score range: 0-100.

Sources: UNOSAT, UNEP, WorldPop and OSM.

Limitations:
- Scores are relative planning indicators.
- Only mapped residential polygons are ranked.
- Missing observations may affect scores.
- Facility proximity does not establish operation.
- Rankings do not establish safe removal conditions.

## 4. Geographic Identifiers

The system distinguishes between:

- PCBS locality codes
- Neighborhood codes
- OSM residential polygon identifiers
- Governorate and municipality names

These identifiers are not interchangeable.

Some residential polygons have empty name attributes.

Geographic name resolution and relationships between
geographic levels require additional integration.

## 5. Response Handling

MCP clients must support both:

- Structured content
- JSON-encoded text content

Clients must check execution errors before
processing returned results.

Spatial analysis wrappers convert non-finite
numeric values into JSON null and serialize
supported spatial and scientific data types.

Response structures vary between tools.

## 6. Error Handling

Tools validate supported parameters, geographic
identifiers, distance values and result limits.

Invalid inputs raise errors that MCP clients
must handle appropriately.

Missing datasets must not be interpreted as
zero-valued analysis results.

## 7. LLM Integration Guidelines

The LLM should:

- Select tools according to the requested analysis.
- Use the correct geographic identifier.
- Request clarification for ambiguous locations.
- Ground answers in returned tool results.
- Preserve units and source information.
- Communicate relevant methodological limitations.
- Distinguish estimates from observed quantities.
- Avoid inventing missing values or locations.
- Avoid interpreting missing quantities as zero.
- Avoid unsupported safety recommendations.

## 8. Original task scope (historical)

This implementation provides nine spatial analysis
tools and one server health-check tool.

The following capabilities remain pending:

- Geographic name resolution
- Geographic relationship tools
- Additional geographic filtering
- Analysis result caching
- LLM integration
- Natural-language tool selection
- Backend assistant interface

## 9. Validation

All nine spatial analysis tools were successfully
executed through the MCP protocol using real data.

MCP tests:
71 passed.

Project regression:
350 passed, 1 skipped, 2 deselected.

The two deselected tests concern Windows symlink
permissions.

## Geographic Integration Tools

The geographic tools provide location resolution, population retrieval, geographic relationships, boundary geometries, and spatial feature filtering.

### resolve_location

**Inputs**

- `name`: string, required.
- `area_type`: optional governorate, locality, or neighborhood.

**Output:** Query information, resolution status, match count, and matching geographic records.

Possible statuses: `resolved`, `ambiguous`, and `not_found`.

Supports Arabic and English names, normalized names, configured aliases, and exact geographic identifiers.

### get_locality_population

**Inputs**

- `locality_code`: string, required.
- `year`: integer, 2017–2026, default 2025.

**Output:** Locality identifiers, names, year, population, data type, source, and limitations.

Population projections do not represent observed current population or post-2023 displacement.

### get_area_relationships

**Inputs**

- `area_type`: locality or neighborhood.
- `area_code`: string, required.

**Output:** Selected area, related areas, intersection areas in square metres, neighborhood coverage percentages, and dominant relationship indicators.

All recorded intersections are preserved. These relationships do not establish official administrative membership.

### get_area_geometry

**Inputs**

- `area_type`: governorate, locality, or neighborhood.
- `area_code`: string, required.

**Output:** WGS84 GeoJSON Feature containing geometry, geographic identifiers, and bounding box.

Governorate boundaries are derived from locality polygons.

### get_features_by_area

**Inputs**

- `layer_name`: approved RubbleLoop vector layer.
- `area_type`: governorate, locality, or neighborhood.
- `area_code`: string, required.
- `limit`: integer, 1–100, default 20.

**Output:** Total layer features, matched features, returned features, truncation indicator, source identifiers, feature attributes, and limitations.

The tool uses native-CRS bounding-box filtering followed by exact spatial intersection. Returned features are not clipped or ranked.

Whole-feature quantities must not be interpreted as area-specific totals.

### Geographic Query Workflow

1. Resolve the geographic name using `resolve_location`.
2. Request clarification when multiple matches exist.
3. Use the resolved geographic identifier with the appropriate analysis or geographic tool.
4. Generate an explanation grounded in the returned data, methodology, and limitations.

Formal machine-readable output schemas will be finalized under MCP-004.

## MCP Tool Contracts and Validation

### Registered Tools

The RubbleLoop MCP server exposes 16 tools:

- 1 health-check tool.
- 10 spatial analysis tools.
- 5 geographic tools.

All registered tools expose input and output JSON schemas.

### Typed Output Contracts

Spatial analysis and geographic tool responses are defined
using Pydantic models in:

`src/rubbleloop/mcp_server/schemas.py`

The output contracts provide:

- Explicit response fields and data types.
- Nested models for structured analysis results.
- Numeric range constraints.
- Nullable fields for missing information.
- Rejection of unexpected output fields.
- Rejection of non-finite numeric values.
- JSON-compatible serialization.

Direct Python callers can serialize typed responses using:

`result.model_dump(mode="json")`

The health-check tool retains its dictionary response.

### Input Validation

Tool input contracts enforce:

- Supported geographic area types.
- Supported spatial layers.
- Supported grouping and ranking criteria.
- Positive distances and clustering parameters.
- Bounded result limits.
- Population years between 2017 and 2026.
- Non-empty geographic names and identifiers.
- Strict numeric input types.

Invalid requests are rejected before analysis execution
when they violate the declared input schema.

### Residential Debris Exposure

#### get_residential_debris_exposure

Returns estimated debris quantities allocated to mapped
OSM residential polygons.

Inputs:

| Parameter | Type | Default |
|---|---|---|
| osm_id | string or null | null |
| rank_by | string | allocated_debris_tonnes |
| limit | integer (1-100) | 10 |

Supported ranking criteria:

- allocated_debris_tonnes
- debris_tonnes_per_km2

Each result contains:

- osm_id
- name
- residential_area_km2
- allocated_debris_tonnes
- debris_tonnes_per_km2
- debris_cell_count
- rank

The response also includes source information, summary
statistics, measurement units, and methodological limitations.

Debris quantities are estimated using proportional spatial
allocation. Unknown debris quantities are excluded, and
overlapping residential polygons are handled to avoid
double-counting.

Results represent mapped residential polygons rather than
complete administrative areas. They do not establish safe
debris removal conditions.

### Response Size Assessment

Representative tool responses were measured using compact
UTF-8 JSON serialization.

| Tool | Approximate size (KB) |
|---|---:|
| health_check | 0.05 |
| get_debris_statistics | 0.49 |
| get_debris_by_area | 46.76 |
| get_building_damage | 0.94 |
| get_debris_clusters | 16.95 |
| find_nearby_features | 23.26 |
| get_road_damage | 1.54 |
| get_residential_exposure | 3.02 |
| get_residential_debris_exposure | 5.22 |
| get_population_exposure | 6.47 |
| get_priority_ranking | 5.42 |
| resolve_location | 0.42 |
| get_locality_population | 0.36 |
| get_area_relationships | 4.83 |
| get_area_geometry | 132.94 |
| get_features_by_area | 190.63 |

Response sizes depend on the selected area, layer,
parameters, and result limits. These measurements are
representative examples, not maximum response sizes.

Complete MCP responses are preserved for downstream
consumers. The future LLM integration layer should select
relevant attributes, limit records, and avoid forwarding
unnecessary geometry coordinates to the language model.

### Testing

Automated tests cover:

- Spatial analysis wrappers.
- Geographic resolution and filtering.
- Residential debris exposure.
- MCP protocol integration.
- Input and output schema availability.
- Numeric schema constraints.
- Rejection of 29 invalid tool requests.
- JSON-compatible response serialization.

Validation results:

| Test suite | Passed |
|---|---:|
| Spatial analysis wrappers | 80 |
| Geographic tools | 38 |
| MCP server integration | 5 |
| MCP contracts | 2 |
| Total MCP-specific tests | 125 |

Full project regression:

- 408 passed.
- 1 skipped.
- 2 deselected.
- 0 failed.

### Known Limitations

- MCP SDK 2.3.0 may ignore unexpected input arguments.
  Explicit argument-name validation is deferred to the
  LLM tool execution layer.
- LLM-specific response reduction is not yet implemented.
- Output schemas validate individual fields and structures,
  but do not enforce every cross-field consistency rule.
- Two repository security tests were deselected locally
  because of Windows symbolic-link permissions.

### Dependencies

- MCP: 2.3.0
- Pydantic: 2.14.4

Pydantic is explicitly declared in requirements.txt
because the MCP implementation imports it directly.

## MCP-005 — Extended Spatial Analysis Integration

### Current MCP Server Scope

The RubbleLoop MCP server now exposes 19 tools:

- 1 health-check tool.
- 13 spatial analysis tools.
- 5 geographic integration tools.

All 19 tools expose input and output JSON schemas.

This section supersedes earlier tool counts, validation results, and pending geographic integration statements in this document.

### Registered Tools

| Tool | Category |
|---|---|
| health_check | Health check |
| get_debris_statistics | Spatial analysis |
| get_debris_by_area | Spatial analysis |
| get_building_damage | Spatial analysis |
| get_debris_clusters | Spatial analysis |
| get_cluster_facility_proximity | Spatial analysis |
| find_nearby_features | Spatial analysis |
| get_road_damage | Spatial analysis |
| get_residential_exposure | Spatial analysis |
| get_residential_debris_exposure | Spatial analysis |
| get_population_exposure | Spatial analysis |
| get_population_near_debris | Spatial analysis |
| get_priority_ranking | Spatial analysis |
| get_locality_priority_comparison | Spatial analysis |
| resolve_location | Geographic integration |
| get_locality_population | Geographic integration |
| get_area_relationships | Geographic integration |
| get_area_geometry | Geographic integration |
| get_features_by_area | Geographic integration |

### Population Near Debris — SA-011

#### get_population_near_debris

Estimates population within a specified distance of cells containing positive known debris quantities.

**Inputs**

| Parameter | Type | Default |
|---|---|---|
| distance_m | Positive finite float | 100.0 |

**Outputs**

- Buffer distance in metres.
- Number of selected debris cells.
- Buffered area in square kilometres.
- Estimated population.
- Valid, zero-population and NoData pixel counts.
- All-touched sensitivity estimates.
- Source information and methodological limitations.

**Sources:** UNEP July 2025 and WorldPop 2025.

**Method:** Metric buffering, spatial union and raster zonal statistics using pixel-center inclusion.

Overlapping buffers are dissolved to avoid counting the same raster pixels repeatedly.

**Real-data validation at 100 metres**

| Metric | Result |
|---|---:|
| Positive known debris cells | 5,542 |
| Buffered area | 337.52 km² |
| Estimated population | 2,277,241.98 |
| All-touched population estimate | 2,283,604.88 |
| Valid pixels | 41,584 |
| NoData pixels | 4,539 |

**Limitations**

- Population values are modeled estimates.
- Unknown debris quantities are excluded.
- Buffered geometry is not explicitly clipped to the Gaza boundary.
- Population proximity does not establish actual exposure, displacement, injury or safety conditions.

### Debris Clusters and Critical Facilities — SA-013

#### get_cluster_facility_proximity

Identifies critical facility points near spatial debris clusters.

**Inputs**

| Parameter | Type | Default |
|---|---|---|
| distance_m | Positive finite float | 1000.0 |
| eps | Positive finite float | 250.0 |
| min_samples | Integer, minimum 1 | 5 |
| cluster_id | Non-negative integer or null | null |
| limit | Integer, 1–100 | 10 |
| facility_limit | Integer, 1–100 | 10 |

**Outputs**

- DBSCAN parameters.
- Cluster and facility summary.
- Total cluster-facility matches.
- Cluster identifiers.
- Debris cell counts.
- Nearby facility counts.
- Nearest facility and distance.
- Nearby facility records.
- Truncation indicators.
- Methodological limitations.

Clusters are ranked by nearby facility count unless a specific cluster identifier is requested.

Facility records are ordered by distance. Result limits do not change the underlying analysis totals.

**Real-data validation using default analysis parameters**

| Metric | Result |
|---|---:|
| Total clusters | 443 |
| Critical facility points | 585 |
| Clusters with nearby facilities | 209 |
| Clusters without nearby facilities | 234 |
| Cluster-facility matches | 5,440 |

**Limitations**

- DBSCAN clustering uses cell centroid proximity rather than debris quantity.
- Cells with unknown or zero quantities may participate.
- Noise cells are excluded.
- A facility may appear in multiple clusters.
- The nearest facility may be outside the requested distance threshold.
- Cluster identifiers depend on the dataset and clustering parameters.
- Facility proximity does not establish damage, operational status or accessibility.

### Locality Priority Comparison — SA-012

#### get_locality_priority_comparison

Compares relative priority scores across localities using mapped residential polygons.

**Inputs**

| Parameter | Type | Default |
|---|---|---|
| locality_code | String or null | null |
| population_year | Integer, 2017–2026 | 2026 |
| include_unscored | Boolean | false |
| limit | Integer, 1–33 | 10 |

**Outputs**

- Locality identifiers and names.
- Governorate identifiers.
- Residential polygon counts.
- Mean and maximum priority scores.
- Highest residential priority rank.
- Mean neighborhood overlap percentage.
- PCBS population and data provenance.
- Priority-data availability indicator.
- Mapping coverage summary.
- Model weights and methodological limitations.

Residential polygons are assigned to neighborhoods using their largest positive spatial overlap. Neighborhoods are linked to localities using dominant spatial intersection relationships.

Localities without mapped residential priority data retain null scores rather than receiving zero scores.

An explicit locality code can retrieve an unscored locality regardless of the include_unscored setting.

**Priority weights**

| Criterion | Weight |
|---|---:|
| Building damage | 40% |
| Debris quantity | 30% |
| Population exposure | 20% |
| Critical facility proximity | 10% |

**Real-data validation**

| Metric | Result |
|---|---:|
| Total localities | 33 |
| Mapped residential polygons | 22 |
| Unmapped residential polygons | 0 |
| Localities with priority data | 7 |
| Localities without priority data | 26 |
| Localities with population records for 2026 | 33 |

**Example ranked results**

| Locality | Mean priority score |
|---|---:|
| Beit Lahiya | 60.48 |
| Jabalya | 53.60 |
| Khan Yunis | 39.56 |

**Limitations**

- Locality scores summarize mapped residential polygons rather than complete locality territories.
- Missing priority scores do not indicate low priority.
- Spatial relationships do not establish official administrative membership.
- The highest residential priority rank is not a locality rank.
- PCBS population provides contextual information and does not recalculate priority scores.
- The population criterion continues to use WorldPop 2025.
- PCBS projections are not observed post-displacement population counts.
- Priority scores are relative planning indicators and do not establish safe debris removal conditions.

### Spatial Analysis Integration Corrections

The locality priority comparison implementation was updated to:

- Use the shared spatial and supplementary data loaders.
- Access supplementary datasets from their approved output directory.
- Preserve population records for localities without residential priority scores.
- Preserve population data provenance.
- Exclude boundary-only intersections from residential mapping.
- Apply deterministic neighborhood selection when overlaps are equal.
- Report mapped and unmapped residential polygon counts.

The existing priority scoring weights and criterion calculations remain unchanged.

### Updated Validation Results

| Validation | Result |
|---|---|
| Registered tools | 19/19 |
| Input schemas | 19/19 |
| Output schemas | 19/19 |
| Invalid MCP requests | 64 rejected |
| Analysis wrapper tests | 147 passed |
| Geographic tool tests | 38 passed |
| MCP server tests | 5 passed |
| MCP contract tests | 2 passed |
| Total MCP tests | 192 passed |
| MCP test runtime | 52.18 seconds |
| Locality priority analysis tests | 11 passed |

**Full project regression**

- 510 passed.
- 1 skipped.
- 2 deselected.
- 0 failed.
- Runtime: 70.09 seconds.

Two symbolic-link security tests were deselected because of local Windows permission restrictions.

### Integration work at the MCP-005 milestone (historical)

The MCP implementation was complete for the current project scope.

The following capabilities remain pending:

- LLM provider and model integration.
- Natural-language query understanding.
- Automatic tool selection and execution.
- Explicit validation of unexpected tool arguments.
- LLM-specific response reduction.
- Grounded natural-language explanations.
- Analysis result caching.
- Assistant interface for backend API integration.
- End-to-end conversational workflow testing.

## MCP-006 — Spatial Tool Output Audit

### Objective

Review existing MCP tool outputs to determine their readiness for the GeoAI workspace, where assistant responses are connected to interactive maps, spatial layers, statistics and charts.

### Audit Results

The MCP server currently exposes 19 registered tools: 13 spatial analysis tools, 5 geographic tools and 1 health-check tool.

| Tool | Existing spatial output | Required improvement |
|---|---|---|
| `health_check` | Service status | None |
| `resolve_location` | Geographic identifiers and names | Geographic visualization context |
| `get_area_geometry` | GeoJSON geometry and bounding box | Reuse existing output |
| `get_features_by_area` | Layer name, area code, source_fid | Confirm geometry retrieval and identifier mapping |
| `get_area_relationships` | Geographic identifiers and intersection statistics | Visualization metadata |
| `get_locality_population` | Locality code and population projections | Geographic visualization context |
| `get_debris_statistics` | Aggregate debris statistics | Layer and geographic context |
| `get_debris_by_area` | Geographic codes and debris statistics | Visualization metadata |
| `get_building_damage` | Building damage statistics | Feature references where supported |
| `get_debris_clusters` | Cluster identifiers and statistics | Cluster geometry or membership references |
| `find_nearby_features` | Target layer and feature attributes | Standardized feature identifiers |
| `get_road_damage` | Road damage statistics | Feature references where supported |
| `get_residential_exposure` | osm_id and exposure statistics | Visualization metadata |
| `get_population_exposure` | osm_id and population statistics | Visualization metadata |
| `get_priority_ranking` | osm_id, priority scores and ranks | Visualization metadata |
| `get_residential_debris_exposure` | osm_id and debris statistics | Visualization metadata |
| `get_population_near_debris` | Population estimates and buffer parameters | Buffer geometry reference where supported |
| `get_cluster_facility_proximity` | Cluster identifiers and facility information | Cluster and facility geometry references |
| `get_locality_priority_comparison` | Locality codes and priority scores | Geographic visualization metadata |

### Existing Capabilities to Preserve

- Typed Pydantic output schemas.
- Arabic and English geographic location resolution.
- Existing geographic and spatial identifiers.
- WGS84 GeoJSON geographic boundaries.
- Structured statistics and analysis parameters.
- Data sources, units and methodological limitations.
- Input validation and error handling.

### Identified Gaps

- No unified visualization metadata contract across MCP tools.
- Some analysis outputs contain statistics without corresponding geometry references.
- Feature identifier compatibility with backend GeoJSON requires confirmation.
- Cluster identifiers depend on analysis parameters.
- Proximity results do not guarantee standardized feature identifiers.
- Aggregate statistics cannot automatically support exact feature highlighting.

### Integration Plan

- MCP-007: Define shared spatial response contracts while preserving existing tool outputs.
- MCP-008: Integrate additional spatial outputs provided by the spatial analysis component.
- MCP-009: Provide validated visualization metadata for supported results.
- LLM-005: Preserve structured spatial results alongside natural-language responses.

All visualization information must originate from validated spatial results and follow the conventions defined in [Shared GeoAI Contracts](shared_contracts.md).

### Scope and Limitations

This audit is based on a static review of existing MCP implementations, schemas and server registrations. Runtime validation and exact feature identifier mappings require further verification.

No tool implementations, schemas, spatial calculations or dependencies are modified by this task.

## MCP-007 — Spatial Response Contracts

### Objective

Extend existing MCP tool response schemas to support structured spatial information for the RubbleLoop GeoAI workspace while preserving existing analysis outputs and backward compatibility.

### Shared spatial schemas

| Schema | Purpose |
|---|---|
| `SpatialAreaReference` | Identifies geographic areas using area types, codes and optional names. |
| `SpatialMetric` | Represents analysis statistics with values and units. |
| `SpatialFeatureReference` | References spatial features using layer names, identifier fields and feature identifiers. |
| `SpatialMetadata` | Groups analysis type, geographic context, metrics, feature references and limitations. |
| `SpatialToolOutput` | Extends the existing ToolOutput base model with optional spatial metadata. |

### Response structure

The optional `spatial_metadata` field contains:

- `analysis_type`: Identifies the type of analysis performed.
- `areas`: Geographic references associated with the result.
- `metrics`: Structured statistics and their measurement units.
- `feature_refs`: References to spatial features associated with the analysis.
- `limitations`: Relevant methodological and data limitations.

### Backward compatibility

Seventeen existing geographic and analytical output schemas inherit from `SpatialToolOutput`.

Existing response fields, analysis calculations and validation rules remain unchanged.

When spatial metadata is unavailable, the serialization method omits the `spatial_metadata` field. When metadata is available, it is included in the serialized response.

Existing missing values remain null and are not converted to zero or removed.

`AreaGeometryOutput` retains its existing GeoJSON structure.

### Validation

The shared contracts provide validation for:

- Geographic area types and non-empty area codes.
- Numeric statistics and measurement units.
- Missing and zero-valued statistics.
- Non-finite numeric values.
- Non-empty feature identifier collections.
- Unexpected schema fields.
- Optional metadata serialization.
- JSON serialization and deserialization.

### Integration with the GeoAI workspace

These contracts provide the foundation for passing structured spatial results from MCP tools to the LLM assistant and visualization components.

Spatial metadata must originate from validated tool results rather than LLM-generated geographic identifiers or statistics.

### Scope and limitations

MCP-007 defines the response contracts but does not populate spatial metadata from actual analysis results.

The existence of a feature reference does not independently verify that its identifier corresponds to an available spatial feature.

The following responsibilities remain for subsequent tasks:

- MCP-008: Integrate actual spatial analysis outputs.
- MCP-009: Provide visualization metadata, geometry types and geographic extents.
- LLM-005: Preserve structured spatial results in the assistant response.

No new datasets or dependencies are introduced.

## MCP-008 - Spatial output integration

### Objective and implementation

Connect validated analysis rows to existing workspace geometry producers without
adding geometry to analytical responses. The analysis and geographic wrappers
call `mcp_server/spatial_output.py` after an analysis succeeds. It validates the
original output, copies limitations and adds MCP-007 areas, metrics and feature
references. No MCP tool makes HTTP requests. Existing projected analyses use
EPSG:32636 and map delivery uses EPSG:4326 longitude/latitude.

### Integration matrix

The last column describes retrieval for the returned scope. Raw identifiers
select existing geometry only. Analytical attributes remain in the tool result.
Area codes are strings and preserve leading zeros.

| MCP tool | Evidence and scope | Retrieval and limitations |
|---|---|---|
| `get_debris_statistics` | Study-wide known tonnes and mean | Metrics only. No individual UNEP cells. |
| `get_debris_by_area` | Allocated tonnes for selected or ranked rows | Returned locality or neighborhood codes. No cell assignment IDs. |
| `get_debris_clusters` | Ranked DBSCAN clusters | `debris_hotspots.cluster_id` with eps and min_samples. Excludes noise. |
| `get_building_damage` | Group counts with optional name filter | Selected count only. No UNOSAT OBJECTIDs or verified area codes. |
| `get_road_damage` | Length and proximity summaries at distance_m | Metrics only. No per-segment OBJECTIDs for road_damage_proximity. |
| `find_nearby_features` | Targets within distance_m of positive cells | Raw target layer by native fid. Radius describes selection only. |
| `get_residential_exposure` | Damage sites per selected zone | `residential_areas_gaza.osm_id`, boundary only. |
| `get_population_exposure` | Modeled population per selected zone | `residential_population_exposure.osm_id`, requires matching precomputed export. |
| `get_priority_ranking` | Selected scores and ranks | `residential_priority.osm_id`, existing fixed scoring. |
| `get_residential_debris_exposure` | Allocated tonnes or density ranking | `residential_areas_gaza.osm_id`, boundary only. |
| `get_population_near_debris` | Modeled people in one dissolved positive-cell buffer | `population_near_debris_exposure.feature_id`, compact JSON array of layer and float distance_m. Forward distance_m. |
| `get_cluster_facility_proximity` | Selected clusters and nearby facility summaries | `debris_hotspots.cluster_id` with eps and min_samples. Facility radius does not define the footprint. No facility IDs in summaries. |
| `get_locality_priority_comparison` | Returned localities and aggregate scores | Locality codes only. No individual residential assignments. |
| `get_features_by_area` | Intersection with exact area | Area type/code and returned raw layer fids. Features are whole, not clipped. |
| `get_area_geometry` | Requested area type/code | Existing GeoJSON Feature and bbox unchanged. No redundant metadata. |
| `resolve_location` | Geographic candidates | Only one resolved match supplies an area. Ambiguity remains unresolved. |
| `get_locality_population` | Year, population and data type | Locality code and labeled metric. Projections are estimates. |
| `get_area_relationships` | Selected and related areas | Area codes for both sides. Intersections do not establish administrative ownership. |

### Identifier and delivery rules

- `load_vector_layer` explicitly reads native GeoPackage FIDs as the index.
  Intersection filtering and the proximity join retain those indices. Only
  returned rows supply IDs. Facility attributes can contain a source FID
  shared across source layers. A raw facility's canonical feature ID combines
  source_layer and source_fid. These tools instead select the processed fid.
- Raw selectors accept no analysis parameters. No tool here returns DBSCAN
  cell assignments for `debris_clusters.source_fid`. Cluster zero is valid.
  Parameter-dependent IDs also depend on unchanged input data. No snapshot
  or precomputed export freshness check exists.
- `SpatialFeatureReference` adds optional eps, min_samples and distance_m.
  Absent parameters are omitted on serialization. The assistant preserves
  each reference in its original analysis. The workspace delivery builder
  forwards the fields to the existing request validator. Missing or extraneous
  parameters remain unsupported. Clients must POST each complete reference
  to `/workspace/features` and retain it across offset/limit pages.
- A ready instruction indicates contract compatibility. Check missing IDs,
  matched count, returned count and next offset separately. Pagination cannot
  recover rows excluded by a tool limit. Invalid or repeated IDs suppress
  the reference group. Area retrieval uses `GET /areas/geometry`.
- MCP-009 remains responsible for presentation metadata and extents. LLM-010
  retains broader assistant scenario testing. No live Gemini call was required.

### Residential population export

From the repository root with the project virtual environment activated,
run the existing exporter against the same processed GeoPackage and WorldPop
raster used by MCP. Regenerate it whenever those inputs change.

```powershell
python -m rubbleloop.analysis.export_population_exposure
```

The command writes `data/processed/residential_population_exposure.geojson`.
This file is ignored by Git. The workspace population layer returns HTTP 503
if it is missing.

### Verification

The pre-merge test follows two DBSCAN analyses with identical feature IDs
and different parameters, a population buffer and a parameter-free priority
reference through the assistant service, `POST /assistant/ask` and the
returned `POST /workspace/features` instructions. The provider response
and geometry producers are synthetic. Strict numeric validation rejects
boolean and string parameters. Incomplete or incompatible parameter sets
produce unsupported instructions and HTTP 422 on direct retrieval.

Windows virtual environment with pyproj PROJ data and distinct pytest base
directories. Synthetic tests cover scope, native IDs, invalid and empty
selections, nullable metrics, parameter round trips and paged retrieval.

| Run | Passed | Failed | Skipped | Deselected |
|---|---:|---:|---:|---:|
| Baseline `-k "mcp or llm"` | 1583 | 0 | 0 | 560 |
| Initial targeted `-k "mcp or llm or backend or spatial_output"` | 1747 | 0 | 0 | 407 |
| Initial full pytest | 2151 | 2 | 1 | 0 |
| Pre-merge `tests/test_mcp_analysis_tools.py -k spatial` | 20 | 0 | 0 | 146 |
| Pre-merge regression (101.07 s) | 2163 | 0 | 1 | 2 |

The pre-merge regression excluded only the two Windows privilege tests.

```powershell
python -m pytest tests -q -k "not test_symlink_cannot_escape_repository and not test_configuration_file_cannot_escape_repository"
```

Both initial failures were WinError 1314 during symlink creation in
`tests/test_configuration.py` (repository and configuration file escape
checks). These tests remain unchanged. Pip reported no broken requirements.

Local checks called the workspace retrieval function with emitted references.
Facility area and nearby queries matched source attributes. Hotspots 273 and
33 matched cell counts, as did cluster 0 at eps 260 and min_samples 4.
The 120 m buffer matched estimated population. Residential boundaries
matched OSM IDs and priority scores matched the derived layer. Residential
population initially returned 503. Running the existing ignored GeoJSON
export restored retrieval and estimates matched. Area geometry checks covered
resolution, relationships, locality population, locality and neighborhood
debris and locality priority. These are sample checks against local data,
not verification of every possible query or a deployed frontend.

## MCP-009 - Visualization metadata

### Objective and ownership

Describe the geometry and attributes a client can expect for an MCP-008
selection. This adds no data reads, geometry processing, styling or analysis.
The existing frontend handles rendering. The workspace still supplies delivery
groups, reference indexes, source IDs, readiness, endpoints and map actions.
Its retrieval responses are authoritative for actual geometries, missing IDs,
pagination and bounds. A display profile does not certify availability.

### Contract

`spatial_output.py` attaches optional `map_profiles` to validated spatial metadata.
`visualization.py` defines the supported properties and typed profiles.
Empty lists are omitted. Existing area references, feature references, metrics,
tool signatures and GeoJSON responses are unchanged.

- A profile with scope `returned_features` uses a zero-based `layer_index` into
  `spatial_metadata.feature_refs` or the containing assistant group's `layers`.
  It gives the label, raw or derived origin, supported GeoJSON geometry types
  and relevant feature properties. The referenced object retains the layer
  name, identifier field, exact IDs and original parameters.
- Each attribute gives its exact `field`, `meaning`, and `kind`. Continuous and
  integer measurements require a unit. Text and categorical values have none.
  A category can be a numeric code. The priority score alone advertises
  the existing 0-100 scale. Preserve nulls and valid zeros. Use feature
  properties only when present. No inferred thresholds or color scheme.
- `truncated` compares returned rows with a known matching population before
  the tool limit. It is omitted when that comparison is unavailable or
  inapplicable, including exact residential and cluster filters. It describes
  the referenced selection, independently of API pagination, nested facility
  limits and assistant analysis coverage.
- One `referenced_areas` profile covers each entry in the containing `areas`
  list individually. `area_bbox` is the bbox from GET `/areas/geometry`
  for that code. Geographic results can include both selected and related
  areas. A whole intersecting feature may extend beyond the selected area.
- `feature_page_bounds` means use the bounds from POST `/workspace/features`
  for that page only. Bounds can be null. Neither extent source represents
  a complete analysis extent. No coordinates are inferred or fetched by
  MCP-009. All delivered map geometry uses EPSG:4326 longitude/latitude.
  Projected calculations continue to use EPSG:32636.

### Verified mapping

P means Polygon or MultiPolygon, L means LineString or MultiLineString,
and Pt means Point. These are supported families. The delivered geometry
determines the actual type. Raw scope is limited to the returned area
intersections or nearby targets supported by the calling tool. All nine
use processed native `fid` with no retrieval parameters. Facility source
attributes are separate from this identifier. See the MCP-008 matrix above
for the full 18-tool scope and limitations.

| Raw layer | Geometry | Advertised properties and interpretation |
|---|---|---|
| gaza_boundary | P | adm1_name (text, area name) |
| unep_debris_gaza | P | debris_0725 (continuous, July 2025 metric tonnes) |
| unosat_buildings_gaza | Pt | Grouped_Damage_Classes (category, recorded damage group) |
| unosat_roads_gaza | L | RoadType (category, road type) |
| osm_buildings_gaza | P | fclass (category), name (text) |
| osm_roads_gaza | L | fclass (category), name (text) |
| residential_areas_gaza | P | fclass (category), name (text). Boundary only for damage and allocated debris results. |
| critical_facility_points_gaza | Pt | facility_type (category), name (text) |
| critical_facility_polygons_gaza | P | facility_type (category), name (text) |

| Derived layer | Geometry and selector | Scope, properties and limitations |
|---|---|---|
| debris_hotspots | P, cluster_id, eps and min_samples | Returned non-noise clusters. cell_count (integer cells), total_debris_tonnes (continuous known metric tonnes). Facility proximity references footprints only. |
| residential_priority | P, osm_id, fixed analysis | Selected zones. final_priority_score (continuous score 0-100), priority_rank (integer rank). |
| residential_population_exposure | P, osm_id, fixed export | Selected zones. estimated_population (continuous people, modeled pixel-center estimate). Requires the current MCP-008 export. |
| population_near_debris_exposure | P, feature_id, distance_m | Dissolved buffer. estimated_population (continuous modeled people), buffered_area_km2 (continuous square kilometres). |
| debris_clusters | P, source_fid, eps and min_samples | Backend only. Cell-level cluster_id is categorical. No MCP assignments or profile. |
| road_damage_proximity | L, OBJECTID, distance_m | Backend only. road_length_m (continuous metres), nearby_building_count (integer buildings). No segment IDs in road summaries or profile. |

Debris statistics and aggregate building and road results retain metrics only.
Area rankings, locality population, area relationships and resolved locations
use geographic references. Direct area geometry retains its original GeoJSON.
Ambiguous and unresolved candidates generate no profile. Failed or unavailable
analyses receive no display hints. Ordinary conversation remains unchanged.

### Assistant and delivery

The service reads original MCP evidence. Provider-facing reduced copies omit
profiles. Each available analysis keeps its local indexes. Aggregate
`visualization` remaps indexes after deduplicating equal references, including
their parameters. Prefer `analyses` for individual metrics, geographic scope
and limitations. Distinct parameter sets remain distinct even for identical IDs.
Follow `workspace` instructions and POST only the indexed layer reference,
with optional pagination. Display fields are forbidden in retrieval requests.

For a workspace group, find the analysis with its `analysis_id` or use
`visualization` for a null ID. For each ready layer instruction, take
`layers[instruction.reference_index]` from that group and find the profile
whose `layer_index` equals that same index. Never use the position in
`map_profiles` as the layer index. An area profile has no layer index.
Use the corresponding area instruction and `areas[reference_index]` for each
boundary. Missing profiles leave existing delivery behavior unchanged.

Each group allows at most one profile per layer index and one area profile.
When several analyses share the same reference but disagree on truncation,
the aggregate profile omits `truncated`. Each analysis retains its own flag.
Schema validation rejects mismatched properties, units and orphan profiles.

### Synthetic examples

Synthetic MCP `spatial_metadata` object for one returned cluster.

```json
{
  "analysis_type": "DebrisClusters",
  "feature_refs": [{"layer_name":"debris_hotspots","id_field":"cluster_id","feature_ids":["0"],"eps":175.5,"min_samples":2}],
  "metrics": [{"label":"Returned clusters","value":1,"unit":"clusters"}],
  "map_profiles": [{
    "scope":"returned_features","layer_index":0,"label":"DBSCAN hotspots",
    "origin":"derived","geometry_types":["Polygon","MultiPolygon"],
    "crs":"EPSG:4326","extent_source":"feature_page_bounds","truncated":true,
    "attributes":[
      {"field":"cell_count","meaning":"Cluster cells","kind":"integer","unit":"cells"},
      {"field":"total_debris_tonnes","meaning":"Known debris total","kind":"continuous","unit":"metric tonnes"}
    ]
  }]
}
```

Synthetic assistant response showing an area-only result with a valid zero.
Optional fields are omitted for readability.

```json
{
  "success":true,"session_id":"example","model":"mock","provider":"mock","rounds":1,
  "answer":"The synthetic 2025 projection is zero people.",
  "tools_used":["get_locality_population"],
  "validation":{"is_valid":true,"has_evidence":true,"requires_clarification":false},
  "visualization":{
    "areas":[{"area_type":"locality","area_code":"001"}],
    "metrics":[{"label":"2025 population (projection)","value":0,"unit":"people"}],
    "map_profiles":[{"scope":"referenced_areas","geometry_types":["Polygon","MultiPolygon"],"crs":"EPSG:4326","extent_source":"area_bbox"}]
  },
  "analyses":[{
    "analysis_id":"analysis-1","status":"available","tool_name":"get_locality_population",
    "areas":[{"area_type":"locality","area_code":"001"}],
    "metrics":[{"label":"2025 population (projection)","value":0,"unit":"people"}],
    "map_profiles":[{"scope":"referenced_areas","geometry_types":["Polygon","MultiPolygon"],"crs":"EPSG:4326","extent_source":"area_bbox"}]
  }]
}
```

### Verification and remaining work

| Windows pytest run | Passed | Failed | Skipped | Deselected |
|---|---:|---:|---:|---:|
| PR #73 baseline, MCP + LLM + backend_workspace | 1636 | 0 | 0 | 530 |
| Initial dedicated test_mcp_visualization.py | 47 | 0 | 0 | 0 |
| MCP + LLM + backend_workspace including MCP-009 | 1683 | 0 | 0 | 530 |
| Initial full regression, 147.48 seconds | 2210 | 0 | 1 | 2 |
| Final dedicated tests plus assistant delivery flow | 55 | 0 | 0 | 0 |
| Final full regression, 93.13 seconds | 2217 | 0 | 1 | 2 |

Only `test_symlink_cannot_escape_repository` and
`test_configuration_file_cannot_escape_repository` were deselected in the
full run due to Windows symlink privileges. Pip reported no broken requirements.
Both synthetic examples validated against their respective schemas.

The synthetic API test followed two hotspot analyses with identical IDs and
different DBSCAN settings, a population buffer and a priority reference from
MCP output through the assistant service and workspace delivery to feature
retrieval. The provider and geometry producers were mocked in that test.

Local data checks retrieved 35 features across all nine raw and four
supported derived layers. All listed fields were present in those samples.
Point, MultiLineString, Polygon and MultiPolygon geometries matched the
declared families. Page bounds matched the union of returned feature extents.
The locality 24552790 bbox matched the delivered area geometry. Hotspot cell
counts (eps 250 m, min_samples 5), residential priority scores (0-100),
residential population estimates and the 120 m dissolved buffer estimate
matched the corresponding analytical rows. Units were checked against the
analysis definitions. These samples do not guarantee export freshness,
availability or field completeness in other datasets.

No live Gemini or frontend rendering checks were performed. Broader
assistant scenarios and end-to-end evaluation remain for LLM-010.
