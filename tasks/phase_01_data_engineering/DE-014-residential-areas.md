# DE-014 — OSM Exploration and Residential Areas Extraction

- Branch: `task/DE-014-residential-areas`
- Date: 2026-12-02
- Status: Implementation and validation complete. Pull request review pending.
- Pull request: [DE-014 — OSM Exploration and Residential Areas Extraction (#11)](https://github.com/sedra-fares/RubbleLoop/pull/11)

Verified the [DE-013 merge](https://github.com/sedra-fares/RubbleLoop/pull/10) and branched from updated `main` at `924621a`.

## Exploration findings for DE-015 and DE-016

The configured Geofabrik snapshot (26 November 2026) contains 20 OSM layers. Gaza counts below use the saved boundary, a bounding-box read prefilter, and an exact intersection check. Boundary touches are included in exploration counts. Counts describe features, including repeated IDs and point/polygon representations. They should not be added across layers to estimate distinct facilities.

| Category | Evidence in Gaza |
| --- | --- |
| Residential | 22 land-use polygons with `fclass=residential`. Typed buildings include 618 apartments, 437 residential, 204 houses and four detached. |
| Healthcare | POI points/polygons include hospital (15/42), clinic (59/30), pharmacy (331/73), doctors (33/9) and dentist (20/4). The building layer has 50 footprints typed hospital. |
| Education | POI points/polygons include school (83/256), kindergarten (44/23), college (17/10) and university (3/10). Building types include school (503), university (35), college (12) and kindergarten (2). |
| Commercial | Land use includes 16 commercial and two retail polygons. Building types include commercial (41), retail (10), office (4) and supermarket (1). POIs include supermarkets, markets, malls, banks, restaurants and shops. |
| Industrial | 55 industrial land-use polygons and 472 industrial building footprints. Related building types include warehouse (5). Wastewater plants appear as POI points/polygons (7/11). |
| Public facilities | POI points/polygons include public building (2/27), town hall (7/16), police (9/4), courthouse (6/4), community centre (72/10) and library (19/9). A fire station appears as a point. The building layer has 62 footprints typed public. Worship has separate point and polygon layers. |

All 184,523 building footprints have the generic `fclass=building`. Of those, 176,581 (95.70%) lack an explicit type. The source encodes these as empty strings and has zero null `type` values. The 7,942 nonempty types include 4,551 greenhouses and categories such as `ruins`, `construction`, and `public` that cannot establish a building's specific function. Unclassified footprints must not be assumed to be residential.

## Follow-up decision

**DE-015 — Critical facilities extraction** will use the available POI points, POI polygons, and explicitly typed facility buildings. The point layer has seven repeated-ID rows after the first occurrence, and the polygon layer has two. Check repeated IDs, names, and spatial matches across representations before counting facilities. A mapped facility still needs independent verification of its current operation.

**DE-016 — Comprehensive building classification** is deferred because the existing OSM extract provides insufficient evidence for reliable building function across Gaza. Keep source tags as recorded and leave unclassified footprints unclassified.

## Extraction and validation

Read `gis_osm_landuse_a_free` from the configured OSM GeoPackage and selected exactly `fclass=residential`. Clipped to the saved Gaza boundary using the shared polygon clip, kept polygon components and source IDs and attributes, and wrote `residential_areas_gaza` alongside the six existing GeoPackage layers. The output retains OGC:CRS84. Buildings provide visual context only.

| Check | Result |
| --- | --- |
| Land-use features intersecting Gaza, all classes | 699 |
| Filtered raw residential polygons intersecting Gaza | 22 |
| Saved residential polygons | 22 valid MultiPolygons, all exactly covered by Gaza |
| Partially clipped / excluded among filtered intersections | 0 / 0 |
| Comparison with filtered raw | All 22 IDs, geometries and attributes match. No separate QGIS reference exists. |
| Summed polygon area in EPSG:32636 | 5.517776 km² |
| Total area as polygon union in EPSG:32636 | **5.514889 km²**, about 1.51% of the boundary area |

The union avoids double-counting polygon overlaps. Explicit residential land-use polygons cover only 1.51% of Gaza. They show mapped residential land use, and homes can lie outside them. Use the layer as supplementary context. Its sparse coverage makes it unsuitable as a reliable standalone priority indicator. No additional data were downloaded.

## Reproduce and inspect

```sh
source .venv/bin/activate
python scripts/inspect_osm.py .
python -m rubbleloop.preprocessing.residential_areas .
python scripts/plot_spatial_validation.py . --residential
python -m pytest -q
python -m pip check
python -c "import pyogrio; print(pyogrio.list_layers('data/processed/rubble_loop.gpkg'))"
```

The plot command produces `de014-residential-areas.png` and `de014-residential-areas-zoom.png` in `data/outputs/validation/`. Their panels show the filtered raw land use, the saved output, and an overlay with OSM building footprints. All 76 tests passed, including three new cases for explicit tags, validation, and the clipped GeoPackage round-trip. Pip check found no broken requirements.

## Full raw schema and Gaza counts

All layers use OGC:CRS84. Unmarked attributes below are text fields. The native GeoPackage feature ID and geometry column are separate from the attribute schema. The following output is reproducible with the inventory command above. `<empty>` denotes an empty string, and `<null>` would denote a null.

| Raw layer | Geometry | Regional features | Attribute schema (in field order) |
| --- | --- | ---: | --- |
| `gis_osm_traffic_free` | Point | 52,096 | osm_id, code (int32), fclass, name, calming |
| `gis_osm_transport_free` | Point | 31,983 | osm_id, code (int32), fclass, name |
| `gis_osm_places_free` | Point | 3,008 | osm_id, code (int32), fclass, population (int32), name |
| `gis_osm_pois_free` | Point | 60,701 | osm_id, code (int32), fclass, name |
| `gis_osm_natural_free` | Point | 19,845 | osm_id, code (int32), fclass, name |
| `gis_osm_pofw_free` | Point | 1,952 | osm_id, code (int32), fclass, name |
| `gis_osm_roads_free` | LineString | 535,115 | osm_id, code (int32), fclass, name, ref, oneway, maxspeed (int32), layer (int32), bridge, tunnel |
| `gis_osm_waterways_free` | LineString | 19,859 | osm_id, code (int32), fclass, width (int32), name |
| `gis_osm_railways_free` | LineString | 2,633 | osm_id, code (int32), fclass, name, layer (int32), bridge, tunnel |
| `gis_osm_pois_a_free` | MultiPolygon | 50,397 | osm_id, code (int32), fclass, name |
| `gis_osm_landuse_a_free` | MultiPolygon | 73,366 | osm_id, code (int32), fclass, name |
| `gis_osm_pofw_a_free` | MultiPolygon | 3,983 | osm_id, code (int32), fclass, name |
| `gis_osm_buildings_a_free` | MultiPolygon | 1,023,059 | osm_id, code (int32), fclass, name, type |
| `gis_osm_traffic_a_free` | MultiPolygon | 12,855 | osm_id, code (int32), fclass, name, calming |
| `gis_osm_natural_a_free` | MultiPolygon | 330 | osm_id, code (int32), fclass, name |
| `gis_osm_places_a_free` | MultiPolygon | 1,628 | osm_id, code (int32), fclass, population (int32), name |
| `gis_osm_water_a_free` | MultiPolygon | 4,401 | osm_id, code (int32), fclass, name |
| `gis_osm_transport_a_free` | MultiPolygon | 399 | osm_id, code (int32), fclass, name |
| `gis_osm_protected_areas_a_free` | MultiPolygon | 357 | osm_id, code (int32), fclass |
| `gis_osm_adminareas_a_free` | MultiPolygon | 453 | osm_id, code (int32), fclass, name |

- **buildings_a** (184,523 features, 0 repeated-ID rows after the first)
  - `fclass` — `building` 184,523
  - `type` — `<empty>` 176,581, `greenhouse` 4,551, `apartments` 618, `ruins` 509, `school` 503, `industrial` 472, `residential` 437, `house` 204, `demolished` 164, `mosque` 109, `construction` 74, `public` 62, `hospital` 50, `commercial` 41, `university` 35, `roof` 24, `college` 12, `retail` 10, `tank` 10, `hotel` 9, `shed` 7, `service` 6, `warehouse` 5, `hangar` 5, `office` 4, `detached` 4, `garage` 2, `church` 2, `kindergarten` 2, `demo` 2, `sports_centre` 1, `farm` 1, `farm_auxiliary` 1, `supermarket` 1, `hut` 1, `grandstand` 1, `destroyed` 1, `religious` 1, `bakehouse` 1

- **landuse_a** (699 features, 0 repeated-ID rows after the first)
  - `fclass` — `orchard` 275, `farmland` 118, `industrial` 55, `park` 50, `cemetery` 36, `grass` 26, `residential` 22, `scrub` 22, `meadow` 18, `commercial` 16, `forest` 15, `farmyard` 12, `allotments` 9, `landfill` 8, `military` 8, `quarry` 7, `retail` 2

- **pois** (3,402 features, 7 repeated-ID rows after the first)
  - `fclass` — `waste_basket` 610, `pharmacy` 331, `supermarket` 286, `guesthouse` 197, `restaurant` 142, `sports_shop` 95, `school` 83, `convenience` 78, `community_centre` 72, `drinking_water` 63, `bakery` 60, `clinic` 59, `attraction` 57, `clothes` 56, `viewpoint` 53, `water_well` 49, `monument` 45, `kindergarten` 44, `chalet` 43, `hairdresser` 41, `tower` 38, `cafe` 38, `caravan_site` 35, `doctors` 33, `fast_food` 33, `doityourself` 33, `bank` 32, `hotel` 27, `furniture_shop` 26, `car_rental` 26, `memorial` 26, `greengrocer` 24, `mobile_phone_shop` 24, `computer_shop` 23, `butcher` 22, `artwork` 22, `camp_site` 21, `bookshop` 20, `dentist` 20, `library` 19, `department_store` 19, `ruins` 18, `college` 17, `playground` 17, `fitness_centre` 17, `chemist` 15, `hospital` 15, `car_dealership` 15, `shoe_shop` 14, `beauty_shop` 13, `gift_shop` 13, `castle` 12, `recycling` 12, `florist` 10, `hostel` 10, `police` 9, `atm` 9, `post_office` 8, `car_wash` 8, `picnic_site` 8, `wastewater_plant` 7, `town_hall` 7, `optician` 7, `sports_centre` 6, `pub` 6, `mall` 6, `beverages` 6, `courthouse` 6, `tourist_info` 5, `museum` 5, `kiosk` 5, `water_tower` 5, `jeweller` 4, `laundry` 4, `travel_agent` 4, `telephone` 4, `nightclub` 4, `university` 3, `motel` 3, `outdoor_shop` 3, `veterinary` 3, `park` 3, `bench` 3, `pitch` 2, `bicycle_shop` 2, `public_building` 2, `toy_shop` 2, `food_court` 2, `bar` 2, `marketplace` 2, `nursing_home` 2, `arts_centre` 1, `biergarten` 1, `car_sharing` 1, `vending_machine` 1, `theatre` 1, `fire_station` 1, `newsagent` 1, `cinema` 1, `fountain` 1, `stationery` 1, `post_box` 1, `wilderness_hut` 1

- **pois_a** (1,564 features, 2 repeated-ID rows after the first)
  - `fclass` — `school` 256, `pitch` 252, `ruins` 164, `guesthouse` 135, `swimming_pool` 93, `pharmacy` 73, `park` 49, `hospital` 42, `supermarket` 40, `graveyard` 36, `clinic` 30, `public_building` 27, `kindergarten` 23, `hotel` 21, `sports_centre` 20, `restaurant` 20, `attraction` 19, `bank` 16, `town_hall` 16, `greengrocer` 15, `wastewater_plant` 11, `college` 10, `community_centre` 10, `marketplace` 10, `university` 10, `doctors` 9, `library` 9, `convenience` 8, `playground` 7, `water_tower` 6, `stadium` 6, `caravan_site` 6, `bakery` 5, `chalet` 5, `cafe` 5, `furniture_shop` 5, `clothes` 5, `doityourself` 4, `police` 4, `butcher` 4, `tower` 4, `shelter` 4, `dentist` 4, `courthouse` 4, `car_rental` 3, `computer_shop` 3, `museum` 3, `fitness_centre` 3, `fast_food` 3, `post_office` 2, `embassy` 2, `department_store` 2, `monument` 2, `nightclub` 2, `theatre` 2, `viewpoint` 2, `drinking_water` 2, `atm` 2, `mall` 2, `fountain` 2, `archaeological` 2, `mobile_phone_shop` 2, `theme_park` 1, `cinema` 1, `arts_centre` 1, `car_wash` 1, `car_sharing` 1, `bookshop` 1, `castle` 1, `travel_agent` 1, `gift_shop` 1, `car_dealership` 1, `beverages` 1, `optician` 1, `laundry` 1, `hairdresser` 1, `water_well` 1, `track` 1, `sports_hall` 1, `picnic_site` 1, `outdoor_shop` 1, `memorial` 1, `wilderness_hut` 1

- **pofw** (118 features, 0 repeated-ID rows after the first)
  - `fclass` — `muslim_sunni` 64, `muslim` 53, `christian` 1

- **pofw_a** (289 features, 0 repeated-ID rows after the first)
  - `fclass` — `muslim_sunni` 180, `muslim` 105, `christian` 2, `muslim_shia` 1, `christian_anglican` 1

- **places** (34 features, 0 repeated-ID rows after the first)
  - `fclass` — `suburb` 22, `town` 6, `village` 3, `locality` 2, `city` 1

- **places_a** (2 features, 0 repeated-ID rows after the first)
  - `fclass` — `region` 1, `suburb` 1
