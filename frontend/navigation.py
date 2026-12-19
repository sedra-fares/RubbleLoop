"""Two-page application navigation with in-session transitions."""

import streamlit as st

from frontend.theme import logo_data_uri

PAGES = {"overview": "Overview", "workspace": "AI Workspace"}


def navigate(page):
    """Keep the URL shareable while preserving the Streamlit session."""
    st.query_params["page"] = page


def render_navigation():
    """Render the branded header and return the selected route."""
    route = st.query_params.get("page", "overview")
    page = route if route in PAGES else "overview"
    with st.container(key="rl_header"):
        brand, overview, workspace = st.columns([6.4, 1.15, 1.6], vertical_alignment="center")
        with brand:
            st.html(f"""
                <div class="rl-brand">
                    <img src="{logo_data_uri()}" alt="">
                    <span>RubbleLoop</span>
                    <small>FROM DEBRIS TO RECOVERY</small>
                </div>
            """)
        for column, (route, label) in zip((overview, workspace), PAGES.items()):
            with column:
                st.button(
                    label, key=f"rl_nav_{route}", on_click=navigate, args=(route,),
                    type="primary" if page == route else "secondary",
                    width="stretch",
                )
    return page
