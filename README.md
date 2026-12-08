# RubbleLoop

RubbleLoop is a university project for spatial decision support in debris management and reconstruction in Gaza. It will combine debris estimates, building and road damage, population, residential areas, and critical facilities to provide maps, spatial statistics, and natural-language answers.

The Python pipeline produces nine validated GeoPackage layers and a WorldPop GeoTIFF for the current Gaza snapshot. The next phase will build shared data access and spatial analysis, followed by FastAPI, Streamlit and Folium interfaces and MCP tools. See the [architecture](documentation/architecture.md).

| Team member | Responsibility |
| --- | --- |
| Sidra | Data engineering and frontend |
| Aya | Spatial analysis |
| Lana | MCP, LLM |
| Omar | frontend, and backend |
| All members | Final integration and testing |

The shared spatial files live in ignored local directories, and the legacy QGIS workspace is kept separately. DE-016 comprehensive building classification remains deferred because the source coverage is insufficient.

- Choose layers, fields, and measurement CRS in the [data dictionary](documentation/data_dictionary.md).
- Reproduce outputs and locate reports in the [pipeline guide](documentation/data_pipeline.md). Review the results and warnings in [quality assurance](documentation/quality_assurance.md).
- Check provenance, reuse terms and interpretation in the [data sources](documentation/data_sources.md) and [limitations](documentation/limitations.md).
- Find [setup](documentation/setup.md), [project structure](documentation/project_structure.md), [technology stack](documentation/technology_stack.md), [decisions](documentation/important_decisions.md), the [project overview](documentation/project_overview.md), and the [task index](tasks/README.md).
