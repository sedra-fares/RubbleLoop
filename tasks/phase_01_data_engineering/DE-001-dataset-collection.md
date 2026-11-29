# DE-001 — Dataset Collection

**Status:** Core dataset collection completed. Additional sources are conditional.

This work predates Git initialization. The core inputs are held locally in the legacy QGIS workspace under `data/raw/`.

| Source | Available local input |
| --- | --- |
| UNEP debris estimates, July 2025 | `unep_debris/gaza_debris_0725.gpkg` |
| UNOSAT building damage assessment, 8 July 2025 | ZIP archive and extracted `UNOSAT_GazaStrip_CDA_08July2025.gdb` under `unosat_buildings/` |
| UNOSAT road damage assessment, 8 July 2025 | ZIP archive and extracted `CE20231007PSE_UNOSAT_OCHA_GazaStrip_RoadCDA_20250708_GDB_v1.gdb` under `unosat_roads/` |
| OpenStreetMap Israel and Palestine regional extract | `osm/israel-and-palestine-261126-free/israel-and-palestine.gpkg` |
| OCHA administrative boundaries via HDX | `hdx_boundaries/pse_admin_boundaries.geojson.zip` and extracted GeoJSON files |
| WorldPop 2025 population | `worldpop/pse_pop_2025_CN_100m_R2025A_v1.tif` |

The local collection is the output of this task. Download URLs, acquisition dates, licensing details, and original checksums remain to be documented. Additional sources depend on gaps found when assessing coverage and suitability for the intended analysis. See the [project overview](../../documentation/project_overview.md).
