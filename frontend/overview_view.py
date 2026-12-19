"""Editorial overview backed by published RubbleLoop endpoints."""

from concurrent.futures import ThreadPoolExecutor

import streamlit as st

from frontend.workspace_delivery import source_records, show_source

from frontend.api_client import APIError
from frontend.components import metric_cards
from frontend.map_view import cached_get
from frontend.navigation import navigate
from frontend.theme import ASSETS_DIR, asset_data_uri

METRICS = (
    ("debris", "Debris", "/analysis/debris", "total_known_debris_tonnes", "metric tonnes (estimated)"),
    ("buildings", "Buildings", "/analysis/building-damage", "total_buildings", "damage-site records"),
    ("roads", "Roads", "/layers/unosat_roads_gaza/metadata", "feature_count", "assessed road segments"),
    ("population", "Residential population", "/analysis/population-exposure", "total_estimated_population", "WorldPop · mapped zones only (2025)"),
)


def overview_metrics(fetch):
    """Read each metric independently so one missing dataset leaves other cards usable."""
    def load(metric):
        glyph, label, path, field, unit = metric
        try:
            payload = fetch(path)
        except APIError:
            payload = None
        value = payload.get(field) if isinstance(payload, dict) else None
        if type(value) not in (int, float) or value < 0:
            value = None
        return glyph, label, value, unit

    with ThreadPoolExecutor(max_workers=len(METRICS)) as pool:
        return list(pool.map(load, METRICS))


OVERVIEW_KEYS = (
    ("debris", "Debris", "debris", "total_known_debris_tonnes", "metric tonnes (estimated)"),
    ("buildings", "Buildings", "building_damage", "total_buildings", "assessed sites"),
    ("roads", "Roads", "road_damage", "assessed_road_segments", "assessed segments"),
    ("population", "Residential population", "population_exposure",
     "total_estimated_population", "estimated people · mapped zones only"),
)


def workspace_overview(payload):
    sections = {s["key"]: s for s in payload.get("sections", [])}
    cards = []
    for icon, label, section, key, unit in OVERVIEW_KEYS:
        group = sections.get(section, {})
        metrics = {m["key"]: m for m in group.get("metrics", [])} if group.get("status") == "available" else {}
        cards.append((icon, label, metrics.get(key, {}).get("value"), unit))
    return cards


def show_overview(client, connected, layer_labels):
    with st.container(key="rl_overview"):
        artwork = ASSETS_DIR / "images/recovery-hero.webp"
        art = (
            f'<figure><img src="{asset_data_uri("images/recovery-hero.webp", "image/webp")}" '
            'alt="Illustration of damaged buildings, a thematic map, and a seedling growing among rubble">'
            '<figcaption>Illustrative imagery</figcaption></figure>'
            if artwork.is_file() else '<div class="rl-art-placeholder">Recovery illustration pending</div>'
        )
        with st.container(key="rl_hero"):
            copy, visual = st.columns([1.13, 1], vertical_alignment="center")
            with copy:
                st.html("""
                    <div class="rl-hero-copy">
                        <p class="rl-eyebrow">FROM DEBRIS TO RECOVERY</p>
                        <h1><span>Rebuilding through</span> <span>spatial intelligence.</span></h1>
                        <p class="rl-deck">AI-powered decision support for Gaza’s reconstruction.</p>
                    </div>
                """)
                st.button("Explore with AI →", type="primary", key="rl_explore",
                          on_click=navigate, args=("workspace",))
            with visual:
                st.html(art)

        payload = {}
        if connected:
            try:
                payload = cached_get(client.base_url, "/workspace/overview")
            except APIError:
                st.warning("Overview statistics unavailable.")
        cards = workspace_overview(payload)
        st.html(metric_cards(cards, compact=True))
        st.html(f"""
            <div class="rl-landscape">
                <p>Understand. Analyze. Prioritize.</p>
                <img src="{asset_data_uri('landscape.svg', 'image/svg+xml')}" alt="">

            </div>
        """)

        with st.expander("Metric sources, dates and limitations"):
            st.caption("The WorldPop estimate covers mapped residential zones. It does not represent total Gaza population.")
            sections = payload.get("sections", [])
            for section in sections:
                if section["status"] != "available":
                    st.caption(f"{section['key'].replace('_', ' ').capitalize()} · {section.get('message') or section['status']}")
            if sections:
                try:
                    for source in source_records(client.base_url, [k for s in sections for k in s["source_ids"]]):
                        show_source(source)
                except APIError:
                    st.info("Source metadata is unavailable.")
        with st.expander("System diagnostics"):
            st.write("Backend connected" if connected else "Backend unavailable")
            st.button("Refresh connection", on_click=cached_get.clear)
            if connected:
                try:
                    info, layers = client.info(), client.layers()
                    if isinstance(info, dict) and isinstance(layers, dict):
                        st.caption(f"Backend version {info.get('version', 'Unknown')}")
                        st.dataframe([
                            {"Dataset": layer_labels.get(name, name), "Layer ID": name,
                             "Status": "Available" if available is True else "Unavailable"}
                            for name, available in layers.items()
                        ], hide_index=True)
                except APIError:
                    st.warning("Dataset availability could not be loaded.")
            st.caption("Results support exploratory reconstruction planning. Population figures are modelled estimates.")
