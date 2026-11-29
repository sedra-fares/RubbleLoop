# RubbleLoop

RubbleLoop is a university project for spatial decision support in debris management and reconstruction in Gaza. It will combine debris estimates, building and road damage, population, residential areas, and critical facilities to provide maps, spatial statistics, and natural-language answers.

The planned workflow validates Python-processed spatial datasets before a shared data access layer serves the analysis engine. FastAPI will expose maps and statistics to Streamlit and Folium. Natural-language requests will use MCP tools to call the same analysis functions. See the [architecture](documentation/architecture.md).

| Team member | Responsibility |
| --- | --- |
| Sidra | Data engineering and frontend |
| Aya | Spatial analysis |
| Lana | MCP, LLM, and backend |
| All members | Final integration and testing |

This repository currently contains the project foundation. The legacy QGIS workspace and datasets are kept separately. See the [data sources](documentation/data_sources.md) and [limitations](documentation/limitations.md) for input coverage and interpretation. The task workflow links to the collection, exploration, and preprocessing records. See the [project overview](documentation/project_overview.md), [setup](documentation/setup.md), [project structure](documentation/project_structure.md), [technology stack](documentation/technology_stack.md), [decisions](documentation/important_decisions.md), and [task workflow](tasks/README.md).
