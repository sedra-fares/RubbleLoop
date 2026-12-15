# RubbleLoop

RubbleLoop is a university project for spatial decision support in debris management and reconstruction in Gaza. It combines configured debris estimates, building and road damage, population, residential areas, and critical facilities to provide maps, spatial statistics, and natural-language answers.

The Python pipeline produces nine validated GeoPackage layers and a WorldPop GeoTIFF for the current Gaza snapshot. The repository includes shared data access, spatial analysis, FastAPI endpoints, MCP tools, an LLM assistant, and a Streamlit/Folium interface. See the [architecture](documentation/architecture.md).

| Team member | Responsibility |
| --- | --- |
| Sidra | Data engineering |
| Aya | Spatial analysis |
| Lana | MCP, LLM |
| Omar | frontend, and backend |
| All members | Final integration and testing |

The shared spatial files live in ignored local directories, and the legacy QGIS workspace is kept separately. DE-016 comprehensive building classification remains deferred because the source coverage is insufficient.

- Choose layers, fields, and measurement CRS in the [data dictionary](documentation/data_dictionary.md).
- Reproduce outputs and locate reports in the [pipeline guide](documentation/data_pipeline.md). Review the results and warnings in [quality assurance](documentation/quality_assurance.md).
- Check provenance, reuse terms and interpretation in the [data sources](documentation/data_sources.md) and [limitations](documentation/limitations.md).
- Find [setup](documentation/setup.md), [project structure](documentation/project_structure.md), [technology stack](documentation/technology_stack.md), [decisions](documentation/important_decisions.md), the [project overview](documentation/project_overview.md), and the [task index](tasks/README.md).

## Run the integrated application

With the project environment activated and approved local datasets available,
start the backend and frontend in separate terminals from the repository root:

```sh
python -m uvicorn rubbleloop.backend.main:app --reload
```

```sh
python -m streamlit run frontend/app.py
```

Open http://localhost:8501 for the application and http://127.0.0.1:8000/docs
for the API documentation. See the [frontend guide](documentation/frontend.md)
for all six modules and the [assistant configuration](documentation/backend_api.md#configuration).

For local integration checks with the backend running:

```sh
python -m scripts.check_integration
```

The checker uses read-only API requests and does not submit a Gemini question.
See the [integration checklist](documentation/frontend.md#integration-validation-fe-007)
for regression testing and browser/provider checks. This is a local university
project; results are exploratory, not operational safety advice.
