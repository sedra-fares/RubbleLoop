# Technology stack

| Layer | Agreed tools |
| --- | --- |
| Spatial processing | Python, GeoPandas, Shapely, Pyogrio, PyProj, Rasterio, Pandas, NumPy |
| Configuration | PyYAML for the dataset registry and preprocessing defaults |
| Spatial storage | GeoPackage for vector data and GeoTIFF for raster data |
| Tool access and language | MCP tools and LLM orchestration |
| API and interface | FastAPI, Streamlit, Folium |
| Plots and visual validation | Matplotlib, GeoPandas |
| Testing | pytest, GitHub Actions |
| Environment and collaboration | Python venv, pip, Git, GitHub |

QGIS is used for exploration and reference outputs. Production preprocessing runs in Python and uses local files. MCP, the API and the frontend describe the planned application stack. The LLM provider remains open. See the [DE-005 version record](../tasks/phase_01_data_engineering/DE-005-python-environment.md) for the original versions tested on macOS arm64, the [DE-006 record](../tasks/phase_01_data_engineering/DE-006-data-configuration.md) for the PyYAML pin, and [setup](setup.md) for installation.
