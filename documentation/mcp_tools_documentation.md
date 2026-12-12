
# RubbleLoop MCP Tools Documentation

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

## 8. Current Scope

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