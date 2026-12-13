# RubbleLoop — Spatial Analysis Technical Documentation

> **Audience:** RubbleLoop Backend team  
> **Scope:** Spatial-analysis modules, their inputs and outputs, analytical workflow, and integration guidance.  
> **Status:** Documentation based on the spatial-analysis code and implementation details currently available. Confirm exact module paths and response contracts against the repository before wiring production endpoints.

---

## 1. Purpose

The Spatial Analysis component supports debris management and reconstruction prioritization in Gaza. It transforms geospatial datasets into area-level indicators that can be consumed by the Backend and presented by the application.

The analyses documented here include:

1. Debris distribution statistics.
2. Building damage distribution.
3. Residential exposure to mapped damage sites.
4. Population exposure within residential zones.
5. Multi-criteria priority scoring and ranking of residential areas.

The common unit used by the residential analyses is the mapped residential area, identified by its `osm_id`.

## 2. High-level workflow

```mermaid
flowchart TD
    A[Spatial datasets and population raster] --> B[Spatial data access / layer loading]
    B --> C[Debris distribution statistics]
    B --> D[Building damage distribution]
    B --> E[Residential exposure analysis]
    B --> F[Population exposure / zonal statistics]
    B --> G[Priority scoring]
    F --> G
    C --> H[Backend API / application]
    D --> H
    E --> H
    F --> H
    G --> H
```

**Priority scoring** combines building damage, debris, population exposure, and proximity to critical facilities into one weighted score for each residential area. It reuses the population exposure analysis rather than calculating population independently.

## 3. Spatial data access

### `rubbleloop.data_access.spatial`

The analysis modules use the shared function:

```python
load_vector_layer(repository_root, layer_name, *, bbox=None, columns=None)
```

**Role**
- Loads a named vector layer from the project data repository.
- Supports optional bounding-box filtering (`bbox`) and selecting columns (`columns`).
- Centralizes spatial-layer loading so analysis modules do not need to implement their own file-access logic.

**Backend relevance**
- The Backend should call analysis functions rather than manually loading the raw geospatial files for every endpoint.
- `repository_root` must point to the repository/data location expected by the project.
- The selected layer names and required attribute fields must be present in the configured data.

## 4. Analysis modules

### 4.1 Debris distribution

**Function:** `analyze_debris_distribution(repository_root: str | Path) -> dict`  
**Module:** `rubbleloop.analysis.debris_distribution`

**Purpose**  
Provides descriptive statistics for the debris estimate layer and checks its relation to the Gaza boundary.

**Inputs**
- Debris vector layer: configured as `DEBRIS_LAYER`.
- Gaza boundary layer: configured as `BOUNDARY_LAYER`.
- Debris attribute: `DEBRIS_FIELD` (estimated debris values in tonnes).

**Processing**
- Separates known values from missing values.
- Counts zero and positive-value cells.
- Checks which debris geometries are not fully within the Gaza boundary.
- Calculates total, mean, median, standard deviation, minimum, maximum, and 25th/50th/75th percentiles for known debris values.

**Output shape**
```json
{
  "layer": "<debris layer name>",
  "crs": "<layer CRS>",
  "total_cells": 0,
  "known_cells": 0,
  "missing_cells": 0,
  "zero_cells": 0,
  "positive_cells": 0,
  "partially_outside_boundary_cells": 0,
  "total_known_debris_tonnes": 0.0,
  "mean_debris_tonnes": 0.0,
  "median_debris_tonnes": 0.0,
  "std_debris_tonnes": 0.0,
  "min_debris_tonnes": 0.0,
  "max_debris_tonnes": 0.0,
  "percentiles": {"25": 0.0, "50": 0.0, "75": 0.0}
}
```
Values above are illustrative placeholders, not project results.

**Backend use**
- Suitable for a debris overview/statistics endpoint or dashboard cards and charts.
- Use the percentile and central-tendency values to summarize the dataset.
- This function returns descriptive statistics, not per-residential-area debris scores.

### 4.2 Building damage distribution

**Function:** `analyze_building_damage_distribution(repository_root: str | Path) -> dict`  
**Module:** `rubbleloop.analysis.building_damage_distribution`

**Purpose**  
Summarizes building damage classes overall and by administrative geography.

**Input fields requested**
- `SITE_ID_FIELD`
- `DAMAGE_FIELD`
- `GOVERNORATE_FIELD`
- `MUNICIPALITY_FIELD`

**Processing**
- Validates required attributes, non-empty input, and non-missing `SiteID` and damage-class values.
- Fills missing/empty municipality values with `"Unknown Municipality"`.
- Calculates distributions by damage class, governorate, and municipality.
- Groups building counts by damage class for each governorate and municipality.
- Adds human-readable damage labels through `DAMAGE_CLASS_LABELS` (unknown classes are labeled `"Unclassified"`).

**Output shape**
```json
{
  "layer": "<buildings layer name>",
  "total_buildings": 0,
  "damage_class_distribution": [],
  "governorate_distribution": [],
  "municipality_distribution": [],
  "damage_by_governorate": [
    {
      "governorate": "<name>",
      "damage_class": 0,
      "damage_label": "<label>",
      "building_count": 0
    }
  ],
  "damage_by_municipality": [
    {
      "municipality": "<name>",
      "damage_class": 0,
      "damage_label": "<label>",
      "building_count": 0
    }
  ]
}
```

**Backend use**
- Supports summary cards, class-distribution charts, and administrative-area breakdowns.
- Preserve the damage class code as well as its label in API responses; the code is useful for filtering and the label for display.
- This is an aggregate distribution analysis. It does not itself return residential-area priority ranks.

### 4.3 Residential exposure to damage sites

**Function:** `analyze_residential_exposure(repository_root)`  
**Module:** `rubbleloop.analysis.residential_exposure`

**Purpose**  
Identifies UNOSAT damage features located inside mapped residential areas and counts exposed features per residential area.

**Inputs**
- Residential layer with `osm_id`, residential land-use class, and name.
- UNOSAT buildings/damage layer with `OBJECTID`, `SiteID`, and damage class.
- Metric analysis CRS configured as `METRIC_CRS`.

**Processing**
- Validates required fields and uniqueness of residential `osm_id` and damage-feature `OBJECTID`.
- Checks that residential features belong to the expected `"residential"` class.
- Reprojects the inputs to the metric CRS.
- Computes residential polygon area in km².
- Performs a spatial join using `within`.
- Uses `OBJECTID` as the unique UNOSAT feature identifier; `SiteID` is retained as a source attribute and is not assumed unique.
- Counts unique damage features per residential area.

**Output**
- Summary totals: residential area count and total area, total damage features, exposed damage features, and residential areas with at least one exposed feature.
- Damage-class distribution among exposed features.
- `exposure_by_residential_area` list with:
  - `osm_id`
  - `name`
  - `area_km2`
  - `exposed_site_count`

**Backend use**
- Useful for displaying exposed-site counts by residential area and identifying areas with no mapped damage features within them.
- `osm_id` is the join key for connecting the output to residential-area records in other analyses.
- Spatial `within` semantics mean a feature is counted as exposed when it is located within the residential polygon according to the configured spatial predicate.

### 4.4 Population exposure

**Function:** `analyze_population_exposure(repository_root: Path) -> dict`  
**Module:** `rubbleloop.analysis.population_exposure`

**Purpose**  
Estimates population within mapped residential zones using WorldPop zonal statistics.

**Inputs**
- Residential layer with `osm_id`, `fclass`, and `name`.
- Population raster and its metadata, accessed through project data-access helpers.
- The raster CRS is used to reproject the residential zones.

**Processing**
- Uses **pixel-center inclusion** as the primary zonal method (`all_touched=False`).
- Also computes an **all-touched** estimate as a sensitivity comparison (`all_touched=True`).
- Counts valid, zero-population, and NoData pixels for zones.
- Aggregates the estimates across all residential zones.

**Output**
```json
{
  "layer": "<residential layer name>",
  "population_raster_crs": "<raster CRS>",
  "zonal_method": "pixel_center",
  "sensitivity_method": "all_touched",
  "total_residential_zones": 0,
  "total_estimated_population": 0.0,
  "all_touched_total_estimated_population": 0.0,
  "population_by_residential_area": [
    {
      "osm_id": "<residential area id>",
      "name": "<area name>",
      "fclass": "residential",
      "estimated_population": 0.0,
      "valid_pixel_count": 0,
      "zero_population_pixel_count": 0,
      "nodata_pixel_count": 0,
      "all_touched_estimated_population": 0.0,
      "all_touched_valid_pixel_count": 0
    }
  ]
}
```

**Backend use**
- Provides a Gaza residential population estimate summary and zone-level population data.
- The main estimate is `estimated_population`; the all-touched field is a sensitivity comparison, not a replacement for the primary method.
- Join zone-level population data with other residential analyses using `osm_id`.
- NoData and valid-pixel counts can help communicate data coverage and limitations.

### 4.5 Multi-criteria priority scoring

**Function:** `analyze_priority_scoring(repository_root: Path = PROJECT_ROOT) -> dict`  
**Module:** `rubbleloop.analysis.priority_scoring`

**Purpose**  
Calculates a final priority score and rank for each Gaza residential area using four criteria.

**Layers**
| Layer configuration | Role |
|---|---|
| `residential_areas_gaza` | Analysis units, keyed by `osm_id` |
| `unosat_buildings_gaza` | Building damage severity |
| `unep_debris_gaza` | Debris estimates |
| `critical_facility_points_gaza` | Critical-facility proximity |
| Population raster/residential layer | Population criterion via `analyze_population_exposure` |

**Fields**
- Residential key: `osm_id`
- Building damage: `Main_Damage_Site_Class_13`
- Debris estimate: `debris_0725`
- Metric analysis CRS: `EPSG:32636`

**Weights**
| Criterion | Weight |
|---|---:|
| Building damage | 40% |
| Debris | 30% |
| Population exposure | 20% |
| Critical facilities proximity | 10% |
| **Total** | **100%** |

**Damage severity mapping used**
| Damage class | Severity value | Interpretation in implementation |
|---:|---:|---|
| 1 | 4 | Destroyed |
| 2 | 3 | Severely damaged |
| 3 | 2 | Moderately damaged |
| 4 | 1 | Possibly damaged |
| 11 | 1 | Treated as possibly damaged |

**Scoring approach**
1. Validates the GeoDataFrames, CRS, geometries, and required fields.
2. Reprojects layers to EPSG:32636 for metric spatial operations.
3. **Building damage score:** spatially joins damage features to residential polygons with `within`, calculates average severity per area, and min-max normalizes it to 0–100.
4. **Debris score:** intersects debris polygons with residential polygons. Each debris value is allocated according to intersection-area / original debris-polygon area share, avoiding the full value being counted repeatedly for each intersected area. Allocated values are aggregated per residential area and normalized to 0–100.
5. **Population score:** reads `population_by_residential_area` from the existing population exposure analysis, matches records using `osm_id`, and normalizes `estimated_population` to 0–100.
6. **Critical facilities proximity score:** measures distance from each residential polygon centroid to its nearest critical facility. Distances are normalized inversely so areas closer to facilities receive higher proximity scores.
7. Combines criterion scores using the weights and clamps the final score to the 0–100 range.
8. Sorts results descending by final score and assigns sequential ranks starting at 1.

**Normalization behavior**
- Min-max normalization is applied across the analyzed residential areas.
- For positively oriented criteria, larger raw values receive larger scores.
- For proximity, lower distances receive larger scores through inverse normalization.
- If all values in a series are equal, the implementation returns 0 for that normalized series.

**Output**
The function returns:
- `summary`
  - `total_residential_areas`
  - `weights`
  - `score_scale` (`minimum: 0`, `maximum: 100`)
  - `ranking_order` (highest priority first)
  - `average_priority_score`
- `priority_by_residential_area`: sorted list of area-level records containing:
  - `osm_id`
  - `name`
  - `building_damage_score`
  - `debris_score`
  - `population_exposure_score`
  - `critical_facilities_proximity_score`
  - `final_priority_score`
  - `priority_rank`

Example response (values are illustrative):
```json
{
  "summary": {
    "total_residential_areas": 0,
    "weights": {
      "building_damage": 40,
      "debris": 30,
      "population_exposure": 20,
      "critical_facilities_proximity": 10
    },
    "score_scale": {"minimum": 0, "maximum": 100},
    "ranking_order": "Descending: highest priority first",
    "average_priority_score": 0.0
  },
  "priority_by_residential_area": [
    {
      "osm_id": "<area id>",
      "name": "<area name>",
      "building_damage_score": 0.0,
      "debris_score": 0.0,
      "population_exposure_score": 0.0,
      "critical_facilities_proximity_score": 0.0,
      "final_priority_score": 0.0,
      "priority_rank": 1
    }
  ]
}
```

**Backend use**
- Expose the summary and ranked residential-area list from an endpoint or service.
- Use `osm_id` as the stable area-level join key, and `priority_rank` / `final_priority_score` for sorting or selecting the highest-priority areas.
- The four criterion scores can power score breakdowns (e.g., explain why an area ranks high) without recalculating the spatial analysis in the Backend.
- For a map, associate each area’s score with the corresponding residential geometry by `osm_id`. The analysis result itself is an attribute-oriented dictionary; map geometry must be supplied from the residential layer or another geometry service.
- Treat weights and normalization as part of the analytical model. If these are changed, communicate that model version/configuration to consumers.

## 5. How the Backend can integrate the analyses

### Recommended service pattern

The Backend can wrap each analysis in a service method and serialize the returned dictionary to JSON-compatible API responses. Keep GIS computation in the analysis layer; Backend handlers should focus on request validation, orchestration, caching, and response delivery.

Example pseudocode (adapt imports to the repository's actual package layout):

```python
from pathlib import Path

from rubbleloop.analysis.debris_distribution import analyze_debris_distribution
from rubbleloop.analysis.building_damage_distribution import (
    analyze_building_damage_distribution,
)
from rubbleloop.analysis.residential_exposure import analyze_residential_exposure
from rubbleloop.analysis.population_exposure import analyze_population_exposure
from rubbleloop.analysis.priority_scoring import analyze_priority_scoring

DATA_ROOT = Path("path/to/project/data")

def get_debris_summary():
    return analyze_debris_distribution(DATA_ROOT)

def get_building_damage_summary():
    return analyze_building_damage_distribution(DATA_ROOT)

def get_residential_exposure():
    return analyze_residential_exposure(DATA_ROOT)

def get_population_exposure():
    return analyze_population_exposure(DATA_ROOT)

def get_priority_ranking():
    return analyze_priority_scoring(DATA_ROOT)
```

This snippet is illustrative; the Backend should use the actual configured data root, import paths, API framework, and response schemas from the repository.

### Suggested API responsibilities (not existing endpoint claims)

| Backend resource (suggested) | Analysis source | Primary payload |
|---|---|---|
| Debris overview | `analyze_debris_distribution` | Totals, central tendency, percentiles, boundary check |
| Building damage overview | `analyze_building_damage_distribution` | Damage-class and administrative distributions |
| Residential exposure | `analyze_residential_exposure` | Exposed-site counts per residential area |
| Population exposure | `analyze_population_exposure` | Total and per-zone population estimates |
| Priority ranking | `analyze_priority_scoring` | Weighted score, criteria breakdown, rank per area |

These are suggested integration resources, not assertions that corresponding API routes already exist.

## 6. Common integration notes and caveats

- **Join key:** use `osm_id` to match residential-area records between residential exposure, population exposure, and priority-scoring outputs.
- **CRS:** priority scoring explicitly uses EPSG:32636 for metric calculations. Other modules reproject as specified in their own implementation (e.g., population analysis to raster CRS).
- **Geometry vs. attributes:** analysis outputs generally return dictionaries and lists of attributes, not GeoJSON features. To draw polygons, Backend or map service must pair output attributes with residential geometry.
- **Missing values:** analysis modules perform their own validations and missing-value handling. Do not silently reinterpret `None`, NoData, or missing data in the Backend.
- **Data freshness:** analyses depend on the currently configured vector layers and population raster. If data is refreshed, refresh any Backend cache of analytical responses.
- **Computational cost:** raster zonal statistics and polygon overlays can be more expensive than simple aggregate lookups. Consider caching results or precomputing for dashboard use; do not assume functions are instantaneous.
- **Model interpretation:** priority scores are relative, normalized scores within the analyzed dataset. They are not absolute measures of need and should be interpreted alongside criterion scores and data limitations.
- **Output stability:** treat field names in the returned dictionaries as API contract candidates. Coordinate any renaming between Spatial Analysis and Backend.

## 7. Tests and verification

For the `priority_scoring.py` task, the associated test file is:

- `tests/test_priority_scoring.py`

The test suite run reported **6 passed**. The checked behaviors were:
- Scores are within the 0–100 range.
- Results are sorted by descending priority score.
- Priority ranks are sequential.
- Results contain all criterion scores.
- Configured weights sum to 100.
- Input layers are not modified by the analysis.

These tests verify the tested code behavior. They do not by themselves establish the correctness or completeness of every real-world input dataset or all analyses documented above.

## 8. File/module quick reference

| Module/file | Main function | What it provides | Backend benefit |
|---|---|---|---|
| `rubbleloop.data_access.spatial` | `load_vector_layer` | Shared vector-layer loading | Consistent access to spatial data |
| `rubbleloop.analysis.debris_distribution` | `analyze_debris_distribution` | Debris descriptive statistics | Dashboard overview and charts |
| `rubbleloop.analysis.building_damage_distribution` | `analyze_building_damage_distribution` | Damage-class and administrative counts | Damage overview and filters |
| `rubbleloop.analysis.residential_exposure` | `analyze_residential_exposure` | Damage-site exposure counts per residential area | Area-level exposure information |
| `rubbleloop.analysis.population_exposure` | `analyze_population_exposure` | WorldPop zonal population estimates | Population indicators per residential zone |
| `rubbleloop.analysis.priority_scoring` | `analyze_priority_scoring` | Weighted priority score and rank | Prioritized areas and criterion breakdown |
| `tests/test_priority_scoring.py` | pytest tests | Verifies core scoring behavior | Regression confidence for SA-008 |
| `rubbleloop.analysis.locality_priority_comparison` | `analyze_locality_priority_comparison` | Aggregates residential priority scores by locality and attaches population information | Geographic priority comparison (SA-012) |
| `rubbleloop.analysis.debris_clusters_facilities` | Debris-cluster/facility integration analysis | DBSCAN debris clusters with nearby critical-facility information | Cluster and facility context (SA-013) |
| `tests/test_locality_priority_comparison.py` | pytest tests | Verifies locality aggregation and mapping behavior (7 focused tests passed) | Regression confidence for SA-012 |
| `tests/test_debris_clusters_facilities.py` | pytest tests | Verifies cluster/facility integration and distance validation (8 focused tests passed) | Regression confidence for SA-013 |

---

## 9. Summary

The Spatial Analysis layer produces descriptive statistics and residential-area indicators from the project’s geospatial datasets. The Backend can consume the returned dictionaries, join residential-level results with geometry through `osm_id`, and expose them to the frontend for dashboards, maps, filters, and priority ranking.

The most integrated result is the **multi-criteria priority scoring** module: it combines building damage (40%), debris (30%), population exposure (20%), and critical-facility proximity (10%) into a relative 0–100 score and descending rank for each residential area.

### 4.6 Geographic priority comparison by locality (SA-012)

**Function:** `analyze_locality_priority_comparison(repository_root)`  
**Module:** `rubbleloop.analysis.locality_priority_comparison`  
**Test file:** `tests/test_locality_priority_comparison.py`

**Purpose**  
Aggregates residential-area priority scores to locality-level summaries to support geographic comparison of priority across localities. It also attaches the 2026 population information to the corresponding locality records.

**Processing**
1. Uses the residential-area priority results as the source of priority scores.
2. Maps residential areas to localities using the **largest-area-overlap** method.
3. Aggregates priority information at locality level while preventing residential areas from being duplicated in the aggregation.
4. Includes all localities in the output, including localities with no mapped residential areas; these receive a residential-area count of zero.
5. Attaches population data to the matching locality.

**Output**
The analysis returns a locality-level comparison with summary counts and aggregated priority-score information, alongside population information. The mapping method is identified as `largest_area_overlap`.

**Backend use**
- Supports geographic comparison of priority between localities.
- Use the locality identifier to join the comparison output with locality records and map geometry.
- Localities without residential-area records remain represented in the results, with zero residential-area count.

**Verification**
The focused test file reported **7 passed**. Tests cover expected summary counts, aggregation of locality priority scores, inclusion of all localities, handling of localities without residential areas, prevention of residential-area duplication, correct population attachment, and the largest-area-overlap mapping method.

### 4.7 Debris clusters and critical-facilities integration (SA-013)

**Module:** `rubbleloop.analysis.debris_clusters_facilities`  
**Test file:** `tests/test_debris_clusters_facilities.py`

**Purpose**  
Identifies spatial clusters of debris and integrates nearby critical-facility information to help examine the geographic relationship between debris concentrations and critical facilities.

**Inputs**
- Debris spatial features used for clustering.
- Critical-facility spatial features.
- A configurable distance threshold for identifying nearby facilities.

**Processing**
1. Performs spatial clustering of debris features using DBSCAN.
2. Identifies cluster membership and excludes DBSCAN noise points from the cluster results.
3. Associates nearby critical-facility information with identified debris clusters.
4. Provides cluster-level information together with the related nearby-facility details.
5. Validates the configured distance threshold, rejecting zero, negative, infinite, NaN, and boolean values.

**Output**
The analysis provides identified debris clusters and information about critical facilities located nearby. Cluster records include associated facility information; DBSCAN noise features are not treated as valid clusters.

**Backend use**
- Can support map visualization of debris clusters and nearby critical facilities.
- Enables the application to present cluster information alongside facility context.
- The distance threshold is an analysis parameter and should be communicated to consumers when results are displayed or compared.

**Verification**
The focused test file reported **8 passed**. Tests cover cluster identification, nearby-facility information in cluster records, exclusion of DBSCAN noise, and validation of invalid distance-threshold values.

> **Implementation note:** The descriptions above document the task behavior and tests available at the time of writing. Confirm the exact function signature and response field names against `src/rubbleloop/analysis/debris_clusters_facilities.py` before treating them as a stable Backend/API contract.

For the latest full repository test run after adding SA-012 and SA-013, pytest reported **248 passed, 4 skipped, and 49 warnings**. The four skipped tests were supplementary-data checks requiring a processed data snapshot that was not available in the test environment. The skipped checks were not test failures.

