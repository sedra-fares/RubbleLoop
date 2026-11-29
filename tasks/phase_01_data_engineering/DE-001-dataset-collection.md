# DE-001 — Dataset Collection

**Status:** Core dataset collection completed. Additional sources depend on gaps identified during analysis planning.

The six inputs were collected before Git initialization and remain in the legacy QGIS workspace. Paths in this record are relative to its `data/raw/` directory. Product and imagery dates identify versions of the data. Acquisition dates for the local copies are unrecorded.

| Source and version | Original local files | Publisher and download |
| --- | --- | --- |
| UNEP Gaza debris estimates, July 2025 (`0725`) | `unep_debris/gaza_debris_0725.gpkg` | [UNEP data record](https://wedocs.unep.org/items/4342e33e-9298-468b-9ac2-edd103dd1395/full), [GeoPackage download](https://wedocs.unep.org/bitstreams/3db48a3f-4a11-4bf1-933d-66bff47a7b9d/download), [assessment](https://wedocs.unep.org/items/b8ea573e-cc92-4ee7-a57c-6d6f65b80143) |
| UNOSAT building damage, 13th update (v1), imagery from 8 July 2025 | `unosat_buildings/_static_unosat_filesystem_4165_OCHA-OPT_027_UNOSAT_GazaStrip_CDA_GDB_08July2025.zip` and extracted `unosat_buildings/UNOSAT_GazaStrip_CDA_08July2025.gdb` | [Product 4165](https://unosat.org/products/4165), [File Geodatabase archive](https://unosat.org/static/unosat_filesystem/4165/OCHA-OPT_027_UNOSAT_GazaStrip_CDA_GDB_08July2025.zip) |
| UNOSAT road damage, imagery from 8 July 2025, GDB v1 | `unosat_roads/_static_unosat_filesystem_4201_CE20231007PSE_UNOSAT_GazaStrip_RoadCDA_20250708_GDB_v1.gdb.zip` and extracted `unosat_roads/CE20231007PSE_UNOSAT_OCHA_GazaStrip_RoadCDA_20250708_GDB_v1.gdb` | [Product 4201](https://unosat.org/products/4201), [File Geodatabase archive](https://unosat.org/static/unosat_filesystem/4201/CE20231007PSE_UNOSAT_GazaStrip_RoadCDA_20250708_GDB_v1.gdb.zip) |
| OSM Israel and Palestine extract, Geofabrik snapshot of 26 November 2026 | `osm/israel-and-palestine-261126-free/israel-and-palestine.gpkg` | [Geofabrik regional downloads](https://download.geofabrik.de/asia/israel-and-palestine/index.html), [dated GeoPackage archive](https://download.geofabrik.de/asia/israel-and-palestine/israel-and-palestine-261126-free.gpkg.zip) |
| Palestine administrative boundaries, OCHA COD-AB via HDX, local Admin 1 version `v01` with `valid_on` 2023-10-19 | `hdx_boundaries/pse_admin_boundaries.geojson.zip` and the extracted `hdx_boundaries/pse_admin_boundaries.geojson/` directory, including `pse_admin1.geojson` | [HDX catalogue and resource downloads](https://data.humdata.org/dataset/cod-ab-pse). Verify the exact historical resource URL. |
| WorldPop Palestine population, 2025 constrained 100 m estimate, R2025A v1 | `worldpop/pse_pop_2025_CN_100m_R2025A_v1.tif` | [WorldPop catalogue](https://hub.worldpop.org/geodata/listing?id=135), [Palestine 2025 file index](https://api.worldpop.org/v3/countries/PSE/files?year=2025) |

### Attribution and provenance

- Credit OpenStreetMap contributors. OSM data is available under the Open Database License. Geofabrik supplied the regional extract. [OpenStreetMap copyright and attribution](https://www.openstreetmap.org/copyright).
- Credit Bondarenko et al. and WorldPop, University of Southampton, for the R2025A v1 constrained population release under CC BY 4.0. Confirm the exact downloaded asset in the source manifest. [Release citation and licence](https://hub.worldpop.org/geodata/listing?id=135).
- Credit UNEP for the debris estimates, UNITAR–UNOSAT for the two damage assessments, and the OCHA COD-AB source credited by HDX for the boundary. Verify the redistribution terms and exact required attribution for each local release before distribution.
- The UNOSAT archive URLs follow the identifiers and filenames preserved in the local downloads. Reconfirm download availability and the correspondence to the local archives. Confirm the exact HDX and WorldPop asset URLs, acquisition dates if recoverable, and SHA-256 digests for the retained inputs and any separately approved copies.

See the [source reference](../../documentation/data_sources.md) for the seven layers derived from these six inputs. Inspect existing OSM land use and points of interest first, then collect additional sources only if needed for residential or facility coverage.
