"""Read-only live smoke checks for the local RubbleLoop frontend/backend contract.

Run from the repository root: python -m scripts.check_integration
No provider questions, data writes, or preprocessing are performed.
"""

import argparse
from collections import Counter
from math import isclose, isfinite

from frontend.api_client import APIClient, APIError
from frontend.hotspots_view import load_hotspots, load_debris_features, join_assignments
from frontend.priority_view import load_priority, load_residential_features, join_priority_features

REQUIRED_LAYERS = {
    "gaza_boundary", "osm_roads_gaza", "osm_buildings_gaza",
    "unosat_buildings_gaza", "unosat_roads_gaza", "unep_debris_gaza",
    "residential_areas_gaza", "critical_facility_points_gaza",
    "critical_facility_polygons_gaza",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_collection(payload, limit):
    require(payload["type"] == "FeatureCollection", "Expected GeoJSON collection.")
    features = payload["features"]
    count, matched = payload["feature_count"], payload["matched_count"]
    require(type(count) is int and type(matched) is int and
            0 <= count <= matched and count == len(features) and count <= limit,
            "Invalid feature counts.")
    require(payload["truncated"] is (count < matched), "Invalid truncation flag.")
    return features


def check_overview(client):
    require(client.health() == {"status": "ok"}, "Backend health not OK.")
    info = client.info()
    require(info.get("name") == "RubbleLoop API" and bool(info.get("version")),
            "Unexpected API identity.")
    layers = client.layers()
    missing = sorted(layer for layer in REQUIRED_LAYERS if layers.get(layer) is not True)
    require(not missing, "Unavailable vector layers: " + ", ".join(missing))
    return f"API {info['version']}; {len(REQUIRED_LAYERS)} required vector layers available"


def check_map(client):
    boundary = client.get("/layers/gaza_boundary/features", {"limit": 1})
    require(bool(check_collection(boundary, 1)), "Missing Gaza boundary.")
    governorates = client.get("/areas/governorates")
    require(bool(governorates), "No governorates.")
    code = governorates[0]["governorate_code"]
    localities = client.get("/areas/localities", {"governorate_code": code})
    require(bool(localities) and all(row["governorate_code"] == code for row in localities),
            "Invalid governorate/locality filter.")
    locality = localities[0]["locality_code"]
    neighborhoods = client.get("/areas/neighborhoods", {"locality_code": locality})
    require(isinstance(neighborhoods, list), "Invalid neighborhood response.")
    area = client.get("/areas/geometry", {"area_type": "governorate", "area_code": code})
    require(area["type"] == "Feature" and bool(area["geometry"]) and len(area["bbox"]) == 4,
            "Invalid selected area geometry.")
    require(area["properties"]["area_code"] == code, "Incorrect selected area.")
    params = {"area_type": "governorate", "area_code": code, "limit": 10}
    for name in ("unep_debris_gaza", "unosat_buildings_gaza", "unosat_roads_gaza"):
        payload = client.get(f"/layers/{name}/features", params)
        check_collection(payload, 10)
    try:
        client.get("/layers/unep_debris_gaza/features", {"limit": 0})
    except APIError as error:
        require(error.status_code == 422, "Expected HTTP 422 for invalid limit.")
    else:
        raise ValueError("Invalid limit was accepted.")
    return f"{len(governorates)} governorates; geographic filters, sample layers and HTTP 422 checked"


def check_statistics(client):
    debris = client.get("/analysis/debris")
    require(debris["total_cells"] > 0 and
            debris["known_cells"] + debris["missing_cells"] == debris["total_cells"] and
            debris["positive_cells"] + debris["zero_cells"] == debris["known_cells"],
            "Inconsistent debris statistics.")
    damage = client.get("/analysis/building-damage")
    require(damage["total_buildings"] > 0 and bool(damage["damage_class_distribution"]),
            "Missing building damage statistics.")
    exposure = client.get("/analysis/residential-exposure")
    require(0 <= exposure["residential_areas_with_exposure"] <= exposure["total_residential_areas"],
            "Inconsistent residential exposure.")
    population = client.get("/analysis/population-exposure")
    require(population["total_residential_zones"] > 0 and
            isfinite(population["total_estimated_population"]) and
            0 <= population["total_estimated_population"] <= population["all_touched_total_estimated_population"],
            "Inconsistent population estimates.")
    require(exposure["total_residential_areas"] == population["total_residential_zones"],
            "Residential and population zone counts differ.")
    return debris, exposure


def check_hotspots(client, debris):
    result = load_hotspots(client, 250, 5)
    features = load_debris_features(client)
    joined = join_assignments(result, features)
    require(len(joined) == result["total_cells"] == debris["total_cells"],
            "Debris statistics, geometry and hotspot counts differ.")
    counts = Counter(row["cluster_id"] for row in result["assignments"])
    require(counts.pop(-1, 0) == result["noise_cells"], "Noise count differs.")
    require(counts == Counter({row["cluster_id"]: row["cell_count"] for row in result["clusters"]}),
            "Cluster counts differ.")
    amounts = [row["debris_tonnes"] for row in result["assignments"] if row["debris_tonnes"] is not None]
    require(len(amounts) == debris["known_cells"] and
            isclose(sum(amounts), debris["total_known_debris_tonnes"], rel_tol=1e-9, abs_tol=0.01),
            "Known debris estimates differ across analysis endpoints.")
    return f"{len(joined):,} joined cells; {result['cluster_count']} clusters; {result['noise_cells']} noise cells"


def check_priority(client, exposure):
    summary, rows = load_priority(client)
    joined = join_priority_features(rows, load_residential_features(client))
    require(len(joined) == exposure["total_residential_areas"] and bool(rows),
            "Priority and residential area counts differ.")
    return f"{len(joined)} ranked polygons; highest score {rows[0]['final_priority_score']:.2f}/100"


def run_checks(client, emit=print):
    emit("PASS Overview: " + check_overview(client))
    emit("PASS Interactive Map: " + check_map(client))
    debris, exposure = check_statistics(client)
    emit(f"PASS Spatial Statistics: four endpoints; {debris['total_cells']:,} debris cells")
    emit("PASS Debris Hotspots: " + check_hotspots(client, debris))
    emit("PASS Priority Analysis: " + check_priority(client, exposure))
    ready = client.get("/assistant/health")
    require(type(ready.get("ready")) is bool and
            ready.get("status") == ("ready" if ready["ready"] else "unavailable"),
            "Invalid assistant health response.")
    if ready["ready"]:
        emit("PASS AI Assistant: local initialization ready (no provider request)")
    else:
        emit("WARN AI Assistant: unavailable; live chat not checked")
    emit("READ-ONLY SPATIAL CHECKS PASSED; browser and live provider validation are separate.")
    return 0 if ready["ready"] else 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", default=None, help="Defaults to RUBBLELOOP_API_URL or local API.")
    args = parser.parse_args()
    try:
        return run_checks(APIClient(base_url=args.api_url))
    except (APIError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"FAIL Integration: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
