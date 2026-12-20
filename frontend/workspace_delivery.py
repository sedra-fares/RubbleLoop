"""Frontend adapter for indexed workspace instructions and exact geometry."""

import streamlit as st

from frontend.api_client import APIClient
from frontend.map_view import cached_get


FEATURE_FIELDS = ("layer_name", "id_field", "feature_ids", "eps", "min_samples", "distance_m")


def delivery_selection(reply, analysis_id):
    """Keep the instruction, profile and reference in the same response group."""
    workspace = reply.get("workspace") or {}
    group = next((g for g in workspace.get("groups", []) if g["analysis_id"] == analysis_id), None)
    if group is None and analysis_id is None:
        areas, layers, source_ids, warnings = [], [], [], []
        focus = False
        for item in workspace.get("groups", []):
            sub_areas, sub_layers, sub_sources, sub_warnings, sub_focus = delivery_selection(
                reply, item["analysis_id"]
            )
            for area in sub_areas:
                if area not in areas:
                    areas.append(area)
            layers.extend(sub_layers)
            source_ids.extend(sub_sources)
            warnings.extend(sub_warnings)
            focus = focus or sub_focus
        return areas, layers, list(dict.fromkeys(source_ids)), warnings, focus
    if group is None:
        return [], [], [], [], False
    result = (reply["visualization"] if analysis_id is None else
              next(a for a in reply["analyses"] if a["analysis_id"] == analysis_id))
    profiles = {p.get("layer_index"): p for p in result.get("map_profiles", [])}
    areas, layers, warnings = [], [], []
    for key, method, endpoint in (("areas", "GET", "/areas/geometry"),
                                   ("layers", "POST", "/workspace/features")):
        for instruction in group[key]:
            index = instruction["reference_index"]
            ref = result[key][index]
            if instruction["status"] == "unsupported":
                warnings.append(f"{ref.get('layer_name') or ref['area_code']} · {instruction['reason']}")
            elif (instruction["method"], instruction["endpoint"]) == (method, endpoint):
                if key == "areas":
                    areas.append(ref)
                else:
                    layers.append((ref, profiles.get(index, {})))
            else:
                warnings.append("Unsupported delivery route.")
    return areas, layers, group["source_ids"], warnings, group["map_action"] == "focus_results"


@st.cache_data(ttl=300, max_entries=32, show_spinner=False)
def exact_features(base_url, reference):
    """Retain selection and parameters across all pages of a ready reference."""
    client = APIClient(base_url)
    body = {key: reference[key] for key in FEATURE_FIELDS if reference.get(key) is not None}
    offset, features, bounds, missing, sources = 0, [], [], set(), set()
    while True:
        page = client.post("/workspace/features", {**body, "offset": offset, "limit": 500})
        if (page["crs"] != "EPSG:4326" or page["layer_name"] != body["layer_name"]
                or page["offset"] != offset or page["feature_count"] != len(page["features"])):
            raise ValueError("Unexpected geometry page.")
        features.extend(f for f in page["features"] if f["geometry"] is not None)
        box = page.get("bounds")
        if box:
            bounds.extend([[box["south"], box["west"]], [box["north"], box["east"]]])
        missing.update(page.get("missing_feature_ids", []))
        sources.update(page.get("source_ids", []))
        next_offset = page["next_offset"]
        if next_offset is None and not page["truncated"]:
            break
        if (not page["truncated"] or not page["feature_count"]
                or next_offset != offset + page["feature_count"] or next_offset >= len(body["feature_ids"])):
            raise ValueError("Invalid geometry pagination.")
        offset = next_offset
    return dict(type="FeatureCollection", features=features), bounds, sorted(missing), sorted(sources), page["matched_count"]


def source_records(base_url, ids):
    index = {s["id"]: s for s in cached_get(base_url, "/workspace/sources")}
    return [index[k] for k in dict.fromkeys(ids) if k in index]


def show_source(source):
    st.text(" · ".join(filter(None, [source["name"], source.get("assessment_date"), source.get("date_kind")])))
    if source.get("source_url"):
        st.link_button("View source", source["source_url"])
    if source.get("methodology"):
        st.text(source["methodology"])
    if source.get("units"):
        st.caption(" · ".join(source["units"]))
    for note in source.get("limitations", []):
        st.text(note)
