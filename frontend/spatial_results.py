"""Adapters for the existing FastAPI analytical GeoJSON collections."""

from frontend.hotspots_view import cluster_color, join_assignments
from frontend.priority_view import join_priority_features

ENDPOINTS = {
    "priority": ("residential_priority", "osm_id"),
    "debris": ("debris_clusters", "source_fid"),
    "hotspots": ("debris_hotspots", "cluster_id"),
    "buildings": ("building_damage", "OBJECTID"),
    "roads": ("road_damage_proximity", "OBJECTID"),
}

DAMAGE = {"unosat_roads_gaza": "roads", "unosat_buildings_gaza": "buildings"}


def collection(client, name, params=None):
    data = client.get(f"/analysis/{name}/geojson", params)
    layer, field = ENDPOINTS[name]
    items = data.get("features") if isinstance(data, dict) else None
    if (not isinstance(items, list) or data.get("type") != "FeatureCollection"
            or data.get("layer_name") != layer or data.get("truncated") is not False
            or data.get("feature_count") != len(items)):
        raise ValueError("Invalid or incomplete spatial response.")
    seen = set()
    for item in items:
        if not isinstance(item, dict) or not item.get("geometry") or not isinstance(item.get("properties"), dict):
            raise ValueError("Missing geometry or attributes.")
        key = item.get("id") if field == "source_fid" else item["properties"].get(field)
        if key is None or not str(key).strip() or str(key) in seen:
            raise ValueError("Missing or duplicate feature identifier.")
        seen.add(str(key))
    return items


def priority_shapes(client, rows):
    features = collection(client, "priority")
    joined = join_priority_features(rows, features)
    by_id = {str(row["osm_id"]): row for row in rows}
    for item in features:
        p = item["properties"]
        source = by_id[str(p["osm_id"])]
        if any(p.get(k) != source[k] for k in ("final_priority_score", "priority_rank")):
            raise ValueError("Priority geometry and statistics disagree.")
    return joined


def cluster_shapes(client, result, dissolved):
    params = {"eps": result["eps"], "min_samples": result["min_samples"]}
    if not dissolved:
        cells = collection(client, "debris", params)
        assignments = {str(r["source_id"]): r["cluster_id"] for r in result["assignments"]}
        if any(f["properties"].get("cluster_id") != assignments.get(str(f["id"])) for f in cells):
            raise ValueError("Cell assignments disagree.")
        return join_assignments(result, cells)
    if not result["cluster_count"]:
        return []
    features = collection(client, "hotspots", params)
    lookup = {row["cluster_id"]: row for row in result["clusters"]}
    if {f["properties"]["cluster_id"] for f in features} != set(lookup):
        raise ValueError("Missing clusters.")
    for feature in features:
        p = feature["properties"]
        cid = p["cluster_id"]
        if p["cell_count"] != lookup[cid]["cell_count"]:
            raise ValueError("Inconsistent cluster counts.")
        tonnes = p["total_debris_tonnes"]
        p.update(cluster=f"Cluster {cid}", color=cluster_color(cid),
                 debris="Unknown estimate" if tonnes is None else f"{tonnes:,.2f} tonnes")
    return features


def enrich_damage(client, layer, data):
    """Match the limited source window by OBJECTID, preserving Classification3.

    The road analysis uses DamageStatus codes. They are not the source
    Classification3 legend and the returned GeoJSON row ID is not a source FID.
    """
    items = collection(client, DAMAGE[layer])
    index = {str(f["properties"]["OBJECTID"]): f for f in items}
    features = []
    for source in data["features"]:
        attrs = source["properties"]
        key = str(attrs.get("OBJECTID"))
        if key not in index:
            raise ValueError("Unmatched damage feature")
        analysis = index[key]
        features.append({**source, "geometry": analysis["geometry"],
                         "properties": {**attrs, **analysis["properties"]}})
    return {**data, "features": features}
