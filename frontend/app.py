"""RubbleLoop Streamlit entry point."""

import streamlit as st

from frontend.api_client import APIClient, APIError
from frontend.navigation import render_navigation
from frontend.overview_view import show_overview
from frontend.theme import ASSETS_DIR, apply_theme

LAYER_LABELS = {
    "gaza_boundary": "Gaza boundary",
    "osm_roads_gaza": "Road network",
    "osm_buildings_gaza": "Buildings",
    "unosat_buildings_gaza": "Building damage",
    "unosat_roads_gaza": "Road damage",
    "unep_debris_gaza": "Debris estimates",
    "residential_areas_gaza": "Residential areas",
    "critical_facility_points_gaza": "Critical facility points",
    "critical_facility_polygons_gaza": "Critical facility polygons",
}

st.set_page_config(
    page_title="RubbleLoop",
    page_icon=str(ASSETS_DIR / "logo.svg"),
    layout="wide",
    initial_sidebar_state="collapsed",
)

apply_theme()
page = render_navigation()
client = APIClient()
try:
    health = client.health()
    connected = isinstance(health, dict) and health.get("status") == "ok"
except APIError:
    connected = False

if page == "overview":
    show_overview(client, connected, LAYER_LABELS)
else:
    from frontend.workspace_view import show_workspace

    show_workspace(client, connected, LAYER_LABELS)
