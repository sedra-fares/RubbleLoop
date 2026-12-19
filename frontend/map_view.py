"""Interactive spatial map for RubbleLoop."""

from html import escape
from math import isfinite

import folium
import streamlit as st

from frontend.workspace_state import remember
from streamlit_folium import st_folium

from frontend.api_client import APIClient, APIError


LAYER_COLORS = {
    "osm_roads_gaza": "#475569",
    "osm_buildings_gaza": "#64748b",
    "residential_areas_gaza": "#2563eb",
    "critical_facility_points_gaza": "#7c3aed",
    "critical_facility_polygons_gaza": "#7c3aed",
}


BUILDING_DAMAGE = {
    1: ("Destroyed", "#991b1b"),
    2: ("Severely Damaged", "#ea580c"),
    3: ("Moderately Damaged", "#eab308"),
    4: ("Possible Damage", "#60a5fa"),
    6: ("No Visible Damage", "#16a34a"),
    11: ("Possible Adjacent Impact", "#9333ea"),
}


ROAD_DAMAGE = {
    1: ("Destroyed", "#991b1b"),
    2: ("Severely Affected", "#ea580c"),
    3: ("Moderately Affected", "#eab308"),
    4: ("Obstacles", "#9333ea"),
    5: ("No Visible Damage", "#16a34a"),
}


DEBRIS_LEGEND = [
    ("Zero recorded debris", "#f1f5f9"),
    ("Above 0 to below 1,000 tonnes", "#fde68a"),
    ("1,000 to below 10,000 tonnes", "#f59e0b"),
    ("10,000 to below 50,000 tonnes", "#ea580c"),
    ("50,000 tonnes or more", "#991b1b"),
    ("Unknown estimate", "#9ca3af"),
]


UNKNOWN_COLOR = "#9ca3af"
DEBRIS_LAYER = "unep_debris_gaza"
DEBRIS_PAGE_SIZE = 5000


@st.cache_data(ttl=300, show_spinner=False)
def cached_get(base_url, path, params=None):
    """Cache read-only map requests for five minutes."""

    return APIClient(base_url=base_url).get(path, params)


def debris_color(value):
    """Return a visualization color for a debris estimate."""

    if value is None:
        return UNKNOWN_COLOR

    try:
        value = float(value)

    except (TypeError, ValueError):
        return UNKNOWN_COLOR

    if not isfinite(value) or value < 0:
        return UNKNOWN_COLOR

    if value == 0:
        return "#f1f5f9"

    if value < 1000:
        return "#fde68a"

    if value < 10000:
        return "#f59e0b"

    if value < 50000:
        return "#ea580c"

    return "#991b1b"


def damage_category(value, categories):
    """Resolve a source damage classification."""

    try:
        return categories.get(
            float(value),
            ("Unknown", UNKNOWN_COLOR),
        )

    except (TypeError, ValueError):
        return "Unknown", UNKNOWN_COLOR


def feature_color(layer_name, properties):
    """Determine a feature color from its source attributes."""

    if layer_name == "unep_debris_gaza":
        return debris_color(properties.get("debris_0725"))

    if layer_name == "unosat_buildings_gaza":
        return damage_category(
            properties.get("Main_Damage_Site_Class_13"),
            BUILDING_DAMAGE,
        )[1]

    if layer_name == "unosat_roads_gaza":
        return damage_category(
            properties.get("Classification3"),
            ROAD_DAMAGE,
        )[1]

    return LAYER_COLORS.get(layer_name, "#64748b")


def feature_query(limit, bbox, area_type=None, area_code=None):
    """Build compatible geographic feature query parameters."""

    if (area_type is None) != (area_code is None):
        raise ValueError(
            "Area type and code must be provided together."
        )

    if area_type is not None:
        return {
            "limit": limit,
            "area_type": area_type,
            "area_code": area_code,
        }

    return {
        "limit": limit,
        "bbox": ",".join(str(value) for value in bbox),
    }


def load_map_collection(base_url, layer_name, params, show_all_debris=False):
    """Fetch a limited layer or all matching debris cells in bounded pages."""

    path = f"/layers/{layer_name}/features"
    if layer_name != DEBRIS_LAYER or not show_all_debris:
        return cached_get(base_url, path, params)

    features = []
    seen = set()
    total = None
    while True:
        page = cached_get(
            base_url, path,
            {**params, "limit": DEBRIS_PAGE_SIZE, "offset": len(features)},
        )
        if not isinstance(page, dict) or page.get("type") != "FeatureCollection":
            raise ValueError("Unexpected debris feature response.")
        batch = page.get("features")
        count = page.get("matched_count")
        if (
            not isinstance(batch, list)
            or type(count) is not int or count < 0
            or page.get("feature_count") != len(batch)
            or len(batch) > DEBRIS_PAGE_SIZE
        ):
            raise ValueError("Invalid debris feature page.")
        if total is None:
            total = count
        if count != total or len(features) + len(batch) > total:
            raise ValueError("Debris data changed during retrieval. Refresh map data.")
        for feature in batch:
            if not isinstance(feature, dict) or feature.get("id") is None or not feature.get("geometry"):
                raise ValueError("Missing debris source ID or geometry.")
            source_id = str(feature["id"])
            if source_id in seen:
                raise ValueError("Duplicate debris source ID. Refresh map data.")
            seen.add(source_id)
        features.extend(batch)
        remaining = len(features) < total
        if page.get("truncated") is not remaining or (remaining and not batch):
            raise ValueError("Incomplete debris feature response. Refresh map data.")
        if not remaining:
            return {
                "type": "FeatureCollection",
                "layer_name": layer_name,
                "features": features,
                "feature_count": len(features),
                "matched_count": total,
                "truncated": False,
            }


def feature_description(layer_name, feature):
    """Create a concise tooltip without exposing all attributes."""

    properties = feature.get("properties") or {}

    if layer_name == "unep_debris_gaza":
        value = properties.get("debris_0725")

        if debris_color(value) == UNKNOWN_COLOR:
            return "Debris estimate: Unknown"

        return f"Estimated debris: {float(value):,.2f} tonnes"

    if layer_name == "unosat_buildings_gaza":
        label, _ = damage_category(
            properties.get("Main_Damage_Site_Class_13"),
            BUILDING_DAMAGE,
        )

        return f"Building damage: {label}"

    if layer_name == "unosat_roads_gaza":
        label, _ = damage_category(
            properties.get("Classification3"),
            ROAD_DAMAGE,
        )

        return f"Road damage: {label}"

    name = properties.get("name")
    category = properties.get("fclass")

    return str(name or category or "Unnamed feature")


def prepare_features(layer_name, collection):
    """Prepare lightweight GeoJSON features for browser display."""

    features = []

    for feature in collection.get("features", []):
        geometry = feature.get("geometry")

        if not geometry:
            continue

        properties = feature.get("properties") or {}

        features.append(
            {
                "type": "Feature",
                "geometry": geometry,
                "properties": {
                    "color": feature_color(
                        layer_name,
                        properties,
                    ),
                    "description": escape(
                        feature_description(
                            layer_name,
                            feature,
                        )
                    ),
                },
            }
        )

    return {
        "type": "FeatureCollection",
        "features": features,
    }


def add_spatial_layer(map_object, layer_name, label, collection, *, palette=None, inspect=False):
    """Render a prepared GeoJSON layer on the interactive map."""

    prepared = prepare_features(layer_name, collection)

    if not prepared["features"]:
        return False

    if inspect:
        displayed = (item for item in collection["features"] if item.get("geometry"))
        for feature, source in zip(prepared["features"], displayed):
            values = {"Source ID": source.get("id"), **(source.get("properties") or {})}
            feature["properties"]["attributes"] = "<br>".join(
                f"<b>{escape(str(key))}</b> {escape(str(value))}"
                for key, value in values.items() if value is not None
            )
    group = folium.FeatureGroup(name=label)
    if palette:
        for feature in prepared["features"]:
            properties = feature["properties"]
            properties["color"] = palette.get(properties["color"], properties["color"])

    folium.GeoJson(
        prepared,
        marker=folium.CircleMarker(
            radius=4,
            fill=True,
            fill_opacity=0.85,
            weight=1,
        ),
        style_function=lambda feature: {
            "color": feature["properties"]["color"],
            "fillColor": feature["properties"]["color"],
            "weight": 2,
            "fillOpacity": 0.60,
        },
        highlight_function=lambda _: {"weight": 3, "color": "#193e2e"},
        popup=folium.GeoJsonPopup(fields=["attributes"], labels=False) if inspect else None,
        tooltip=folium.GeoJsonTooltip(
            fields=["description"],
            aliases=[""],
            labels=False,
        ),
    ).add_to(group)

    group.add_to(map_object)

    return group if inspect else True


def area_label(row):
    """Format bilingual geographic selection labels."""

    name_en = row.get("name_en") or row.get("name")
    name_ar = row.get("name_ar")

    code = (
        row.get("governorate_code")
        or row.get("locality_code")
        or row.get("neighborhood_code")
    )

    if name_en and name_ar:
        return f"{name_en} — {name_ar}"

    return name_en or name_ar or str(code)


def select_geographic_area(base_url, *, stacked=False):
    """Display cascading governorate, locality and neighborhood filters."""

    governorates = cached_get(
        base_url,
        "/areas/governorates",
    )

    governorate_options = {
        row["governorate_code"]: area_label(row)
        for row in governorates
    }

    left, middle, right = (st, st, st) if stacked else st.columns(3)

    governorate = remember(left.selectbox, "map_governorate",
        "Governorate",
        [None] + list(governorate_options),
        format_func=lambda code: (
            "All Gaza"
            if code is None
            else governorate_options[code]
        ),
    )

    locality_options = {}

    if governorate is not None:
        localities = cached_get(
            base_url,
            "/areas/localities",
            {"governorate_code": governorate},
        )

        locality_options = {
            row["locality_code"]: area_label(row)
            for row in localities
        }

    locality = remember(middle.selectbox, f"map_locality_{governorate}",
        "Locality",
        [None] + list(locality_options),
        format_func=lambda code: (
            "All localities"
            if code is None
            else locality_options[code]
        ),
        disabled=governorate is None,
    )

    neighborhood_options = {}

    if locality is not None:
        neighborhoods = cached_get(
            base_url,
            "/areas/neighborhoods",
            {"locality_code": locality},
        )

        neighborhood_options = {
            row["neighborhood_code"]: area_label(row)
            for row in neighborhoods
        }

    neighborhood = remember(right.selectbox, f"map_neighborhood_{locality}",
        "Neighborhood",
        [None] + list(neighborhood_options),
        format_func=lambda code: (
            "All neighborhoods"
            if code is None
            else neighborhood_options[code]
        ),
        disabled=locality is None,
    )

    if stacked:
        for kind, code, options in (
            ("neighborhood", neighborhood, neighborhood_options),
            ("locality", locality, locality_options),
            ("governorate", governorate, governorate_options),
        ):
            if code is not None:
                return [{"area_type": kind, "area_code": code, "name": options[code]}]
        return []

    if neighborhood is not None:
        return "neighborhood", neighborhood

    if locality is not None:
        return "locality", locality

    if governorate is not None:
        return "governorate", governorate

    return None, None


def display_legend(title, entries):
    """Display a thematic color legend."""

    st.markdown(f"**{title}**")

    for label, color in entries:
        st.markdown(
            f'<span style="color:{color};font-size:20px;">'
            f'&#9632;</span> {escape(label)}',
            unsafe_allow_html=True,
        )


def show_interactive_map(client, connected, layer_labels):
    """Display the geographic map exploration module."""

    st.title("Interactive Map")

    st.write(
        "Explore spatial datasets and filter features "
        "by governorate, locality, or neighborhood."
    )

    if not connected:
        st.error("The backend is currently unavailable.")
        return

    base_url = client.base_url

    if st.button("Refresh map data"):
        cached_get.clear()

    try:
        available = client.layers()

        area_type, area_code = select_geographic_area(
            base_url
        )

    except APIError as error:
        st.error(str(error))
        return

    available_layers = [
        name
        for name in layer_labels
        if name != "gaza_boundary"
        and available.get(name) is True
    ]

    selected_layers = st.multiselect(
        "Map layers",
        available_layers,
        default=[
            name
            for name in ["unep_debris_gaza"]
            if name in available_layers
        ],
        format_func=lambda name: layer_labels[name],
        key="map_selected_layers",
    )

    show_all_debris = st.checkbox(
        "Show all matching debris cells",
        value=True,
        disabled=DEBRIS_LAYER not in selected_layers,
        key="map_show_all_debris",
        help="Retrieve every matching debris cell in pages of up to 5,000. Other layers keep their selected feature limit.",
    )

    limit = st.select_slider(
        "Maximum displayed features per limited layer",
        options=[100, 250, 500, 1000, 2000, 5000],
        value=1000,
    )

    st.caption(
        "Feature limits improve browser performance. "
        "Displayed features may represent only part "
        "of the matching dataset. When enabled, all matching debris "
        "cells are retrieved separately using pagination."
    )

    map_object = folium.Map(
        location=[31.42, 34.39],
        zoom_start=10,
        tiles="OpenStreetMap",
        control_scale=True,
        prefer_canvas=True,
    )

    try:
        boundary = cached_get(
            base_url,
            "/layers/gaza_boundary/features",
            {"limit": 1},
        )

        boundary_layer = folium.GeoJson(
            boundary,
            name="Gaza Boundary",
            style_function=lambda _: {
                "color": "#334155",
                "weight": 2,
                "fillOpacity": 0,
            },
        )

        boundary_layer.add_to(map_object)

        bounds = boundary_layer.get_bounds()

        bbox = [
            bounds[0][1],
            bounds[0][0],
            bounds[1][1],
            bounds[1][0],
        ]

        if area_type is not None:
            area_geometry = cached_get(
                base_url,
                "/areas/geometry",
                {
                    "area_type": area_type,
                    "area_code": area_code,
                },
            )

            selected_boundary = folium.GeoJson(
                area_geometry,
                name="Selected Area",
                style_function=lambda _: {
                    "color": "#0284c7",
                    "weight": 4,
                    "fillOpacity": 0.04,
                },
            )

            selected_boundary.add_to(map_object)

            bounds = selected_boundary.get_bounds()

        map_object.fit_bounds(bounds)

    except APIError as error:
        st.error(str(error))
        return

    rows = []

    if not selected_layers:
        st.info("Select one or more layers to explore.")

    with st.spinner("Loading spatial features..."):

        for layer_name in selected_layers:
            label = layer_labels[layer_name]

            params = feature_query(
                limit,
                bbox,
                area_type,
                area_code,
            )

            try:
                collection = load_map_collection(
                    base_url, layer_name, params, show_all_debris,
                )

                added = add_spatial_layer(
                    map_object,
                    layer_name,
                    label,
                    collection,
                )

                if not added:
                    st.info(
                        f"No displayable features for {label}."
                    )

                rows.append(
                    {
                        "Layer": label,
                        "Returned features": collection[
                            "feature_count"
                        ],
                        "Matching features": collection[
                            "matched_count"
                        ],
                        "Limited": collection["truncated"],
                    }
                )

            except (APIError, ValueError) as error:
                st.warning(f"{label}: {error}")

    folium.LayerControl(
        collapsed=False
    ).add_to(map_object)

    st_folium(
        map_object,
        height=650,
        use_container_width=True,
        returned_objects=[],
        key="rubbleloop_interactive_map",
    )

    if rows:
        st.subheader("Displayed Layer Information")

        st.dataframe(
            rows,
            hide_index=True,
            width="stretch",
        )

        for row in rows:
            if row["Limited"]:
                st.warning(
                    f"{row['Layer']}: showing "
                    f"{row['Returned features']:,} of "
                    f"{row['Matching features']:,} "
                    "matching features. "
                    "Select a smaller geographic area "
                    "or increase the feature limit."
                )

    thematic_layers = [
        name
        for name in selected_layers
        if name in [
            "unep_debris_gaza",
            "unosat_buildings_gaza",
            "unosat_roads_gaza",
        ]
    ]

    if thematic_layers:
        st.subheader("Map Legends")

        columns = st.columns(len(thematic_layers))

        for column, layer_name in zip(
            columns,
            thematic_layers,
        ):
            with column:
                if layer_name == "unep_debris_gaza":
                    display_legend(
                        "Estimated Debris",
                        DEBRIS_LEGEND,
                    )

                elif layer_name == "unosat_buildings_gaza":
                    display_legend(
                        "Building Damage",
                        list(BUILDING_DAMAGE.values())
                        + [("Unknown", UNKNOWN_COLOR)],
                    )

                elif layer_name == "unosat_roads_gaza":
                    display_legend(
                        "Road Damage",
                        list(ROAD_DAMAGE.values())
                        + [("Unknown", UNKNOWN_COLOR)],
                    )

    context_layers = [
        name
        for name in selected_layers
        if name in LAYER_COLORS
    ]

    if context_layers:
        display_legend(
            "Context Layers",
            [
                (layer_labels[name], LAYER_COLORS[name])
                for name in context_layers
            ],
        )

    st.caption(
        "Features are selected using spatial intersection "
        "and are not clipped to the selected area. "
        "Debris colors represent visualization intervals, "
        "not official risk classifications. "
        "Damage observations and mapped roads do not "
        "establish structural safety or road passability."
    )

    st.caption(
        "Sources: UNEP debris estimates, UNOSAT damage "
        "assessments, OpenStreetMap, and administrative "
        "boundaries from the approved project datasets."
    )
