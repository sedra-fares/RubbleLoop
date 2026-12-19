# Task workflow

Each task has a Markdown record in its phase directory. DE-001 through DE-003 document work performed before Git initialization. Their records capture the available evidence, outputs, and remaining work. The historical exception covers branches and pull requests for that earlier work. Any new implementation that follows up on a historical task takes its own branch and pull request.

## New implementation tasks

Use a dedicated branch named `task/<task-id>-<short-description>` and a separate pull request targeting `main` for every new task.

1. Fetch the latest `main` with `git fetch origin main`.
2. Create the task branch from `origin/main`, for example `git switch -c task/DE-005-python-environment origin/main`.
3. Implement and validate the task on that branch. Record the commands, results, and open issues in its task file.
4. Commit and push the task branch after approval where required. Open a pull request targeting `main`.
5. Add the pull request link to the task record and merge after review and approval.

## Phase 01 — Data Engineering

- [DE-001 — Dataset Collection](phase_01_data_engineering/DE-001-dataset-collection.md) (historical)
- [DE-002 — Initial QGIS Inventory and Exploration](phase_01_data_engineering/DE-002-qgis-inventory.md) (historical)
- [DE-003 — QGIS Reference Preprocessing](phase_01_data_engineering/DE-003-qgis-reference-preprocessing.md) (historical)
- [DE-004 — Project Foundation](phase_01_data_engineering/DE-004-project-foundation.md)
- [DE-005 — Python Environment Setup](phase_01_data_engineering/DE-005-python-environment.md)
- [DE-006 — Data Configuration](phase_01_data_engineering/DE-006-data-configuration.md)
- [DE-007 — Gaza Boundary Preprocessing](phase_01_data_engineering/DE-007-gaza-boundary-preprocessing.md)
- [DE-008 — OSM Roads Preprocessing](phase_01_data_engineering/DE-008-osm-roads-preprocessing.md)
- [DE-009 — OSM Buildings Preprocessing](phase_01_data_engineering/DE-009-osm-buildings-preprocessing.md)
- [DE-010 — UNOSAT Buildings Damage Preprocessing](phase_01_data_engineering/DE-010-unosat-buildings-preprocessing.md)
- [DE-011 — UNOSAT Roads Damage Preprocessing](phase_01_data_engineering/DE-011-unosat-roads-preprocessing.md)
- [DE-012 — UNEP Debris Preprocessing](phase_01_data_engineering/DE-012-unep-debris-preprocessing.md)
- [DE-013 — WorldPop Population Preprocessing](phase_01_data_engineering/DE-013-worldpop-preprocessing.md)
- [DE-014 — OSM Exploration and Residential Areas Extraction](phase_01_data_engineering/DE-014-residential-areas.md)
- [DE-015 — Critical Facilities Extraction](phase_01_data_engineering/DE-015-critical-facilities.md)
- DE-016 — Comprehensive Building Classification (deferred, [insufficient building-type information](phase_01_data_engineering/DE-014-residential-areas.md#follow-up-decision))
- [DE-017 — Road Length Statistics and UNEP Debris Boundary Sensitivity](phase_01_data_engineering/DE-017-road-length-debris-sensitivity.md)
- [DE-018 — Integrated Spatial Validation](phase_01_data_engineering/DE-018-integrated-spatial-validation.md)
- [DE-019 — Automated Preprocessing Pipeline and GitHub Actions CI](phase_01_data_engineering/DE-019-automated-pipeline-ci.md)
- [DE-020 — Data Dictionary and Final Documentation](phase_01_data_engineering/DE-020-data-documentation.md)
- [DE-021 — Shared Spatial Data Access Layer](phase_01_data_engineering/DE-021-data-access.md)
- [DE-022 — Final Data Engineering Handover](phase_01_data_engineering/DE-022-data-engineering-handover.md)
- [DE-023 — Supplementary Gaza Data Engineering and Access](phase_01_data_engineering/DE-023-supplementary-data-integration.md)

## Phase 03 — MCP, LLM & Backend

- [BE-001 — FastAPI Foundation](phase_03_mcp_llm_backend/BE-001-fastapi-foundation.md)
- [BE-002 — Spatial Data APIs & GeoJSON](phase_03_mcp_llm_backend/BE-002-spatial-data-apis.md)
- [BE-003 — Geographic Filters & Area Selection APIs](phase_03_mcp_llm_backend/BE-003-geographic-filters.md)
- [BE-004 — Statistics, Hotspots & Priority APIs](phase_03_mcp_llm_backend/BE-004-statistics-hotspots-priority.md)
- [BE-005 — LLM & MCP Backend Integration](phase_03_mcp_llm_backend/BE-005-llm-mcp-integration.md)

## Phase 04 — Frontend

- [FE-001 — Streamlit Application Foundation](phase_04_frontend/FE-001-streamlit-foundation.md)
- [FE-002 — Interactive Map & Geographic Filters](phase_04_frontend/FE-002-interactive-map.md)
- [FE-003 — Statistics Dashboard](phase_04_frontend/FE-003-statistics-dashboard.md)
- [FE-004 — Debris Hotspots](phase_04_frontend/FE-004-debris-hotspots.md)
- [FE-005 — Priority Analysis](phase_04_frontend/FE-005-priority-analysis.md)
- [FE-006 — AI Assistant](phase_04_frontend/FE-006-ai-assistant.md)
- [FE-007 — Frontend Integration & Final Testing](phase_04_frontend/FE-007-integration-testing.md)

## Phase 05 — GeoAI Workspace
- [BE-006 — Shared API Contract](phase_05_geoai_workspace/BE-006-shared-api-contract.md)
- [BE-007 — Spatial Visualization Schemas](phase_05_geoai_workspace/BE-007-spatial-visualization-schemas.md)
- [BE-008 — Assistant Endpoint Extension](phase_05_geoai_workspace/BE-008-assistant-endpoint-extension.md)
- [BE-009 — Spatial Result Delivery](phase_05_geoai_workspace/BE-009-spatial-result-delivery.md)
- [BE-010 — Overview Statistics](phase_05_geoai_workspace/BE-010-overview-statistics.md)
- [BE-011 — Sources and Metadata](phase_05_geoai_workspace/BE-011-sources-metadata.md)
- [BE-012 — Response Validation](phase_05_geoai_workspace/BE-012-response-validation.md)
- [BE-013 — API Performance](phase_05_geoai_workspace/BE-013-api-performance.md)
- [BE-014 — Backend Integration Testing](phase_05_geoai_workspace/BE-014-backend-integration-testing.md)
