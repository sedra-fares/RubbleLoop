# DE-002 — Initial QGIS Inventory and Exploration

**Status:** Initial QGIS inventory and exploration completed. A reproducible Python inventory is pending.

The 28 November 2026 coverage review was an earlier stage than the vector results reported in the 29 November planning debrief. The standalone earlier inventory was unavailable for this update. This record uses the earlier details retained in the debrief and enrichment request and identifies additional findings from read-only inspection of legacy source files and the saved project. See the [collection record](DE-001-dataset-collection.md) for versions and the [reference preprocessing record](DE-003-qgis-reference-preprocessing.md) for later results.

### Original layers

Read-only inspection confirmed the six vector schemas and counts and the raster dimensions. Detailed fields and interpretation follow below.

| Source layer | Geometry and CRS | Original size |
| --- | --- | ---: |
| OSM `gis_osm_roads_free` | LineString, WGS 84 (OGC:CRS84) | 535,115 |
| OSM `gis_osm_buildings_a_free` | MultiPolygon, WGS 84 (OGC:CRS84) | 1,023,059 |
| UNOSAT `Damage_Sites_GazaStrip_20250708` | Point Z, WGS 84 horizontal with EGM96 heights | 192,851 |
| UNOSAT `UNOSAT_Gaza_RoadCDA_OCHA_Road_Assessment_20250708` | MultiLineString Z, EPSG:3857 | 62,476 |
| UNEP `gaza_debris_0725` | Polygon, EPSG:32636 | 6,939 |
| OCHA `pse_admin1` | Polygon, WGS 84 (EPSG:4326) | 2 |
| WorldPop `pse_pop_2025_CN_100m_R2025A_v1.tif`, band 1 | Raster, EPSG:4326 | 1,627 × 1,599 |

### OSM roads and buildings

The regional extract extends beyond the Gaza study boundary. Road fields include `osm_id`, `fclass`, `name`, `ref`, `oneway`, `maxspeed`, `layer`, `bridge`, and `tunnel`. In the raw layer, 422,141 names and 514,072 references are empty strings. Building fields include `osm_id`, `fclass`, `name`, and `type`. There are 1,010,227 empty names and 942,300 empty types. These counts were checked locally. Road speed is a tagged attribute and should not be inferred from missing classifications. Source coordinates are angular, so calculate clipped road length in metres and footprints in square metres after suitable metric reprojection. A mapped footprint does not establish residential use.

### UNOSAT assessments

The building layer stores damage sites with `SiteID`, per-round imagery dates and sensor and confidence fields, and `Main_Damage_Site_Class_13` for the July 2025 round. The saved QGIS style and GeoPackage counts show the following categories.

| Code | Building classification | Local reference records |
| --- | --- | ---: |
| 1 | Destroyed | 102,067 |
| 2 | Severe damage | 17,421 |
| 3 | Moderate damage | 41,895 |
| 4 | Possible damage | 28,649 |
| 6 | No visible damage | 39 |
| 11 | Possible damage from adjacent impact or debris | 2,780 |

These 192,851 local sites include the 39 with no visible damage. The publisher reports 192,812 damaged structures, with the two possible-damage classes represented together as 31,429. Site records, damaged-structure totals, and housing-unit estimates are distinct measures. The stored QGIS classification includes a fallback category. Read-only queries found no null values in this class field in either the source or reference. [UNOSAT assessment map](https://unosat.org/static/unosat_filesystem/4165/OCHA-OPT-027_UNOSAT_A3_Gaza_Strip_OPT_CDA_08072025.pdf).

The road layer includes `RoadType`, `SensorDate3`, `Classification3`, `DamageStatus3`, `Governorate`, `Length_m`, and `Length_km`. The local File Geodatabase assigns `Classification3` to the `RoadDamage_2` domain. Codes 1 through 5 are destroyed, severely affected, moderately affected, obstacles, and no visible damage, respectively. Read-only inspection confirmed the debrief’s 13,342 source records with a null class. A missing class is unknown. Stored source length fields should not be treated as lengths of clipped geometries. Both assessments describe satellite-observed damage in Gaza and cannot determine structural safety or road passability.

### UNEP debris

`debris_0725` stores estimated metric tonnes per cell. The earlier inventory result retained in the request is 5,542 known estimates, 1,397 nulls, and an original known sum of 54,720,544.34 tonnes. A read-only calculation on the source GeoPackage reproduced these values at the stated precision and found no zero or negative estimates. For known values, the local minimum was 0.900607 tonnes, maximum 256,575.558619, mean 9,873.790029, median 3,746.648160, and sample standard deviation 14,454.213945 tonnes. A separate population-standard-deviation calculation gives 14,452.909825 tonnes. Coverage gaps and unknown estimates limit spatial totals. See the [limitations](../../documentation/limitations.md).

### OCHA boundary

The local Admin 1 file contains Gaza Strip (`PS02`) and West Bank (`PS01`). QGIS applies `adm1_pcode = 'PS02'` to retain one study polygon. Relevant fields include `adm1_name`, `adm1_pcode`, `version`, `valid_on`, `valid_to`, and `area_sqkm`. The Gaza record has version `v01`, `valid_on` 2023-10-19, null `valid_to`, and a source area attribute of 365.01327829 km². Lower-level boundaries and identifiers remain to be validated for governorate-level reporting.

### WorldPop

The source is a single-band Float32 constrained population-count raster with NoData `-99999`, LZW compression, and nominal 100 m cells (about 0.00083333333° in each axis). Band values are modelled people per cell. The debrief reports 305,701 valid source pixels and a sum of 5,540,459.997911571 estimated people. Coverage extends only to the native grid edge, about 3 m short of the southernmost Gaza boundary. See the [reference record](DE-003-qgis-reference-preprocessing.md) for grid alignment and boundary sensitivity.

### Saved QGIS project and next verification

The local `data/raw/checking.qgz` references the prepared vectors and raster beside the filtered Admin 1 boundary. Its saved renderers are single-symbol for OSM roads, OSM buildings, UNEP, UNOSAT roads, and OCHA. UNOSAT buildings are categorized by `Main_Damage_Site_Class_13`, and WorldPop uses single-band grayscale on band 1. Earlier exploratory styles beyond the available snapshot remain unverified.

The reproducible Python inventory should record source paths, field schemas and domains, geometry, CRS, extents, counts, missing values, units, and checksums. The older PostGIS proposal was superseded by Python preprocessing and file-based GeoPackage and GeoTIFF outputs.
