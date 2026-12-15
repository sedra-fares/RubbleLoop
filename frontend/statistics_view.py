"""Spatial statistics dashboard for RubbleLoop."""

import pandas as pd
import streamlit as st

from frontend.api_client import APIError


STATISTICS_ENDPOINTS = {
    "Debris Statistics": "/analysis/debris",
    "Building Damage": "/analysis/building-damage",
    "Residential Exposure": "/analysis/residential-exposure",
    "Population Exposure": "/analysis/population-exposure",
}


REQUIRED_FIELDS = {
    "Debris Statistics": (
        "total_cells",
        "known_cells",
        "missing_cells",
        "zero_cells",
        "positive_cells",
        "total_known_debris_tonnes",
        "mean_debris_tonnes",
        "median_debris_tonnes",
        "std_debris_tonnes",
        "min_debris_tonnes",
        "max_debris_tonnes",
        "percentiles",
    ),
    "Building Damage": (
        "total_buildings",
        "damage_class_distribution",
        "governorate_distribution",
        "municipality_distribution",
        "damage_by_governorate",
    ),
    "Residential Exposure": (
        "total_residential_areas",
        "total_residential_area_km2",
        "total_unosat_damage_sites",
        "exposed_damage_sites",
        "residential_areas_with_exposure",
        "exposure_by_residential_area",
        "damage_class_distribution",
    ),
    "Population Exposure": (
        "total_residential_zones",
        "total_estimated_population",
        "all_touched_total_estimated_population",
        "zonal_method",
        "population_by_residential_area",
    ),
}

DAMAGE_CLASS_LABELS = {
    "1": "Destroyed",
    "2": "Severely Damaged",
    "3": "Moderately Damaged",
    "4": "Possible Damage",
    "6": "No Visible Damage",
    "11": "Possible Damage from Adjacent Impact or Debris",
}


def damage_class_label(code):
    """Convert UNOSAT damage codes into readable labels."""

    code = str(code)

    return DAMAGE_CLASS_LABELS.get(
        code,
        f"Unclassified ({code})",
    )

def format_number(value, decimals=0):
    """Format numeric results without treating missing values as zero."""

    if value is None:
        return "N/A"

    return f"{value:,.{decimals}f}"


def area_label(row):
    """Provide identifiable labels for unnamed residential areas."""

    name = str(row.get("name") or "").strip()
    osm_id = str(row["osm_id"])

    if name:
        return f"{name} ({osm_id})"

    return f"OSM {osm_id}"


def load_statistics(client, section):
    """Retrieve and validate a statistics response."""

    data = client.get(STATISTICS_ENDPOINTS[section])

    if not isinstance(data, dict):
        raise ValueError("Unexpected statistics response format.")

    missing = [
        field
        for field in REQUIRED_FIELDS[section]
        if field not in data
    ]

    if missing:
        raise ValueError(
            "Missing statistics fields: " + ", ".join(missing)
        )

    return data


def show_chart(rows, label, value):
    """Display a readable bar chart with fixed axes."""

    if not rows:
        st.info("No records are available for this chart.")
        return

    frame = pd.DataFrame(rows)

    if label not in frame.columns or value not in frame.columns:
        raise ValueError("Unexpected chart data format.")

    frame[label] = frame[label].astype(str)

    category_axis = {
        "field": label,
        "type": "nominal",
        "title": label,
        "sort": frame[label].drop_duplicates().tolist(),
        "axis": {
            "labelAngle": 0,
            "labelLimit": 320,
        },
    }

    numeric_axis = {
        "field": value,
        "type": "quantitative",
        "title": value,
        "scale": {
            "zero": True,
        },
        "axis": {
    "format": ",.0f",
    "tickCount": 6,
},
    }

    horizontal = label in (
        "Residential Area",
        "Damage Class",
    )

    spec = {
        "mark": {
            "type": "bar",
            "cornerRadiusEnd": 3,
        },
        "height": (
            max(220, len(frame) * 36)
            if horizontal
            else 300
        ),
        "encoding": {
            "x": numeric_axis if horizontal else category_axis,
            "y": category_axis if horizontal else numeric_axis,
            "tooltip": [
                {
                    "field": label,
                    "type": "nominal",
                    "title": label,
                },
                {
                    "field": value,
                    "type": "quantitative",
                    "title": value,
                    "format": ",.2~f",
                },
            ],
        },
    }

    st.vega_lite_chart(
        frame,
        spec,
        width="stretch",
    )


def show_table(rows):
    """Display tabular results."""

    if rows:
        st.dataframe(
            rows,
            hide_index=True,
            width="stretch",
        )
    else:
        st.info("No records are available.")


def show_debris_statistics(data):
    """Display descriptive debris statistics."""

    st.header("Debris Distribution")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Estimated Debris (tonnes)",
        format_number(data["total_known_debris_tonnes"]),
    )

    col2.metric(
        "Total Cells",
        format_number(data["total_cells"]),
    )

    col3.metric(
        "Known Cells",
        format_number(data["known_cells"]),
    )

    col4.metric(
        "Missing Estimates",
        format_number(data["missing_cells"]),
    )

    st.divider()

    st.subheader("Debris Data Coverage")

    coverage = [
        {
            "Category": "Positive debris",
            "Cells": data["positive_cells"],
        },
        {
            "Category": "Zero recorded debris",
            "Cells": data["zero_cells"],
        },
        {
            "Category": "Missing estimate",
            "Cells": data["missing_cells"],
        },
    ]

    show_chart(coverage, "Category", "Cells")

    total = data["total_cells"]

    if total:
        missing_percentage = (
            data["missing_cells"] / total * 100
        )

        st.caption(
            f"Missing estimates represent "
            f"{missing_percentage:.2f}% of all cells."
        )

    st.subheader("Descriptive Statistics")

    metrics = {
        "Mean": "mean_debris_tonnes",
        "Median": "median_debris_tonnes",
        "Standard Deviation": "std_debris_tonnes",
        "Minimum": "min_debris_tonnes",
        "Maximum": "max_debris_tonnes",
    }

    rows = [
        {
            "Statistic": label,
            "Debris (tonnes)": format_number(
                data[key], 2
            ),
        }
        for label, key in metrics.items()
    ]

    show_table(rows)

    st.subheader("Debris Percentiles")

    percentiles = [
        {
            "Percentile": f"P{key}",
            "Debris (tonnes)": value,
        }
        for key, value in data["percentiles"].items()
    ]

    show_chart(
        percentiles,
        "Percentile",
        "Debris (tonnes)",
    )

    st.caption(
        "Source: UNEP debris estimates, 8 July 2025. "
        "Missing estimates are excluded from debris totals "
        "and are not equivalent to zero debris."
    )


def show_building_damage(data):
    """Display UNOSAT building damage distributions."""

    st.header("Building Damage Distribution")

    st.metric(
        "Total Damage-site Records",
        format_number(data["total_buildings"]),
    )

    distribution = data["damage_class_distribution"]

    destroyed = next(
        (
            row
            for row in distribution
            if row["damage_class"] == 1
        ),
        None,
    )

    severe = next(
        (
            row
            for row in distribution
            if row["damage_class"] == 2
        ),
        None,
    )

    col1, col2 = st.columns(2)

    col1.metric(
        "Destroyed",
        format_number(
            destroyed["building_count"]
            if destroyed else 0
        ),
    )

    col2.metric(
        "Severely Damaged",
        format_number(
            severe["building_count"]
            if severe else 0
        ),
    )

    st.subheader("Damage Classification")

    damage_rows = [
        {
            "Damage Class": row["damage_label"],
            "Records": row["building_count"],
            "Percentage": round(row["percentage"], 2),
        }
        for row in distribution
    ]

    show_chart(
        damage_rows,
        "Damage Class",
        "Records",
    )

    show_table(damage_rows)

    st.divider()

    st.subheader("Distribution by Governorate")

    governorate_rows = [
        {
            "Governorate": row["category"],
            "Records": row["building_count"],
            "Percentage": round(row["percentage"], 2),
        }
        for row in data["governorate_distribution"]
    ]

    show_chart(
        governorate_rows,
        "Governorate",
        "Records",
    )

    show_table(governorate_rows)

    with st.expander("Damage Classes by Governorate"):
        show_table(data["damage_by_governorate"])

    with st.expander("Distribution by Municipality"):
        show_table(data["municipality_distribution"])

    st.caption(
        "Source: UNOSAT building damage assessment, "
        "8 July 2025. Damage classifications do not "
        "establish current structural safety."
    )


def show_residential_exposure(data):
    """Display damage-site exposure within residential areas."""

    st.header("Residential Exposure")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Residential Areas",
        format_number(data["total_residential_areas"]),
    )

    col2.metric(
        "Total Area (km²)",
        format_number(
            data["total_residential_area_km2"], 2
        ),
    )

    col3.metric(
        "Exposed Damage Sites",
        format_number(data["exposed_damage_sites"]),
    )

    col4.metric(
        "Areas with Exposure",
        format_number(
            data["residential_areas_with_exposure"]
        ),
    )

    st.subheader("Exposure by Residential Area")

    rows = [
        {
            "Residential Area": area_label(row),
            "OSM ID": str(row["osm_id"]),
            "Area (km²)": round(row["area_km2"], 3),
            "Exposed Sites": row["exposed_site_count"],
        }
        for row in data["exposure_by_residential_area"]
    ]

    rows.sort(
        key=lambda row: row["Exposed Sites"],
        reverse=True,
    )

    show_chart(
        rows[:10],
        "Residential Area",
        "Exposed Sites",
    )

    st.caption("Chart shows up to 10 residential areas.")

    show_table(rows)

    st.subheader("Exposed Damage Class Distribution")

    damage_rows = [
        {
            "Damage Class": damage_class_label(row["damage_class"]),
            "Records": row["count"],
            "Percentage": round(row["percentage"], 2),
        }
        for row in data["damage_class_distribution"]
    ]

    show_chart(
        damage_rows,
        "Damage Class",
        "Records",
    )

    show_table(damage_rows)

    st.caption(
        "Exposure is based on damage-site locations "
        "within mapped residential polygons. "
        "It is not a count of affected people."
    )


def show_population_exposure(data):
    """Display WorldPop residential-zone population estimates."""

    st.header("Population Exposure")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Residential Zones",
        format_number(data["total_residential_zones"]),
    )

    col2.metric(
        "Estimated Population",
        format_number(
            data["total_estimated_population"]
        ),
    )

    col3.metric(
        "All-touched Estimate",
        format_number(
            data["all_touched_total_estimated_population"]
        ),
    )

    st.caption(
        f"Primary zonal method: {data['zonal_method']}"
    )

    st.subheader("Population by Residential Area")

    rows = [
        {
            "Residential Area": area_label(row),
            "OSM ID": str(row["osm_id"]),
            "Estimated Population": round(
                row["estimated_population"], 2
            ),
            "All-touched Estimate": round(
                row["all_touched_estimated_population"], 2
            ),
            "Valid Pixels": row["valid_pixel_count"],
            "NoData Pixels": row["nodata_pixel_count"],
        }
        for row in data["population_by_residential_area"]
    ]

    rows.sort(
        key=lambda row: row["Estimated Population"],
        reverse=True,
    )

    show_chart(
        rows[:10],
        "Residential Area",
        "Estimated Population",
    )

    st.caption("Chart shows up to 10 residential zones.")

    show_table(rows)

    st.warning(
        "WorldPop estimates represent modeled population "
        "within mapped residential zones. They are not "
        "verified current population counts or estimates "
        "of casualties or displaced people."
    )

    st.caption(
        "The all-touched estimate is provided for "
        "methodological sensitivity comparison."
    )


def show_statistics(client):
    """Render the spatial statistics dashboard."""

    st.title("Spatial Statistics")

    st.write(
        "Explore debris estimates, building damage, "
        "residential exposure, and population statistics "
        "from the spatial analysis backend."
    )

    section = st.radio(
        "Statistics Category",
        list(STATISTICS_ENDPOINTS),
        horizontal=True,
        key="statistics_section",
    )

    st.caption(
        "Statistics describe the configured Gaza datasets "
        "and mapped residential areas, independently "
        "of the Interactive Map display limits."
    )

    st.button(
        "Refresh statistics",
        key="refresh_statistics",
    )

    renderers = {
        "Debris Statistics": show_debris_statistics,
        "Building Damage": show_building_damage,
        "Residential Exposure": show_residential_exposure,
        "Population Exposure": show_population_exposure,
    }

    try:
        with st.spinner("Loading spatial analysis results..."):
            data = load_statistics(client, section)

        renderers[section](data)

    except APIError as error:
        st.error(str(error))

    except (ValueError, KeyError, TypeError):
        st.error(
            "Unable to display the statistics response. "
            "Check the backend response format."
        )