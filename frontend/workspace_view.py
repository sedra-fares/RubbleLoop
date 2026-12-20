"""Integrated assistant, map and analytical results page."""

from frontend.workspace_delivery import delivery_selection, exact_features, source_records, show_source
from frontend.response_view import analysis_groups, coverage_note, group_label, visualization_for
from frontend.spatial_results import cluster_shapes, priority_shapes, DAMAGE
from frontend.workspace_state import remember, viewport_id

from frontend.map_view import select_geographic_area, cached_get, area_label

import streamlit as st
from streamlit_folium import st_folium

from frontend.api_client import APIClient, APIError
from frontend.assistant_view import (
    MAX_QUESTION_LENGTH, STATE_KEY, ask_question, assistant_ready,
    clear_conversation, new_conversation, render_turn,
)
from frontend.components import icon, metric_cards, results_table
from frontend.hotspots_view import (
    filter_features, load_hotspots, ranked_clusters,
)
from frontend.priority_view import (
    load_priority, ranking_rows, criterion_rows, ranking_chart_spec,
)
from frontend.statistics_view import show_chart, show_statistics
from frontend.theme import ASSETS_DIR
from frontend.workspace_map import damage_window, BOUNDARY, DEBRIS, PRIORITY, SOURCES, build_workspace_map, result_layers

QUESTIONS = (
    "How much debris is in Jabalia?",
    "Where are the major debris hotspots?",
    "Which residential areas should be prioritized?",
    "ما توزيع أضرار المباني في قطاع غزة؟",
)
ASSISTANT = "Assistant results"
EXPLORE = "Explore map"
PRIORITIES = "Reconstruction priorities"
HOTSPOTS = "Debris hotspots"
MODES = (ASSISTANT, EXPLORE, PRIORITIES, HOTSPOTS)


@st.cache_data(ttl=300, show_spinner=False)
def load_analysis(base_url, mode, eps=250.0, samples=5, dissolved=False):
    """Render independent live analyses through the existing validated joins."""
    client = APIClient(base_url=base_url)
    if mode == PRIORITIES:
        summary, rows = load_priority(client)
        try:
            features = priority_shapes(client, rows)
        except (APIError, ValueError, KeyError, TypeError):
            features = None
        metrics = [
            ("buildings", "Mapped residential areas", summary["total_residential_areas"], "areas ranked"),
            ("chart", "Highest priority score", rows[0]["final_priority_score"] if rows else None, "out of 100"),
            ("chart", "Mean priority score", summary["average_priority_score"], "out of 100"),
        ]
        return metrics, ranking_rows(rows), features, (summary, rows)
    result = load_hotspots(client, eps, samples)
    try:
        features = cluster_shapes(client, result, dissolved)
    except (APIError, ValueError, KeyError, TypeError):
        features = None
    rows = [
        {"Cluster": f"Cluster {row['cluster_id']}", "Cells": row["cell_count"],
         "Known cells": row["known_debris_cells"], "Missing cells": row["missing_debris_cells"], "Mean debris (tonnes)": row["mean_debris_tonnes"],
         "Known debris (tonnes)": row["total_known_debris_tonnes"] if row["known_debris_cells"] else None}
        for row in ranked_clusters(result)
    ]
    metrics = [
        ("debris", "Debris clusters", result["cluster_count"], "DBSCAN clusters"),
        ("layers", "Debris cells", result["total_cells"], "input cells"),
        ("chart", "Noise cells", result["noise_cells"], "unassigned cells"),
    ]
    return metrics, rows, features, result


def show_chat(client, connected, conversation, mode_key, result_available):
    with st.container(key="rl_chat"):
        st.html(f"""
            <div class="rl-assistant-heading">
                <div>{icon("assistant")}</div>
                <section><h1>Spatial Assistant</h1>
                <p>Ask about Gaza’s debris, damage and reconstruction in Arabic or English.</p></section>
            </div>
        """)
        ready = False
        if connected:
            try:
                ready = assistant_ready(client)
            except (APIError, ValueError):
                pass
        if not ready:
            st.warning("Assistant unavailable. · المساعد غير متاح." if connected else "Backend unavailable. · الخادم غير متاح.")
        if conversation["expired"]:
            st.warning("This session expired. Start a new conversation to continue.")
        if st.button("New conversation", key="rl_new", icon=":material/add:",
                     disabled=bool(conversation["session_id"]) and not connected and not conversation["expired"]):
            try:
                clear_conversation(client, conversation)
            except (APIError, ValueError):
                st.error("The conversation was retained because the backend session could not be cleared.")
            else:
                saved = st.session_state.get("rl_preferences", {})
                for key in list(saved):
                    if key.startswith(("rl_layers_Assistant results", "rl_analysis_")):
                        saved.pop(key)
                st.session_state["rl_reset_mode"] = mode_key
                st.rerun()

        turns = conversation["turns"]
        with st.container(height=345, border=False, key="rl_transcript", autoscroll=False):
            if not turns:
                st.html(f"""
                    <div class="rl-empty-chat">{icon("layers")}
                    <h2>Explore the spatial data</h2>
                    <p>Ask a question or choose one below to start an analysis.</p></div>
                """)
            if len(turns) > 1:
                with st.expander("Earlier messages"):
                    for index, turn in enumerate(turns[:-1], 1):
                        render_turn(turn, index=index, avatar=str(ASSETS_DIR / "logo.svg"))
            if turns:
                render_turn(turns[-1], mapped=result_available, avatar=str(ASSETS_DIR / "logo.svg"))
        enabled = ready and not conversation["expired"]
        suggestions = st.expander("Suggested questions", expanded=not turns, key=f"rl_suggestions_{bool(turns)}")
        picked = None
        for index, prompt in enumerate(QUESTIONS):
            if suggestions.button(prompt, key=f"rl_prompt_{index}", disabled=not enabled,
                         width="stretch"):
                picked = prompt
        typed = st.chat_input("Ask a follow-up question…", max_chars=MAX_QUESTION_LENGTH,
                              disabled=not enabled, key="rubbleloop_assistant_question")
        if picked or typed:
            if not (picked or typed).strip():
                st.warning("Enter a question before sending.")
                return
            with st.spinner("Analyzing your question… · جارٍ التحليل"):
                ask_question(client, conversation, picked or typed)
            st.session_state["rl_reset_mode"] = mode_key
            st.rerun()


def record_display(row):
    """Format for display only, retaining source precision and identifiers in the response."""
    headings = {
        "osm_id": "OSM ID", "area_km2": "Area (km\u00b2)", "fclass": "Feature class",
        "estimated_population": "Pixel-center estimate (people)",
        "all_touched_estimated_population": "All-touched estimate (people)",
        "percentage": "Share (%)",
    }
    display = {}
    for key, value in row.items():
        if key == "_analysis_id":
            continue
        if type(value) is float:
            if 0 < abs(value) < 0.0001:
                value = f"{value:.3g}"
            else:
                value = f"{value:,.4f}".rstrip("0").rstrip(".")
        display[headings.get(key, key.replace("_", " ").capitalize())] = value
    return display


def results_panel(metrics, rows, mode, view, visualization, tools, ready, details, groups, coverage, sources=()):
    priority = mode == PRIORITIES or (bool(rows) and "Priority score" in rows[0])
    with st.container(key="rl_results"):
        if groups and any(g["status"] != "available" for g in groups):
            st.caption(" · ".join(group_label(g) for g in groups if g["status"] != "available"))
        if any(
            "first 5,000 road segments" in limitation.casefold()
            for group in groups
            for limitation in group.get("limitations", [])
        ):
            st.warning(
                "The map shows only the first 5,000 road segments. "
                "This subset is not complete or statistically representative; "
                "aggregate statistics cover all road segments."
            )
        for warning in view.warnings:
            st.caption(warning)
        labels = {g["id"]: group_label(g) for g in groups}
        if "get_debris_statistics" in tools:
            st.caption("Debris statistics summarize grid cells. This analysis returns no map layer.")
        metric_sections = {}
        for item in visualization.get("metrics", []):
            metric_sections.setdefault(item.get("_analysis_id"), []).append(
                ("chart", item["label"], item["value"], item["unit"])
            )
        tabs = st.tabs(["Statistics", "Charts", "Priority ranking" if priority else "Feature details", "Sources"])
        with tabs[0]:
            if metrics and len(metric_sections) > 1:
                for key, cards in metric_sections.items():
                    st.caption(labels.get(key, key))
                    st.html(metric_cards(cards))
            elif metrics:
                st.html(metric_cards(metrics))
            else:
                if mode == EXPLORE:
                    st.info("No features displayed.")
                elif mode != ASSISTANT or ready:
                    st.info("No structured statistics were returned. · لم تُرجع الخدمة إحصاءات منظّمة.")
                else:
                    st.info("Ask a spatial question or select an analysis to see statistics.")
        with tabs[1]:
            if priority and rows:
                st.vega_lite_chart(rows[:10], ranking_chart_spec(), width="stretch")
            elif mode == HOTSPOTS and rows:
                show_chart([row for row in rows[:10] if row["Known debris (tonnes)"] is not None],
                           "Cluster", "Known debris (tonnes)")
            else:
                chart_groups = {}
                for metric in visualization.get("metrics", []):
                    comparison_group = metric.get("comparison_group")
                    value = metric.get("value")
                    unit = metric.get("unit")
                    if (
                        isinstance(comparison_group, str)
                        and isinstance(unit, str)
                        and type(value) in (int, float)
                    ):
                        chart_groups.setdefault(
                            (comparison_group, unit),
                            [],
                        ).append(metric)
                charts_shown = False
                for (comparison_group, unit), group_metrics in chart_groups.items():
                    residential = comparison_group in {
                        "population_by_residential_area", "exposed_building_sites_by_residential_area"
                    }
                    building = comparison_group == "building_damage_records_by_category"
                    axis = "Residential Area" if residential else "Category" if building else "Measure"
                    value = unit.capitalize() if residential or building else "Value"
                    data = [
                        {axis: metric["label"].split(" - ", 1)[-1] if residential or building else metric["label"],
                         value: metric["value"]}
                        for metric in group_metrics
                    ]
                    if len(data) >= 2:
                        st.caption(f"{comparison_group.replace('_', ' ').capitalize()} · {unit}")
                        show_chart(data, axis, value)
                        charts_shown = True
                if not charts_shown:
                    st.info("No comparable same-meaning measurements are available.")
        with tabs[2]:
            if coverage:
                st.caption(coverage)
            if groups:
                st.html(results_table([{
                    "Analysis": g["id"], "Tool": g["tool"], "Status": g["status"],
                    "Scope": g.get("scope_label")
                    or ", ".join(a.get("name") or a["area_code"] for a in g["areas"])
                    or "Not supplied",
                    "Metrics": len(g["metrics"]), "Layer references": len(g["layers"]),
                    "Limitations": " · ".join(g.get("limitations", [])),
                } for g in groups], "Analysis groups"))
            if details:
                st.caption(details["label"])
                st.html(results_table(details["criteria"], "Selected analysis details"))
            sections = {}
            for row in visualization.get("records", []):
                sections.setdefault(row.get("_analysis_id"), []).append(record_display(row))
            display_rows = rows or ([] if sections else view.rows)
            if display_rows:
                st.html(results_table(display_rows, "Priority ranking" if priority else "Feature details"))
            elif sections:
                for key, section in sections.items():
                    if key:
                        st.caption(labels.get(key, key))
                    st.html(results_table(section, labels.get(key, key or "Feature details")))
            if mode == EXPLORE:
                st.caption("Select a feature on the map to inspect its attributes. Intersecting features retain their original geometry.")
            if not (display_rows or sections or view.warnings or groups):
                st.info("No feature details are available.")
        with tabs[3]:
            for source in sources:
                show_source(source)
            analysis_sources = [PRIORITY] if priority else [DEBRIS] if mode == HOTSPOTS else []
            if visualization.get("metrics"):
                analysis_sources.extend(result_layers(visualization, tools))
            for layer in dict.fromkeys([*view.layers, *analysis_sources, *(ref["layer_name"] for ref in visualization.get("layers", []))]):
                if layer in SOURCES:
                    publisher, date, url = SOURCES[layer]
                    st.markdown(f"[{publisher}]({url}) · {date}" if url else f"{publisher} · {date}")
            if "get_debris_clusters" in tools and not sources:
                st.caption("Referenced hotspot cells use the debris-tonnage legend. Select Debris hotspots for cluster colors.")
            if "get_road_damage" in tools:
                st.caption("UNOSAT road assessment · 8 July 2025 · Gaza-wide analysis")
            if "get_cluster_facility_proximity" in tools:
                st.caption("UNEP debris cells and OpenStreetMap facility point records. Proximity does not establish suitability.")
            if "get_building_damage" in tools:
                st.caption("UNOSAT building assessments · 8 July 2025")
            if tools:
                st.text("Assistant tools: " + ", ".join(tools))
            for note in visualization.get("limitations", []):
                st.text(note)
            if priority:
                st.caption("Relative planning scores for mapped residential areas.")
            elif mode == HOTSPOTS:
                st.caption("DBSCAN groups nearby cell centroids. Noise indicates unassigned cells.")
            if not (tools or view.layers):
                st.info("Sources will appear when data is available.")


@st.dialog("Spatial statistics", width="large")
def statistics_dialog(client):
    show_statistics(client)


def refresh_data():
    cached_get.clear()
    load_analysis.clear()
    exact_features.clear()
    damage_window.clear()


def with_area_names(base_url, visualization):
    """Resolve label text only by matching a typed code in the public area list."""
    paths = {"locality": "localities", "neighborhood": "neighborhoods", "governorate": "governorates"}
    for area in visualization.get("areas", []):
        if not area.get("name"):
            kind = area["area_type"]
            try:
                records = cached_get(base_url, "/areas/" + paths[kind])
                for record in records:
                    if isinstance(record, dict) and str(record.get(kind + "_code")) == area["area_code"]:
                        area["name"] = area_label(record)
                        break
            except (TypeError, APIError):
                pass


def map_controls(client, connected, labels, mode, visualization, tools, turn):
    """One picker controls visibility, geographic scope and feature limits."""
    areas = []
    if mode == EXPLORE and connected:
        try:
            areas = select_geographic_area(client.base_url, stacked=True)
        except (APIError, ValueError, TypeError, KeyError):
            st.warning("Administrative filters are unavailable. Showing the Gaza extent.")
    show_area = remember(st.checkbox, mode + "_boundary", "Show selected boundary", initial=True) if areas or visualization.get("areas") else True
    try:
        available = cached_get(client.base_url, "/layers") if connected else {}
    except APIError:
        available = {}
    options = [key for key in labels if isinstance(available, dict) and available.get(key) is True]
    targets = result_layers(visualization, tools)
    if mode == EXPLORE or (mode == ASSISTANT and not turn):
        targets.add(DEBRIS)
    if "get_priority_ranking" in tools:
        targets.discard("residential_areas_gaza")
    defaults = [key for key in options if key in targets or key == BOUNDARY]
    scope = f"{mode}_{turn}" if mode == ASSISTANT else mode
    selected = []
    if options:
        selected = remember(st.multiselect, f"rl_layers_{scope}", "Visible layers", options,
                            initial=defaults, format_func=labels.__getitem__)
    if connected and len(options) < len(labels):
        st.caption("Unavailable datasets · " + ", ".join(labels[k] for k in labels if k not in options))
    limit = remember(st.select_slider, mode + "_limit", "Feature limit per layer",
                     [100, 250, 500, 1000, 2000, 5000], initial=1000)
    complete = remember(st.checkbox, mode + "_all", "Show all matching debris cells",
                        initial=True, disabled=DEBRIS not in selected)
    enriched = False
    if mode == EXPLORE and not areas and DAMAGE.keys() & set(selected):
        enriched = remember(st.checkbox, "rl_enriched", "Use analysis GeoJSON for damage layers",
                            initial=False, help="Downloads full Gaza collections. The display limit still applies.")
    st.button("Refresh data", on_click=refresh_data)
    if st.button("Spatial statistics", disabled=not connected):
        statistics_dialog(client)
    return areas, selected, limit, complete, show_area, enriched


def show_workspace(client, connected, labels):
    conversations = st.session_state.setdefault(STATE_KEY, {})
    conversation = conversations.setdefault(client.base_url, new_conversation())
    turns = conversation["turns"]
    reply = turns[-1]["reply"] if turns else None
    mode_key = f"rl_mode_{client.base_url}"
    if st.session_state.pop("rl_reset_mode", None) == mode_key:
        st.session_state[mode_key] = ASSISTANT
        st.session_state.setdefault("rl_preferences", {})[mode_key] = ASSISTANT
    with st.container(key="rl_workspace"):
        left, right = st.columns([31, 69], gap="small")
        with right:
            with st.container(key="rl_map_options"):
                selection, controls = st.columns([2, 1], vertical_alignment="center")
                mode = remember(selection.selectbox, mode_key, "Analysis", MODES, label_visibility="collapsed")
                active = reply if mode == ASSISTANT else None
                groups = analysis_groups(active)
                coverage = coverage_note(active)
                with controls.popover("Map layers", icon=":material/layers:", width="stretch"):
                    chosen = None
                    official = isinstance(active, dict) and "workspace" in active
                    if len(groups) > 1:
                        names = {g["id"]: group_label(g) for g in groups}
                        choices = [None, *names]
                        chosen = remember(st.selectbox, f"rl_analysis_{len(turns)}", "Assistant analysis",
                                          choices, format_func=lambda k: names.get(k, "All analyses"))
                    elif official and groups:
                        chosen = groups[0]["id"]
                    visualization = visualization_for(active, chosen)
                    exact, ids, delivery_warnings, focus_delivery = [], [], [], False
                    if official:
                        areas, ready_refs, ids, delivery_warnings, focus_delivery = delivery_selection(active, chosen)
                        # The backend can fall back to aggregate delivery when analysis entries have no display data.
                        if not areas and not ready_refs and any(
                            g["analysis_id"] is None for g in (active.get("workspace") or {}).get("groups", [])
                        ):
                            areas, ready_refs, ids, delivery_warnings, focus_delivery = delivery_selection(active, None)
                            from frontend.response_view import fields
                            visualization = fields(active["visualization"])
                        visualization.update(areas=areas, layers=[])
                        names = {index: profile.get("label", ref["layer_name"])
                                 for index, (ref, profile) in enumerate(ready_refs)}
                        if names:
                            visible = remember(st.multiselect, f"rl_exact_{len(turns)}_{chosen}", "Visible result layers",
                                               list(names), initial=list(names), format_func=names.__getitem__)
                            exact = [ready_refs[index] for index in visible]
                    if connected:
                        with_area_names(client.base_url, visualization)
                    tools = [g["tool"] for g in groups if g["status"] == "available"
                             and (chosen is None or g["id"] == chosen)]
                    if active and active.get("success") and not active.get("analyses"):
                        tools = active["tools_used"]
                    target = viewport_id(client.base_url, mode, visualization.get("areas", []),
                                         visualization.get("layers", []), sorted(tools) if turns else ["initial"])
                    areas, selected, limit, complete, show_area, enriched = map_controls(
                        client, connected, labels, mode, visualization, [] if official else tools, target if turns else None,
                    )
                    if mode == EXPLORE:
                        visualization = {"areas": areas}
                    metrics = [("chart", item["label"], item["value"], item["unit"])
                               for item in visualization.get("metrics", [])]
                    rows, priority_features, hotspots = [], [], []
                    details, selected_id, focus = None, None, False
                    priority_ids = {
                        value for ref in visualization.get("layers", [])
                        if ref["layer_name"] == "residential_areas_gaza" and ref["id_field"] == "osm_id"
                        and "get_priority_ranking" in tools
                        for value in ref["feature_ids"]
                    }
                    problem = None
                    cluster = None
                    dissolved = False
                    eps, samples = None, None
                    try:
                        if connected and (mode == PRIORITIES or priority_ids):
                            totals, ranking, features, (summary, raw) = load_analysis(client.base_url, PRIORITIES)
                            rows = [row for row in ranking if not priority_ids or row["OSM ID"] in priority_ids]
                            priority_features = [f for f in features or [] if not priority_ids or f["properties"]["osm_id"] in priority_ids]
                            if features is None or (priority_ids and len(priority_features) != len(priority_ids)):
                                problem = "Some priority geometries are missing or inconsistent. Only verified results are shown."
                            if mode == PRIORITIES:
                                metrics = totals
                            names = {row["OSM ID"]: row["Residential Area"] for row in rows}
                            selected_id = remember(st.selectbox, mode + "_residential", "Residential area", [None, *names],
                                                       format_func=lambda key: names.get(key, "All ranked areas"))
                            focus = remember(st.checkbox, mode + "_focus", "Show selected area only", initial=False, disabled=not selected_id) and bool(selected_id)
                            if focus:
                                priority_features = [f for f in priority_features if f["properties"]["osm_id"] == selected_id]
                            if rows:
                                record = next(row for row in raw if str(row["osm_id"]) == (selected_id or rows[0]["OSM ID"]))
                                details = {"label": names[str(record["osm_id"])],
                                           "criteria": criterion_rows(record, summary["weights"])}
                            if not remember(st.checkbox, mode + "_scores", "Show priority scores", initial=True):
                                priority_features = []
                        elif connected and mode == HOTSPOTS:
                            eps = remember(st.number_input, "rl_eps", "DBSCAN distance (m)", 1.0, 2000.0, initial=250.0, step=25.0)
                            samples = remember(st.number_input, "rl_samples", "Minimum samples", 1, 100, initial=5)
                            dissolved = remember(st.checkbox, "rl_dissolved", "Show cluster outlines instead of cells", initial=False)
                            metrics, rows, features, result = load_analysis(client.base_url, mode, eps, samples, dissolved)
                            st.caption(f"DBSCAN · {result['eps']:g} m · {result['min_samples']} samples · {result['crs']}")
                            ids = [row["cluster_id"] for row in ranked_clusters(result)]
                            if not ids:
                                st.info("No clusters found with these parameters.")
                            if not dissolved and result["noise_cells"]:
                                ids.append(-1)
                            cluster = remember(st.selectbox, f"rl_cluster_{eps}_{samples}_{dissolved}", "Map cluster", [None, *ids],
                                format_func=lambda key: "All clusters" if key is None else "Noise" if key == -1 else f"Cluster {key}")
                            noise = remember(st.checkbox, "rl_noise", "Show noise cells", initial=True, disabled=dissolved or cluster is not None)
                            if features is None:
                                problem = "Cluster geometry is unavailable or inconsistent. Statistics remain available."
                            hotspots = filter_features(features or [], cluster, noise)
                            focus = cluster is not None
                            if cluster is not None and cluster != -1:
                                item = rows[ids.index(cluster)]
                                details = {"label": item["Cluster"], "criteria": [item]}
                                metrics = [("chart", label, item[label], item["Cluster"])
                                           for label in ("Cells", "Known debris (tonnes)", "Missing cells")]
                            if not remember(st.checkbox, "rl_clusters", "Show clusters", initial=True):
                                hotspots = []
                    except (APIError, ValueError, KeyError, TypeError):
                        problem = "The selected analysis could not be loaded."
            scope = viewport_id(client.base_url, mode, visualization.get("areas", []),
                                [ref for ref, _ in ready_refs] if official else visualization.get("layers", []),
                                [selected_id, cluster, eps, samples, focus])
            view = build_workspace_map(
                client.base_url, connected, labels, visualization, tools,
                priority_features, hotspots, selected, limit=limit, all_debris=complete,
                manual=mode == EXPLORE, show_area=show_area, selected_id=selected_id,
                focus_selection=focus, enriched=enriched, viewport=scope, dissolved=dissolved,
                exact=exact, focus_delivery=focus_delivery, official=official,
            )
            view.warnings.extend(delivery_warnings)
            sources = []
            if ids or view.source_ids:
                try:
                    sources = source_records(client.base_url, [*ids, *view.source_ids])
                except APIError:
                    view.warnings.append("Source metadata is unavailable.")
            if problem:
                view.warnings.append(problem)
            if mode == EXPLORE:
                metrics = [("layers", row["Layer"], row["Features shown"], "features displayed")
                           for row in view.rows if "Features shown" in row]
            if mode == ASSISTANT and view.result_available and not view.features_mapped:
                view.warnings.append("Area boundary and context layers only · حدود المنطقة وطبقات سياقية فقط")
            if mode == ASSISTANT and turns and not view.result_available:
                view.warnings.append("No mapped result for this reply. Visible layers provide context.")
            with st.container(key="rl_map_frame"):
                st_folium(view.map, height=535, use_container_width=True, returned_objects=[],
                          key=f"rl_map_{scope}_{selected}_{limit}_{complete}_{show_area}_{view.layers}_{dissolved}_{enriched}_{[r for r, _ in exact]}")
            results_panel(metrics, rows, mode, view, visualization, tools, bool(turns), details, groups, coverage, sources)
        with left:
            show_chat(client, connected, conversation, mode_key, ("features" if view.features_mapped else "area")
                      if mode == ASSISTANT and view.result_available else False)
