"""Display existing DBSCAN analysis results and matching spatial features."""

from frontend.api_client import APIError

DEBRIS_PATH = "/layers/unep_debris_gaza/features"
PAGE_SIZE = 5000
NOISE_COLOR = "#9ca3af"
CLUSTER_COLORS = (
    "#2563eb", "#d97706", "#059669", "#9333ea", "#dc2626",
    "#0891b2", "#be185d", "#65a30d", "#4f46e5", "#92400e",
    "#0f766e", "#7c3aed",
)


def cluster_color(cluster_id):
    return NOISE_COLOR if cluster_id == -1 else CLUSTER_COLORS[cluster_id % len(CLUSTER_COLORS)]


def load_hotspots(client, eps, min_samples):
    result = client.get("/analysis/hotspots", {"eps": eps, "min_samples": min_samples})
    required = {"algorithm", "eps", "min_samples", "crs", "total_cells", "cluster_count", "noise_cells", "clusters", "assignments"}
    if not isinstance(result, dict) or not required <= result.keys():
        raise ValueError("Unexpected hotspot analysis response.")
    if not isinstance(result["clusters"], list) or not isinstance(result["assignments"], list):
        raise ValueError("Unexpected hotspot records.")
    if len(result["assignments"]) != result["total_cells"] or len(result["clusters"]) != result["cluster_count"]:
        raise ValueError("Inconsistent hotspot counts.")
    return result


def load_debris_features(client):
    """Read all features in stable, bounded pages, without silently truncating."""
    features = []
    ids = set()
    total = None
    while True:
        page = client.get(DEBRIS_PATH, {"limit": PAGE_SIZE, "offset": len(features)})
        if not isinstance(page, dict) or page.get("type") != "FeatureCollection":
            raise ValueError("Unexpected debris geometry response.")
        batch = page.get("features")
        count = page.get("matched_count")
        if not isinstance(batch, list) or type(count) is not int or count < 0 or len(batch) != page.get("feature_count"):
            raise ValueError("Invalid debris geometry page.")
        if total is None:
            total = count
        if count != total or len(features) + len(batch) > total:
            raise ValueError("Debris geometry changed during retrieval. Refresh the analysis.")
        for feature in batch:
            if not isinstance(feature, dict) or feature.get("id") is None:
                raise ValueError("Missing debris source identifier.")
            key = str(feature["id"])
            if key in ids:
                raise ValueError("Duplicate debris source identifier.")
            ids.add(key)
        features.extend(batch)
        if len(features) == total:
            return features
        if not batch or not page.get("truncated"):
            raise ValueError("Incomplete debris geometry response.")


def join_assignments(result, features):
    """Join native GeoPackage FIDs, not row positions or spatial estimates."""
    assignments = {str(row["source_id"]): row for row in result["assignments"]}
    geometry_ids = {str(feature["id"]) for feature in features}
    if len(assignments) != len(result["assignments"]) or len(geometry_ids) != len(features) or assignments.keys() != geometry_ids:
        raise ValueError("Hotspot assignments and debris geometries do not match. Refresh the analysis.")
    joined = []
    for feature in features:
        row = assignments[str(feature["id"])]
        geometry = feature.get("geometry")
        if not geometry:
            raise ValueError("Missing debris cell geometry.")
        cluster_id = row["cluster_id"]
        amount = row["debris_tonnes"]
        joined.append({
            "type": "Feature",
            "geometry": geometry,
            "properties": {
                "source_id": str(feature["id"]),
                "cluster_id": cluster_id,
                "cluster": "Noise" if cluster_id == -1 else f"Cluster {cluster_id}",
                "debris": "Unknown estimate" if amount is None else f"{amount:,.2f} tonnes",
                "color": cluster_color(cluster_id),
            },
        })
    return joined


def filter_features(features, selected_cluster=None, show_noise=True):
    return [feature for feature in features if (
        feature["properties"]["cluster_id"] == selected_cluster
        if selected_cluster is not None
        else show_noise or feature["properties"]["cluster_id"] != -1
    )]


def ranked_clusters(result):
    """Sort by known debris totals; unknown-only clusters rank last."""
    return sorted(result["clusters"], key=lambda row: (
        row["known_debris_cells"] == 0,
        -row["total_known_debris_tonnes"], row["cluster_id"],
    ))


def show_hotspots(client):
    import folium
    import streamlit as st
    from streamlit_folium import st_folium
    from frontend.statistics_view import show_chart

    st.title("Debris Hotspots")
    st.write("Explore spatial DBSCAN clusters of debris grid cells across the configured Gaza dataset.")
    st.caption("DBSCAN groups nearby cell centroids, including cells with missing estimates. Cluster membership is not a debris severity or safety classification.")
    state_key = f"hotspots_result:{client.base_url}"
    with st.form("hotspots_parameters"):
        left, right = st.columns(2)
        eps = left.number_input("Neighborhood distance (eps, metres)", min_value=1.0, max_value=2000.0, value=250.0, step=25.0, help="Maximum distance for DBSCAN neighbors; not maximum cluster diameter.")
        min_samples = right.number_input("Minimum samples", min_value=1, max_value=100, value=5, step=1, help="Minimum neighboring cells, including the cell itself, for a core point.")
        submitted = st.form_submit_button("Run hotspot analysis")
    st.caption("UI parameter ranges are bounded for interactive use; the existing API accepts positive values.")
    if submitted:
        st.session_state.pop(state_key, None)
        st.session_state.pop("hotspots_selected_cluster", None)
        try:
            with st.spinner("Analyzing debris clusters and loading map geometry..."):
                result = load_hotspots(client, eps, min_samples)
                features = join_assignments(result, load_debris_features(client))
                st.session_state[state_key] = (result, features)
        except (APIError, ValueError, KeyError, TypeError) as error:
            st.error(f"Unable to load hotspots: {error}")
            return
    if state_key not in st.session_state:
        st.info("Run hotspot analysis to load the map and statistics.")
        return
    result, features = st.session_state[state_key]
    st.caption(f"Displayed analysis: {result['algorithm']} | eps = {result['eps']:g} m | min_samples = {result['min_samples']} | CRS: {result['crs']}")
    columns = st.columns(4)
    for column, label, value in zip(columns, ("Total cells", "Clusters", "Clustered cells", "Noise cells"), (result["total_cells"], result["cluster_count"], result["total_cells"] - result["noise_cells"], result["noise_cells"])):
        column.metric(label, f"{value:,}")
    rows = ranked_clusters(result)
    options = [None] + [row["cluster_id"] for row in rows] + ([-1] if result["noise_cells"] else [])
    left, right = st.columns(2)
    selected = left.selectbox("Map cluster", options, format_func=lambda value: "All clusters" if value is None else "Noise" if value == -1 else f"Cluster {value}", key="hotspots_selected_cluster")
    show_noise = right.checkbox("Show noise cells", value=True, disabled=selected is not None)
    shown = filter_features(features, selected, show_noise)
    st.caption(f"Showing {len(shown):,} of {len(features):,} joined debris cells. Colors distinguish clusters and may repeat; hover for exact cluster ID and debris estimate. Gray indicates noise.")
    if shown:
        map_object = folium.Map(location=[31.42, 34.39], zoom_start=10, tiles="OpenStreetMap", control_scale=True)
        layer = folium.GeoJson(
            {"type": "FeatureCollection", "features": shown},
            name="DBSCAN debris cells",
            style_function=lambda feature: {"color": feature["properties"]["color"], "fillColor": feature["properties"]["color"], "weight": 0.7, "fillOpacity": 0.65},
            tooltip=folium.GeoJsonTooltip(fields=["cluster", "source_id", "debris"], aliases=["Group:", "Source ID:", "Estimated debris:"]),
        ).add_to(map_object)
        map_object.fit_bounds(layer.get_bounds())
        folium.LayerControl().add_to(map_object)
        st_folium(map_object, height=620, use_container_width=True, returned_objects=[], key=f"hotspots_map_{result['eps']}_{result['min_samples']}_{selected}_{show_noise}")
    else:
        st.info("No cells match the selected map options.")
    if selected is not None and selected != -1:
        row = next(row for row in rows if row["cluster_id"] == selected)
        st.subheader(f"Cluster {selected} details")
        a, b, c = st.columns(3)
        a.metric("Cells", f"{row['cell_count']:,}")
        b.metric("Known debris (tonnes)", f"{row['total_known_debris_tonnes']:,.2f}" if row["known_debris_cells"] else "N/A")
        c.metric("Missing estimates", f"{row['missing_debris_cells']:,}")
    st.subheader("Top 10 clusters by known debris")
    chart_rows = [{"Cluster": f"Cluster {row['cluster_id']}", "Known debris (tonnes)": row["total_known_debris_tonnes"]} for row in rows if row["known_debris_cells"]][:10]
    show_chart(chart_rows, "Cluster", "Known debris (tonnes)")
    st.subheader("Cluster statistics")
    if rows:
        st.dataframe([{
            "Cluster ID": row["cluster_id"], "Cells": row["cell_count"],
            "Known cells": row["known_debris_cells"], "Missing cells": row["missing_debris_cells"],
            "Known debris (tonnes)": round(row["total_known_debris_tonnes"], 2) if row["known_debris_cells"] else None,
            "Mean debris (tonnes)": round(row["mean_debris_tonnes"], 2) if row["mean_debris_tonnes"] is not None else None,
        } for row in rows], hide_index=True, width="stretch")
    else:
        st.info("DBSCAN identified no clusters with these parameters.")
    st.caption("Source: UNEP debris estimates, 8 July 2025. Noise means DBSCAN did not assign a cell to a cluster, not absence of rubble. Cluster totals exclude missing estimates. Results support exploratory analysis, not operational safety decisions.")
