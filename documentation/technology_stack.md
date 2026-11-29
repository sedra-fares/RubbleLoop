# Technology stack

| Layer | Agreed tools |
| --- | --- |
| Spatial processing | Python, GeoPandas, Shapely, Pyogrio, PyProj, Rasterio, Pandas, NumPy |
| Spatial storage | GeoPackage for vector data and GeoTIFF for raster data |
| Tool access and language | MCP tools and LLM orchestration |
| API and interface | FastAPI, Streamlit, Folium |
| Testing | pytest |
| Environment and collaboration | Python venv, pip, Git, GitHub |

QGIS is used for exploration and reference outputs. Production preprocessing runs in Python. The LLM provider and verified dependency versions remain open. See [setup](setup.md) for the planned Python environment.
