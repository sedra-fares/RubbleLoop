# Processed data dictionary

Use the nine vector layers in `data/processed/rubble_loop.gpkg` and the population band in `data/processed/worldpop_gaza_2025.tif`. Names, storage types, CRS and counts below describe the approved files. The [dataset registry](../config/datasets.yaml) provides paths and source layers, and the [source register](data_sources.md) gives release dates and attribution. Acquisition dates of the local copies were unrecorded.

## Conventions for analysis and backend use

- Use temporary XY copies in **EPSG:32636** (WGS 84 / UTM zone 36N) for planar measurements in metres and square metres. Use the horizontal component of compound CRSs and preserve the native geometry and Z in storage. Keep the WorldPop grid native for pixel-based analysis.
- Preserve SQL `NULL`, blank OSM text and raster NoData. Report unknowns separately from known zeros and areas outside source coverage.
- Field types below are the declarations stored in the GeoPackage. `SMALLINT`, `MEDIUMINT` and `INTEGER` correspond here to 16-, 32- and 64-bit integer fields. Readers may expose a nullable integer column as floating point.
- Every vector table has a GeoPackage-managed `fid` (`INTEGER` primary key) and `geom` (geometry listed below). Use the stated source key for comparisons and joins. UNEP preserves its original FID in `fid`. UNOSAT preserves each source FID as an explicit `OBJECTID` column. Facilities add separate provenance columns.

## Layer inventory

| Processed layer | Purpose and source | Native CRS and geometry | Features | Source key |
| --- | --- | --- | ---: | --- |
| `gaza_boundary` | Study mask, OCHA COD-AB via HDX `pse_admin1`, v01 valid on 2023-10-19 | EPSG:4326, Polygon | 1 | `adm1_pcode` |
| `osm_roads_gaza` | Mapped roads and paths, Geofabrik OSM 2026-11-26, `gis_osm_roads_free` | OGC:CRS84, MultiLineString | 15,547 | `osm_id` |
| `osm_buildings_gaza` | Building footprints, same OSM snapshot, `gis_osm_buildings_a_free` | OGC:CRS84, MultiPolygon | 184,523 | `osm_id` |
| `unosat_buildings_gaza` | Assessed damage sites, UNOSAT 4165, `Damage_Sites_GazaStrip_20250708`, imagery 2025-07-08 | EPSG:9707 (WGS 84 + EGM96 height), Point Z | 192,851 | `OBJECTID` |
| `unosat_roads_gaza` | Assessed road segments, UNOSAT 4201, `UNOSAT_Gaza_RoadCDA_OCHA_Road_Assessment_20250708`, imagery 2025-07-08 | EPSG:3857, MultiLineString Z | 62,471 | `OBJECTID` |
| `unep_debris_gaza` | Estimated debris per hexagon, UNEP `gaza_debris_0725`, July 2025 estimate | EPSG:32636, MultiPolygon | 6,939 | `fid` |
| `residential_areas_gaza` | Explicitly mapped residential land use, Geofabrik OSM 2026-11-26, `gis_osm_landuse_a_free` | OGC:CRS84, MultiPolygon | 22 | `osm_id` |
| `critical_facility_points_gaza` | Mapped healthcare and education POI points, same OSM snapshot, `gis_osm_pois_free` | OGC:CRS84, Point | 585 | `(source_layer, source_fid)` |
| `critical_facility_polygons_gaza` | Mapped healthcare and education areas and explicitly typed buildings, same OSM snapshot, `gis_osm_pois_a_free` and `gis_osm_buildings_a_free` | OGC:CRS84, MultiPolygon | 1,055 | `(source_layer, source_fid)` |

## Gaza boundary

All attributes come from the source. `adm1_pcode = 'PS02'` selects Gaza. Use this polygon as the study mask. Lower-level boundaries and reporting joins require separate verification.

| Fields | Storage | Meaning |
| --- | --- | --- |
| `adm1_name`, `adm1_name1`, `adm1_name2`, `adm1_name3` | TEXT | Admin 1 name and alternate name slots |
| `adm0_name`, `adm0_name1`, `adm0_name2`, `adm0_name3` | TEXT | Admin 0 name and alternate name slots |
| `adm1_pcode`, `adm0_pcode` | TEXT | Administrative place codes, `PS02` for Gaza and `PS` for State of Palestine |
| `valid_on`, `valid_to` | DATETIME, TEXT | Source validity dates. `valid_to` is null in this record. |
| `version` | TEXT | Source edition, `v01` |
| `lang`, `lang1`, `lang2`, `lang3` | TEXT | Language codes associated with the name slots. The primary value is `en` and alternate language slots are null. |
| `area_sqkm` | REAL | Publisher-reported area, approximately 365.013278 km² |
| `center_lat`, `center_lon` | REAL | Source centre coordinates in degrees. The method that produced them is unverified. |

## OpenStreetMap roads, buildings and residential land use

The three layers retain source fields. For each, `osm_id` (TEXT) is the source OSM identifier, `code` (MEDIUMINT) and `fclass` (TEXT) are Geofabrik's numeric and readable feature classes, and `name` (TEXT) is the mapped name. Names and other optional tags may be blank or null. The same numeric OSM ID can occur across different object types. [Geofabrik field and class reference](https://download-ext2.geofabrik.de/osm-data-in-gis-formats-free.pdf#page=3)

| Layer | Additional source fields and class values |
| --- | --- |
| Roads | `ref` (TEXT) is the route reference. `oneway` (TEXT) uses `F` for forward, `T` for reverse and `B` for both relative to the source geometry. `maxspeed` (MEDIUMINT) stores the mapped limit in km/h. Treat a retained zero as no usable speed value. `layer` (MEDIUMINT) is relative stacking order. `bridge` and `tunnel` (TEXT) use `T` and `F`. |
| Buildings | `type` (TEXT) is the source building tag. All rows carry `1500` / `building` as the generic feature class. |
| Residential land use | All rows carry `7203` / `residential`. There are no additional fields beyond the shared attributes. |

Observed road classes in the approved file:

- Major roads and links. `5112` trunk, `5113` primary, `5114` secondary, `5115` tertiary, `5132` trunk_link, `5134` secondary_link and `5135` tertiary_link.
- Local roads and tracks. `5121` unclassified, `5122` residential, `5123` living_street, `5141` service, `5142` track, `5143` track_grade1, `5145` track_grade3, `5146` track_grade4 and `5147` track_grade5.
- Other classes. `5124` pedestrian, `5153` footway, `5154` path, `5155` steps and `5199` unknown.

The road layer includes paths and mapped tags. The output has no verified passability or routing topology. Use footprints for map context and area measurements. **95.70%** have no explicit type, and nonempty tags such as greenhouse, `ruins` and `public` cannot support comprehensive functional classification. Leave unclassified footprints unclassified. The residential polygons cover about **1.51%** of Gaza (5.514889 km² of mapped union area) and provide supplementary context. They cannot establish total residential coverage or serve as a standalone priority indicator. DE-016 remains deferred. [DE-014 exploration and follow-up](../tasks/phase_01_data_engineering/DE-014-residential-areas.md#follow-up-decision)

## UNOSAT building damage

Use `Main_Damage_Site_Class_13` to group the July 2025 observations. Values are **1** destroyed, **2** severe, **3** moderate, **4** possible damage, **6** no visible damage and **11** possible damage from adjacent impact or debris. This field has no nulls in the current output. The 192,851 site records include 39 code-6 sites. The publisher's total of 192,812 counts damaged structures. Damage categories describe visible evidence and cannot establish structural safety, occupancy or housing-unit totals. The point Z is preserved in EGM96 height coordinates (metres). [Historical class evidence](../tasks/phase_01_data_engineering/DE-002-qgis-inventory.md#unosat-assessments) · [UNOSAT assessment 4165](https://unosat.org/products/4165)

| Fields | Storage | Meaning |
| --- | --- | --- |
| `OBJECTID` | INTEGER | Native File Geodatabase FID, written by Python as a column |
| `SiteID` | SMALLINT | Source site identifier. Use `OBJECTID` for unique joins. |
| `SensorDate`, `SensorDate_2`–`SensorDate_13` | DATETIME | Imagery dates by assessment round |
| `SensorID`, `SensorID_2`–`SensorID_13` | MEDIUMINT | Source sensor identifiers by round |
| `ConfidenceID`, `ConfidenceID_2`–`ConfidenceID_13` | SMALLINT | Source confidence codes by round |
| `Main_Damage_Site_Class`, `Main_Damage_Site_Class_2`–`Main_Damage_Site_Class_13` | SMALLINT | Source damage classes by round. The class legend above applies to round 13. |
| `Damage_Status_2`–`Damage_Status_13`, `Grouped_Damage_Classes`, `FieldValidation` | SMALLINT | Source status, grouped class and field-validation codes. Their value mappings remain unverified. |
| `Notes`, `Territory`, `Governorate`, `Municipality`, `Neighborhood`, `EventCode` | TEXT | Source notes, place labels and event code |

Nulls in source fields stay null. Sensor and confidence code lookups remain unverified.

## UNOSAT road damage

Use `Classification3` for July 2025 groups. Codes are **1** destroyed, **2** severely affected, **3** moderately affected, **4** obstacles and **5** no visible damage. The **13,337 NULL** records remain unknown. Damage classes cannot establish road passability. All stored Z values are zero and the source declares no vertical datum. Calculate clipped XY length in EPSG:32636. Summed feature lengths can include overlapping segments. [Source code evidence](../tasks/phase_01_data_engineering/DE-002-qgis-inventory.md#unosat-assessments) · [DE-017 length reconciliation](../tasks/phase_01_data_engineering/DE-017-road-length-debris-sensitivity.md)

| Fields | Storage | Meaning |
| --- | --- | --- |
| `OBJECTID` | INTEGER | Native File Geodatabase FID, written by Python as a column |
| `RoadType`, `Governorate`, `Notes`, `EventCode` | TEXT | Source road type, place label, notes and event code |
| `SensorDate`, `SensorDate2`, `SensorDate3` | DATETIME | Source imagery dates |
| `SensorID`, `SensorID2`, `SensorID3` | MEDIUMINT | Source sensor identifiers. Code lookup remains unverified. |
| `Classification`, `Classification1`, `Classification2`, `Classification3` | SMALLINT | Source road classifications. Use the verified legend above for `Classification3`. |
| `DamageStatus`, `DamageStatus3` | SMALLINT | Source status codes. Value mappings remain unverified. |
| `Field` | MEDIUMINT | Source field with undocumented meaning |
| `Length_km`, `Length_m` | REAL | Source length in kilometres and metres, respectively. Values are retained after clipping. |
| `Shape_Length` | REAL | Source geometry-length field. Measurement method and units remain unverified. |

## UNEP debris estimates

`debris_0725` (REAL) is the original July 2025 estimate in metric tonnes per hexagon. There are 5,542 known estimates and 1,397 null estimates. Keep nulls distinct from valid zero values (none occur here) and from the 3.501648 km² outside cell coverage. Partial cells retain their full source estimates. Summing the clipped layer therefore includes an unknown share of debris outside Gaza. The alternative calculations in DE-017 quantify sensitivity under different assumptions. [DE-012 preprocessing](../tasks/phase_01_data_engineering/DE-012-unep-debris-preprocessing.md) · [DE-017 sensitivity](../tasks/phase_01_data_engineering/DE-017-road-length-debris-sensitivity.md)

## Critical facility representations

Both outputs retain `osm_id` (TEXT), `code` (MEDIUMINT), `fclass` and `name` (TEXT) from the source. The polygon layer also retains `type` (TEXT) for typed buildings. POI polygons have null `type` because their source has no such field. Blank or null names remain missing. POI codes are `2081` university, `2082` school, `2083` kindergarten, `2084` college, `2101` pharmacy, `2110` hospital, `2111` clinic and `2120` doctors. Typed footprints retain `1500` / `building` in the generic class fields.

| Python-added field | Storage | Meaning |
| --- | --- | --- |
| `source_layer` | TEXT | Original GeoPackage layer name |
| `source_fid` | INTEGER | Original FID within that layer. Pair with `source_layer` for a unique representation key in this snapshot. |
| `representation` | TEXT | `poi_point`, `poi_polygon` or `building_polygon` |
| `facility_type` | TEXT | Selected source tag from POI `fclass` or building `type` |
| `facility_category` | TEXT | `healthcare` for hospital, clinic, doctors or pharmacy. `education` for school, kindergarten, college or university. |

The 1,640 rows comprise 585 points, 453 POI polygons and 602 building polygons. One facility can have several representations, including multiple buildings on a campus. There is no verified unique facility count. Mapped locations can be incomplete and give no evidence of operation or access. [DE-015 provenance and overlap review](../tasks/phase_01_data_engineering/DE-015-critical-facilities.md)

## WorldPop population raster

`data/processed/worldpop_gaza_2025.tif` is the masked WorldPop 2025 constrained R2025A v1 population count raster in **EPSG:4326**, **420 × 450 pixels** (width × height). Its north-up native grid has 0.00083333333° pixels, nominally 100 m at the equator. Band 1 is **Float32** in estimated people per pixel. There is no feature ID. Use row and column within this grid with the affine transform to locate a cell. Python retains source values on the native grid, masks by pixel centre and stores the original NoData value `-99999` with lossless LZW compression.

Of 189,000 pixels, 43,593 are valid (including 603 valid zeros) and 145,407 are NoData. Exclude NoData when aggregating. The southern 7.95 m² source gap remains uncovered. The values are modelled counts for 2025, with no verification of current population or displacement. [WorldPop release and units](https://hub.worldpop.org/geodata/listing?id=135) · [DE-013 grid and mask checks](../tasks/phase_01_data_engineering/DE-013-worldpop-preprocessing.md)
