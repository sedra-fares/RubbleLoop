
# BE-004 — Statistics, Hotspots & Priority APIs

- Author: Omar Haj Daoud
- Phase: Backend Development
- Branch: `task/BE-004-statistics-hotspots-priority`
- Date: 2026-12-12
- Status: Implementation and local validation complete.
- Pull request: https://github.com/sedra-fares/RubbleLoop/pull/32

## Objective

Integrate the existing spatial analysis functionality
with the FastAPI backend and expose analytical results
through dedicated REST API endpoints.

## Implementation

- Created a dedicated spatial analysis API router.
- Integrated the existing spatial analysis functions.
- Implemented debris distribution statistics.
- Implemented building damage statistics.
- Exposed DBSCAN debris clustering and hotspot results.
- Implemented residential exposure API integration.
- Implemented WorldPop population exposure API integration.
- Exposed multi-criteria priority scores and rankings.
- Added hotspot parameter validation.
- Implemented JSON-safe serialization for scientific data types.
- Preserved missing and non-finite values as JSON null.
- Added HTTP error handling.
- Extended Swagger API documentation.
- Preserved the existing spatial analysis algorithms.

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| GET | `/analysis/debris` | Debris distribution statistics |
| GET | `/analysis/building-damage` | Building damage statistics |
| GET | `/analysis/hotspots` | DBSCAN debris clustering |
| GET | `/analysis/residential-exposure` | Residential damage exposure |
| GET | `/analysis/population-exposure` | WorldPop population estimates |
| GET | `/analysis/priority` | Multi-criteria priority ranking |

## Hotspot Parameters

- `eps`: Positive finite distance.
- Default eps: 250.
- `min_samples`: Positive integer.
- Default min_samples: 5.
- Invalid parameters return HTTP 422.

## Priority Scoring

The existing priority model uses:

| Criterion | Weight |
| --- | --- |
| Building damage | 40% |
| Debris | 30% |
| Population exposure | 20% |
| Critical facilities proximity | 10% |

Scores range from 0 to 100 and represent relative
priority within the analyzed dataset.

## Manual Validation

All six analysis endpoints were successfully tested
using the local project datasets.

### Debris Statistics

- Total cells: 6,939.
- Known cells: 5,542.
- Missing cells: 1,397.
- HTTP status: 200.

### Building Damage

- Total building records: 192,851.
- Damage class distribution returned successfully.
- HTTP status: 200.

### DBSCAN Hotspots

- Algorithm: DBSCAN.
- Epsilon: 250.
- Minimum samples: 5.
- Cluster count: 443.
- Noise cells: 606.
- HTTP status: 200.

### Residential Exposure

- Residential areas: 22.
- Exposed damage sites: 4,663.
- Residential areas with exposure: 19.
- HTTP status: 200.

### Population Exposure

- Residential zones: 22.
- Population raster CRS: EPSG:4326.
- Zonal method: pixel_center.
- Estimated population: approximately 96,708.
- HTTP status: 200.

These values are model-based estimates and must not
be interpreted as verified current population counts.

### Priority Ranking

- Ranked residential areas: 22.
- Score range: 0 to 100.
- Results returned in descending priority order.
- HTTP status: 200.

### Invalid Input Validation

- Invalid hotspot parameter `eps=0` returned HTTP 422.
- Failed manual API checks: 0.

## Automated Testing

Added 22 automated tests covering:

- All six analysis endpoints.
- Custom hotspot parameters.
- Invalid hotspot parameters.
- Scientific data type serialization.
- Missing and non-finite values.
- Missing datasets.
- Analysis processing errors.
- OpenAPI route registration.

Mocked analysis functions allow automated API testing
without requiring restricted spatial datasets.

## Test Results

Environment: Windows, Python 3.12.0.

Commands:

```sh
python -m pip check
python -m pytest tests/test_backend_analysis.py -v
python -m pytest -q
git diff --check
```

Results:

- Analysis API tests: 22 passed.
- Full test suite: 265 passed.
- Skipped tests: 1.
- Dependency warnings: 1.
- Failed tests: 0.
- Broken requirements: 0.
- Whitespace validation: Passed.
- Manual API validation: All six endpoints passed.

The existing dependency deprecation warning did not
prevent successful execution.

## Files Created or Modified

- `src/rubbleloop/backend/analysis.py`
- `src/rubbleloop/backend/main.py`
- `tests/test_backend_analysis.py`
- `documentation/backend_api.md`
- `tasks/README.md`
- `tasks/phase_03_mcp_llm_backend/BE-004-statistics-hotspots-priority.md`

## Limitations

- Analysis endpoints currently operate on the configured
  datasets as a whole.
- Area-specific analysis recalculation is not implemented.
- Results are calculated on demand without caching.
- Map geometries are retrieved through existing spatial APIs.
- Population results represent estimates rather than
  verified current population counts.
- Priority scores represent relative planning indicators
  and do not certify operational safety.
- Restricted spatial datasets remain local.

## Next Steps

Continue backend integration and connect the analysis
endpoints with the frontend and MCP/LLM components.
