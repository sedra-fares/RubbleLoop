"""Present existing residential-area priority analysis without recalculating it."""

from html import escape
from math import isfinite

from frontend.api_client import APIError


PRIORITY_PATH = "/analysis/priority"
RESIDENTIAL_PATH = "/layers/residential_areas_gaza/features"
PAGE_SIZE = 5000
CRITERIA = (
    ("building_damage", "building_damage_score", "Building damage"),
    ("debris", "debris_score", "Debris"),
    ("population_exposure", "population_exposure_score", "Population exposure"),
    ("critical_facilities_proximity", "critical_facilities_proximity_score", "Critical facilities proximity"),
)
# Equal-width display intervals, not validated risk or urgency categories.
SCORE_BANDS = (
    (20, "0 to below 20", "#fff7bc"),
    (40, "20 to below 40", "#fec44f"),
    (60, "40 to below 60", "#fe9929"),
    (80, "60 to below 80", "#d95f0e"),
    (101, "80 to 100", "#993404"),
)


def numeric_score(value):
    if type(value) not in (int, float) or not isfinite(value) or not 0 <= value <= 100:
        raise ValueError("Priority scores and weights must be finite numbers from 0 to 100.")
    return value


def area_id(value):
    if type(value) not in (str, int) or not str(value).strip():
        raise ValueError("Missing or invalid residential OSM identifier.")
    return str(value).strip()


def area_label(row):
    name = str(row.get("name") or "").strip()
    identifier = area_id(row["osm_id"])
    return f"{name} ({identifier})" if name else f"OSM {identifier}"


def priority_color(score):
    score = numeric_score(score)
    return next(color for upper, _, color in SCORE_BANDS if score < upper)


def load_priority(client):
    result = client.get(PRIORITY_PATH)
    if not isinstance(result, dict):
        raise ValueError("Unexpected priority response.")
    summary = result.get("summary")
    rows = result.get("priority_by_residential_area")
    if not isinstance(summary, dict) or not isinstance(rows, list):
        raise ValueError("Missing priority summary or area records.")
    count = summary.get("total_residential_areas")
    if type(count) is not int or count != len(rows):
        raise ValueError("Priority area count does not match the records.")
    numeric_score(summary.get("average_priority_score"))
    if summary.get("score_scale") != {"minimum": 0, "maximum": 100}:
        raise ValueError("Unexpected priority score scale.")
    weights = summary.get("weights")
    if not isinstance(weights, dict) or set(weights) != {key for key, _, _ in CRITERIA}:
        raise ValueError("Missing or unexpected priority criteria.")
    if abs(sum(numeric_score(weight) for weight in weights.values()) - 100) > 1e-6:
        raise ValueError("Priority weights must sum to 100.")
    if "weights" in result and result["weights"] != weights:
        raise ValueError("Inconsistent priority weights.")
    ids, ranks = set(), set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid residential priority record.")
        identifier = area_id(row.get("osm_id"))
        rank = row.get("priority_rank")
        if identifier in ids or type(rank) is not int or not 1 <= rank <= count or rank in ranks:
            raise ValueError("Duplicate OSM ID or invalid priority rank.")
        ids.add(identifier)
        ranks.add(rank)
        numeric_score(row.get("final_priority_score"))
        for _, field, _ in CRITERIA:
            numeric_score(row.get(field))
    ranked = sorted(rows, key=lambda row: row["priority_rank"])
    if any(a["final_priority_score"] < b["final_priority_score"] for a, b in zip(ranked, ranked[1:])):
        raise ValueError("Priority ranks do not follow descending scores.")
    return summary, ranked


def load_residential_features(client):
    """Fetch complete residential geometry via the existing spatial API."""
    features, ids = [], set()
    total = None
    while True:
        page = client.get(RESIDENTIAL_PATH, {"limit": PAGE_SIZE, "offset": len(features)})
        if not isinstance(page, dict) or page.get("type") != "FeatureCollection":
            raise ValueError("Unexpected residential geometry response.")
        batch, count = page.get("features"), page.get("matched_count")
        if not isinstance(batch, list) or type(count) is not int or count < 0 or len(batch) != page.get("feature_count"):
            raise ValueError("Invalid residential geometry page.")
        if total is None:
            total = count
        if total != count or len(features) + len(batch) > total:
            raise ValueError("Residential geometry changed during retrieval.")
        for feature in batch:
            if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict):
                raise ValueError("Invalid residential feature.")
            identifier = area_id(feature["properties"].get("osm_id"))
            if identifier in ids:
                raise ValueError("Duplicate residential OSM identifier.")
            ids.add(identifier)
        features.extend(batch)
        if len(features) == total:
            if page.get("truncated"):
                raise ValueError("Inconsistent residential geometry pagination.")
            return features
        if not batch or not page.get("truncated"):
            raise ValueError("Incomplete residential geometry response.")


def join_priority_features(rows, features):
    """Join using residential osm_id, never GeoJSON FID or row order."""
    lookup = {area_id(row["osm_id"]): row for row in rows}
    geometry_ids = [area_id(feature["properties"]["osm_id"]) for feature in features]
    if len(lookup) != len(rows) or len(set(geometry_ids)) != len(features) or set(lookup) != set(geometry_ids):
        raise ValueError("Priority records and residential geometries do not match. Refresh the analysis.")
    joined = []
    for feature, identifier in zip(features, geometry_ids):
        row = lookup[identifier]
        geometry = feature.get("geometry")
        if not isinstance(geometry, dict) or geometry.get("type") not in ("Polygon", "MultiPolygon") or not geometry.get("coordinates"):
            raise ValueError("Missing or invalid residential polygon geometry.")
        score = row["final_priority_score"]
        joined.append({
            "type": "Feature", "geometry": geometry,
            "properties": {
                "osm_id": identifier,
                "area": escape(area_label(row)),
                "rank": row["priority_rank"],
                "score": f"{score:.2f} / 100",
                "color": priority_color(score),
            },
        })
    return joined


def criterion_rows(row, weights):
    return [{"Criterion": label, "Weight (%)": weights[key], "Normalized score": row[field],
             "Weighted points": round(row[field] * weights[key] / 100, 2)}
            for key, field, label in CRITERIA]


def ranking_rows(rows):
    return [{"Rank": row["priority_rank"], "Residential Area": area_label(row),
             "OSM ID": area_id(row["osm_id"]), "Priority score": row["final_priority_score"],
             **{label: row[field] for _, field, label in CRITERIA}} for row in rows]


def select_features(features, identifier=None):
    return [feature for feature in features if identifier is None or feature["properties"]["osm_id"] == identifier]


def build_priority_map(features, selected_id):
    import folium

    if not features:
        raise ValueError("No residential polygons to display.")
    map_object = folium.Map(location=[31.42, 34.39], zoom_start=10, tiles="OpenStreetMap", control_scale=True)

    def style(feature):
        props = feature["properties"]
        selected = props["osm_id"] == selected_id
        return {"color": "#1d4ed8" if selected else "#78350f",
                "weight": 3 if selected else 1,
                "fillColor": props["color"], "fillOpacity": 0.78}

    layer = folium.GeoJson(
        {"type": "FeatureCollection", "features": features},
        name="Residential priority scores", style_function=style,
        tooltip=folium.GeoJsonTooltip(fields=["area", "rank", "score"],
                                     aliases=["Residential area:", "Rank:", "Priority score:"]),
    ).add_to(map_object)
    map_object.fit_bounds(layer.get_bounds(), padding=(20, 20))
    folium.LayerControl().add_to(map_object)
    return map_object


def ranking_chart_spec():
    """A fixed 0–100 axis without zoom/pan selections."""
    return {
        "mark": {"type": "bar", "cornerRadiusEnd": 3},
        "height": 360,
        "encoding": {
            "x": {"field": "Priority score", "type": "quantitative", "scale": {"domain": [0, 100]},
                  "axis": {"format": ".0f", "tickCount": 6}},
            "y": {"field": "Residential Area", "type": "nominal",
                  "sort": {"field": "Rank", "order": "ascending"}, "axis": {"labelLimit": 320}},
            "tooltip": [{"field": "Rank", "type": "ordinal"},
                        {"field": "Residential Area", "type": "nominal"},
                        {"field": "Priority score", "type": "quantitative", "format": ".2f"}],
        },
    }


def show_priority(client):
    import pandas as pd
    import streamlit as st
    from streamlit_folium import st_folium

    st.title("Priority Analysis")
    st.write("Explore the existing multi-criteria reconstruction priority ranking for mapped residential areas.")
    st.caption("Scores are relative to the configured residential dataset, not a ranking of every neighborhood or locality in Gaza.")
    state_key = f"priority_result:{client.base_url}"
    selected_key = f"priority_selected:{client.base_url}"
    if st.button("Run / refresh priority analysis", key="priority_refresh"):
        st.session_state.pop(state_key, None)
        st.session_state.pop(selected_key, None)
        try:
            with st.spinner("Calculating priority scores and loading residential geometries..."):
                summary, rows = load_priority(client)
                features = join_priority_features(rows, load_residential_features(client)) if rows else []
                st.session_state[state_key] = (summary, rows, features)
        except (APIError, ValueError, KeyError, TypeError) as error:
            st.error(f"Unable to load priority analysis: {error}")
            return
    if state_key not in st.session_state:
        st.info("Run priority analysis to load the scores, ranking and map.")
        return
    summary, rows, features = st.session_state[state_key]
    if not rows:
        st.info("No residential areas were returned by the analysis.")
        return

    top = rows[0]
    a, b, c = st.columns(3)
    a.metric("Ranked residential areas", f"{len(rows):,}")
    b.metric("Average priority score", f"{summary['average_priority_score']:.2f} / 100")
    c.metric("Highest priority score", f"{top['final_priority_score']:.2f} / 100")
    st.caption(f"Rank 1: {area_label(top)}")
    weights = summary["weights"]
    st.subheader("Scoring model")
    for column, (key, _, label) in zip(st.columns(4), CRITERIA):
        column.metric(label, f"{weights[key]:g}%")
    st.caption("Fixed backend weights; the frontend displays the existing normalized scores and does not change the analytical model.")

    st.subheader("Residential priority map")
    by_id = {area_id(row["osm_id"]): row for row in rows}
    left, right = st.columns(2)
    selected_id = left.selectbox("Residential area for details", list(by_id),
                                format_func=lambda identifier: f"#{by_id[identifier]['priority_rank']} — {area_label(by_id[identifier])}",
                                key=selected_key)
    if selected_id is None:
        st.info("Select a residential area to view its details.")
        selected_id = area_id(top["osm_id"])
        st.caption("Using the first-ranked area until a selection is made.")
    focus = right.checkbox("Show selected area only", key="priority_focus", value=False)
    shown = select_features(features, selected_id if focus else None)
    st.caption(f"Showing {len(shown)} of {len(features)} ranked residential polygons. Blue outline highlights the selected area. Unmapped space is not scored.")
    st_folium(build_priority_map(shown, selected_id), height=620, use_container_width=True,
              returned_objects=[], key=f"priority_map:{client.base_url}:{selected_id}:{focus}")
    st.markdown("**Priority score (0–100)**")
    # The colors are static application constants, not user-supplied HTML.
    st.markdown(" &nbsp; ".join(f'<span style="color:{color}">■</span> {label}' for _, label, color in SCORE_BANDS), unsafe_allow_html=True)
    st.caption("Equal-width color intervals are for visualization only; they are not official risk or urgency categories.")

    row = by_id[selected_id]
    st.subheader(f"Selected area — {area_label(row)}")
    a, b = st.columns(2)
    a.metric("Priority rank", f"{row['priority_rank']} of {len(rows)}")
    b.metric("Final priority score", f"{row['final_priority_score']:.2f} / 100")
    st.dataframe(criterion_rows(row, weights), hide_index=True, width="stretch")
    st.caption("Weighted points = normalized score × criterion weight / 100. Displayed contributions are approximate because API criterion scores are rounded. The final score is provided by the backend.")

    st.subheader("Top 10 residential areas by priority")
    table = ranking_rows(rows)
    st.vega_lite_chart(pd.DataFrame(table[:10]), ranking_chart_spec(), width="stretch")
    st.subheader("Complete residential priority ranking")
    st.dataframe(table, hide_index=True, width="stretch")
    with st.expander("How are the priority scores calculated?"):
        st.write("Building damage uses average damage severity within residential areas. Debris is allocated by the proportion of intersecting cell area. Population uses the existing WorldPop zonal estimates. Facility proximity uses distance from a residential centroid to its nearest critical facility, with shorter distances scoring higher. Criteria are normalized to 0–100 and combined using the displayed weights.")
    st.caption("Sources: configured OSM residential areas and critical facilities, UNOSAT building damage, UNEP debris estimates and WorldPop modeled population. Results support exploratory reconstruction planning; they do not establish current population, structural safety, access, or operational clearance priorities.")
