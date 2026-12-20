"""Map presentation for validated workspace data and geographic references."""

from dataclasses import dataclass, field
from html import escape
from math import isfinite

import folium
from branca.element import MacroElement, Template

from frontend.api_client import APIClient, APIError
from frontend.spatial_results import enrich_damage, DAMAGE
import streamlit as st
from frontend.map_view import (
    BUILDING_DAMAGE, DEBRIS_LEGEND, ROAD_DAMAGE, LAYER_COLORS, add_spatial_layer,
    cached_get, load_map_collection,
)
from frontend.priority_view import SCORE_BANDS, priority_color
from frontend.workspace_delivery import exact_features

BOUNDARY = "gaza_boundary"
DEBRIS = "unep_debris_gaza"
PRIORITY = "priority"
SOURCES = {
    BOUNDARY: ("Gaza boundary", "Project boundary", None),
    "areas": ("Administrative boundaries", "Project supplementary datasets", None),
    **{key: ("OpenStreetMap", key.removesuffix("_gaza").replace("_", " "), "https://www.openstreetmap.org/copyright") for key in LAYER_COLORS},
    DEBRIS: ("UNEP", "July 2025", "https://wedocs.unep.org/items/4342e33e-9298-468b-9ac2-edd103dd1395/full"),
    "unosat_roads_gaza": ("UNOSAT", "8 July 2025", "https://unosat.org/products/4201"),
    "unosat_buildings_gaza": ("UNOSAT", "8 July 2025", "https://unosat.org/products/4165"),
    PRIORITY: ("UNOSAT, UNEP, WorldPop and OSM", "See source datasets", None),
}
TOOL_LAYERS = {
    "get_building_damage": "unosat_buildings_gaza",
    "get_road_damage": "unosat_roads_gaza",
    "get_debris_statistics": DEBRIS,
    "get_debris_by_area": DEBRIS,
}
PALETTE = {
    "#f1f5f9": "#ece9dc", "#fde68a": "#ede0b2", "#f59e0b": "#d9b879",
    "#ea580c": "#be8251", "#991b1b": "#a64232", "#16a34a": "#657963",
    "#eab308": "#bd8b39", "#9333ea": "#7c587f", "#60a5fa": "#55798d",
}
LEGENDS = {
    **{key: [("Mapped feature", color)] for key, color in LAYER_COLORS.items()},
    DEBRIS: DEBRIS_LEGEND,
    "unosat_roads_gaza": list(ROAD_DAMAGE.values()) + [("Unknown", "#9ca3af")],
    "unosat_buildings_gaza": list(BUILDING_DAMAGE.values()) + [("Unknown", "#9ca3af")],
    PRIORITY: [(label, color) for _, label, color in SCORE_BANDS],
}


@dataclass
class WorkspaceMap:
    map: folium.Map
    layers: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    source_ids: list = field(default_factory=list)
    result_available: bool = False
    features_mapped: bool = False


def finite_bounds(bounds):
    return (
        len(bounds) == 2
        and all(len(pair) == 2 and all(type(v) in (int, float) and isfinite(v) for v in pair)
                for pair in bounds)
    )


def matching_features(collection, references):
    """Join exact IDs from the live contract and ignore features lacking that ID."""
    fields = [(ref["id_field"], set(ref["feature_ids"])) for ref in references]
    selected = []
    for feature in collection["features"]:
        properties = feature.get("properties") or {}
        for field, ids in fields:
            value = feature.get("id") if field == "source_fid" else properties.get(field)
            if value is not None and str(value) in ids:
                selected.append(feature)
                break
    return selected


def feature_window(base_url, layer, bbox, areas, references, limit=1000, all_debris=True):
    """Fetch one display window per verified area or the Gaza boundary extent."""
    queries = [
        {"area_type": area["area_type"], "area_code": area["area_code"]}
        for area in areas
    ] or [{"bbox": bbox}]
    features, seen, counts = [], set(), []
    matched = None
    for query in queries:
        if layer == DEBRIS and not references and all_debris:
            collection = load_map_collection(base_url, layer, query, show_all_debris=True)
            matched = collection["matched_count"]
            for feature in collection["features"]:
                if feature["id"] not in seen:
                    features.append(feature)
                    seen.add(feature["id"])
            continue
        for offset in range(0, 10000 if references else 1, 5000):
            collection = load_map_collection(base_url, layer, {
                **query, "limit": 5000 if references else limit, "offset": offset,
            })
            if not isinstance(collection, dict) or not isinstance(collection.get("features"), list):
                raise ValueError("Unexpected feature collection.")
            matched = collection.get("matched_count")
            batch = matching_features(collection, references) if references else collection["features"]
            for feature in batch:
                identifier = feature.get("id")
                if identifier is None or identifier not in seen:
                    features.append(feature)
                    if identifier is not None:
                        seen.add(identifier)
            if not collection["truncated"] or not collection["features"]:
                break
        counts.append(collection["truncated"] and (not references or bool(collection["features"])))
    return {
        "type": "FeatureCollection", "features": features,
        "matched_count": matched if len(queries) == 1 and not references else None,
    }, any(counts)


@st.cache_data(ttl=300, max_entries=4, show_spinner="Loading damage attributes…")
def damage_window(base_url, layer, data):
    return enrich_damage(APIClient(base_url), layer, data)


class MapFurniture(MacroElement):
    """Leaflet overlays and controls scoped to the Folium document."""

    _template = Template("""
    {% macro html(this, kwargs) %}
    <style>
      .leaflet-container {background:#eae7dc;font:14px system-ui,sans-serif;}
      .leaflet-tile-loaded {opacity:1!important;}
      .leaflet-popup-content {max-height:200px;overflow:auto;overflow-wrap:anywhere;}
      #map_div {width:100%!important;height:100vh!important;}
      .leaflet-control-scale-line {background:#fffdf5de;}
      .rl-map-title,.leaflet-control-layers,.rl-map-legend {
        background:#fffcf5f5!important;color:#183e35;border:1px solid #ddd8cb!important;
        border-radius:12px!important;box-shadow:0 3px 13px #183e3529;
      }
      .rl-map-title {position:absolute;z-index:650;top:15px;left:15px;padding:9px 15px;
        max-width:calc(100% - 190px);pointer-events:none;}
      .rl-map-title strong {display:block;font:bold clamp(17px,2.2vw,28px) Georgia;}
      .rl-map-title small {color:#485d56;font-size:12px;}
      .leaflet-top.leaflet-left {top:83px;}
      .leaflet-control-layers-expanded {padding:10px 13px;}
      .rl-map-legend {padding:8px 10px;max-width:212px;max-height:42vh;overflow:auto;font-size:12px;}
      .rl-map-legend summary {font-weight:700;cursor:pointer;}
      .rl-map-legend b {display:block;margin-top:5px;}
      .rl-map-legend span {display:inline-block;width:14px;height:9px;margin-right:6px;border:1px solid #493b3340;}
      .rl-map-reset {width:30px;height:30px;background:#fffdf5;color:#183e35;border:0;cursor:pointer;font-size:17px;}
      .rl-area-label {background:#285640;color:white;border:1px solid #f8f4e9;border-radius:15px;font-weight:600;}
      @media(max-width:490px) {
        .rl-map-title {max-width:calc(100% - 76px);}
        .leaflet-control-layers-expanded {background:#fffcf5!important;max-width:145px;}
      }
    </style>
    <div class="rl-map-title" dir="auto"><strong>{{this.title}}</strong><small>{{this.subtitle}}</small></div>
    {% endmacro %}
    {% macro script(this, kwargs) %}
      const rlMap = {{this._parent.get_name()}};
      const rlBounds = {{this.bounds|tojson}};
      const rlFrame = rlMap.getContainer();
      // A tile failure must not hide the local overlays or leave a silent blank background.
      rlMap.eachLayer(layer => {
        if (!(layer instanceof L.TileLayer)) return;
        let loaded = false;
        layer.on("tileload", () => { loaded = true; });
        const fallback = () => {
          if (loaded || !rlMap.hasLayer(layer) || !rlMap.getContainer().isConnected) return;
          rlMap.removeLayer(layer);
          const alt = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
            maxZoom:19, opacity:0.56,
            attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
          });
          alt.on("tileerror", () => {
            const label = document.querySelector(".rl-map-title small");
            if (label) label.textContent = "Basemap unavailable · Local layers only";
          });
          alt.addTo(rlMap);
        };
        layer.on("load", fallback);
        setTimeout(() => {
          if (!rlMap.getContainer().querySelector(".leaflet-tile-loaded")) fallback();
        }, 8000);
      });
      const cameraKey = {{this.viewport|tojson}};
      let rlFitted = false;
      // Persist only the camera, scoped to this browser tab and geographic target.
      const restoreCamera = () => {
        try {
          const saved = JSON.parse(sessionStorage.getItem(cameraKey));
          if (saved && [saved.lat, saved.lng, saved.zoom].every(Number.isFinite)) {
            rlMap.setView([saved.lat, saved.lng], saved.zoom, {animate:false});
            return true;
          }
        } catch (_) { /* Storage may be disabled in embedded browsers. */ }
        return false;
      };
      rlMap.on("moveend", () => {
        if (!rlFitted) return;
        const {lat, lng} = rlMap.getCenter();
        try {
          sessionStorage.setItem(cameraKey, JSON.stringify({lat, lng, zoom:rlMap.getZoom()}));
        } catch (_) {}
      });
      new ResizeObserver(([size]) => {
        if (!size.contentRect.width || !size.contentRect.height) return;
        rlMap.invalidateSize({pan:false});
        if (rlBounds && !rlFitted) {
          if (!restoreCamera()) rlMap.fitBounds(rlBounds,{padding:[24,24],maxZoom:15,animate:false});
          rlFitted = true;
        }
      }).observe(rlFrame);
      const rlReset = L.control({position:"topleft"});
      rlReset.onAdd = function() {
        const button = L.DomUtil.create("button","leaflet-bar rl-map-reset");
        button.type = "button";
        button.title = "Reset map extent";
        button.setAttribute("aria-label",button.title);
        button.textContent = "⌂";
        L.DomEvent.disableClickPropagation(button);
        L.DomEvent.on(button,"click",() => rlBounds ? rlMap.fitBounds(rlBounds,{padding:[24,24],maxZoom:15,animate:false}) : rlMap.setView([31.42,34.39],10));
        return button;
      };
      rlReset.addTo(rlMap);
      const rlLegend = L.control({position:"bottomright"});
      const rlEntries = {{this.legends|tojson}};
      rlLegend.onAdd = function() {
        const div = L.DomUtil.create("details","rl-map-legend");
        div.open = Object.keys(rlEntries).length < 3 && window.innerWidth > 490;
        div.appendChild(document.createElement("summary")).textContent = "Legend";
        div.appendChild(document.createElement("div"));
        L.DomEvent.disableClickPropagation(div);
        L.DomEvent.disableScrollPropagation(div);
        return div;
      };
      if (Object.keys(rlEntries).length) {
        rlLegend.addTo(rlMap);
        const refreshLegend = () => {
          const out = rlLegend.getContainer().lastElementChild;
          out.replaceChildren();
          Object.values(rlEntries).forEach(entry => {
            out.appendChild(document.createElement("b")).textContent = entry.label;
            entry.items.forEach(([label,color]) => {
              const row = out.appendChild(document.createElement("div"));
              row.appendChild(document.createElement("span")).style.backgroundColor = color;
              row.append(document.createTextNode(label));
            });
          });
          rlLegend.getContainer().hidden = !out.childElementCount;
        };
        refreshLegend();
      }
    {% endmacro %}
    """)

    def __init__(self, title, subtitle, bounds, legends, viewport):
        self.viewport = "rl-camera-" + viewport
        super().__init__()
        self.title = escape(title)
        self.subtitle = escape(subtitle)
        self.bounds = bounds
        self.legends = legends


def result_layers(visualization, tools):
    targets = {ref["layer_name"] for ref in visualization.get("layers", [])}
    if visualization.get("areas") or visualization.get("metrics"):
        targets.update(TOOL_LAYERS[tool] for tool in tools if tool in TOOL_LAYERS)
    return targets


def add_exact_result(view, base_url, reference, profile, index, legends, focus):
    name = reference["layer_name"]
    label = profile.get("label", name.replace("_", " "))
    try:
        collection, bounds, missing, sources, matched = exact_features(base_url, reference)
    except (APIError, ValueError, TypeError, KeyError) as error:
        status = getattr(error, "status_code", None)
        view.warnings.append(f"{label} · geometry unavailable" + (f" (HTTP {status})" if status else ""))
        return
    view.source_ids.extend(sources)
    if missing:
        view.warnings.append(f"{label} · {len(missing)} referenced IDs missing.")
    if len(collection["features"]) < matched:
        view.warnings.append(f"{label} · Some matches have no geometry.")
    if profile.get("truncated"):
        view.warnings.append(f"{label} · Analysis returned a limited selection.")
    if not collection["features"]:
        view.warnings.append(f"{label} · No geometry returned.")
        return
    color = ("#285640", "#a65236", "#55798d", "#866a3d")[index % 4]
    tooltip_fields = {"Result feature": "Result feature"}
    for i, attr in enumerate(profile.get("attributes", [])):
        tooltip_fields[f"Attribute {i}"] = attr["meaning"] + (f" ({attr['unit']})" if attr.get("unit") else "")
    for feature in collection["features"]:
        attrs = feature["properties"]
        attrs["Result feature"] = escape(str(feature["id"]))
        for i, attr in enumerate(profile.get("attributes", [])):
            value = attrs.get(attr["field"])
            attrs[f"Attribute {i}"] = "Unavailable" if value is None else escape(str(value))

    def style(feature):
        score = feature["properties"].get("final_priority_score")
        fill = priority_color(score) if name == "residential_priority" and type(score) in (int, float) and 0 <= score <= 100 else color
        return {"color": color, "fillColor": fill, "weight": 2, "fillOpacity": .62}

    folium.GeoJson(
        collection, name=escape(label), style_function=style,
        marker=folium.CircleMarker(radius=5, fill=True),
        tooltip=folium.GeoJsonTooltip(fields=list(tooltip_fields), aliases=list(tooltip_fields.values())),
        popup=folium.GeoJsonPopup(fields=list(tooltip_fields), aliases=list(tooltip_fields.values())),
        highlight_function=lambda _: {"weight": 4},
    ).add_to(view.map)
    legends[f"exact_{index}"] = {"label": label, "items": LEGENDS[PRIORITY] if name == "residential_priority" else [("Returned features", color)]}
    view.layers.append(name)
    view.rows.append({"Layer": label, "Features shown": len(collection["features"]), "Matching features": matched,
                      "Missing IDs": len(missing), "Display limited": bool(profile.get("truncated"))})
    view.result_available = view.features_mapped = True
    focus.extend(bounds)


def build_workspace_map(base_url, connected, labels, visualization, tools,
                        priority_features=(), hotspots=(), selected_layers=(), *,
                        limit=1000, all_debris=True, manual=False, show_area=True,
                        selected_id=None, focus_selection=False, enriched=False, viewport="", dissolved=False,
                        exact=(), focus_delivery=False, official=False):
    """Use approved layers, typed geographic IDs and backend-supplied geometries."""
    map_object = folium.Map(
        location=[31.42, 34.39], zoom_start=10, tiles=None,
        control_scale=True, prefer_canvas=False, fade_animation=False,
    )
    folium.TileLayer(
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
        attr="Tiles © Esri — Sources: Esri, HERE, Garmin, FAO, NOAA, USGS, © OpenStreetMap contributors",
        opacity=0.68,
        name="Light street map",
        control=False,
    ).add_to(map_object)
    view = WorkspaceMap(map_object)
    areas = visualization.get("areas", [])
    references = visualization.get("layers", [])
    targeted = set() if official else result_layers(visualization, tools)
    names = sorted(selected_layers, key=lambda key: (key not in targeted, key != DEBRIS, key))
    if targeted.difference(labels):
        view.warnings.append("Some requested layers are unsupported by the feature API.")
    legends, focus, bounds = {}, [], None
    if connected:
        try:
            boundary = cached_get(base_url, f"/layers/{BOUNDARY}/features", {"limit": 1})
            outline = folium.GeoJson(boundary, name=labels[BOUNDARY],
                                     style_function=lambda _: {"color": "#285640", "weight": 2, "fillColor": "#d8d6b8", "fillOpacity": .16})
            if finite_bounds(outline.get_bounds()):
                bounds = outline.get_bounds()
                if BOUNDARY in selected_layers:
                    outline.add_to(map_object)
                    view.layers.append(BOUNDARY)
        except (APIError, ValueError, TypeError, KeyError):
            view.warnings.append("Gaza boundary could not be loaded.")

        for area in areas:
            try:
                geometry = cached_get(base_url, "/areas/geometry", {
                    "area_type": area["area_type"], "area_code": area["area_code"],
                })
                name = area.get("name") or area["area_code"]
                layer = folium.GeoJson(geometry, name=escape(name),
                                       tooltip=escape(name),
                                       style_function=lambda _: {"color": "#285640", "dashArray": "5 4",
                                                                 "weight": 2, "fillOpacity": .05})
                returned_bbox = geometry.get("bbox")
                area_bounds = ([[returned_bbox[1], returned_bbox[0]], [returned_bbox[3], returned_bbox[2]]]
                               if official and returned_bbox else layer.get_bounds())
                if not finite_bounds(area_bounds):
                    raise ValueError("Invalid area boundary.")
                if show_area:
                    layer.add_to(map_object)
                    view.layers.append("areas")
                    view.rows.append({"Layer": name, "Area type": area["area_type"], "Code": area["area_code"]})
                    view.result_available = not manual
                focus.extend(area_bounds)
            except (APIError, ValueError, TypeError, KeyError):
                view.warnings.append("A referenced area boundary could not be loaded.")

        if bounds:
            bbox = f"{bounds[0][1]},{bounds[0][0]},{bounds[1][1]},{bounds[1][0]}"
            try:
                available = cached_get(base_url, "/layers")
                if not isinstance(available, dict):
                    raise ValueError("Invalid layer availability.")
            except (APIError, ValueError):
                available = {}
                view.warnings.append("Dataset availability could not be loaded.")
            for layer in targeted.intersection(labels):
                if available.get(layer) is not True:
                    view.warnings.append(f"{labels[layer]} is unavailable.")
            for layer in names:
                if layer == BOUNDARY or layer not in labels:
                    continue
                if available.get(layer) is not True:
                    if layer not in targeted:
                        view.warnings.append(f"{labels[layer]} is unavailable.")
                    continue
                refs = [ref for ref in references if ref["layer_name"] == layer]
                if layer == "residential_areas_gaza" and "get_priority_ranking" in tools:
                    refs = []  # Score polygons have their own visibility control.
                try:
                    data, limited = feature_window(
                        base_url, layer, bbox, [] if refs else areas, refs, limit, all_debris,
                    )
                    if enriched and layer in DAMAGE and not areas and not refs:
                        try:
                            data = damage_window(base_url, layer, data)
                        except (APIError, ValueError, KeyError, TypeError):
                            view.warnings.append(f"{labels[layer]} analysis unavailable. Showing source features only.")
                    group = add_spatial_layer(
                        map_object, layer, labels[layer], data, palette=PALETTE, inspect=True,
                    )
                    if group:
                        if refs:
                            expected = {identifier for ref in refs for identifier in ref["feature_ids"]}
                            if len(data["features"]) < len(expected):
                                view.warnings.append(f"{labels[layer]} · only some referenced features were found.")
                        view.layers.append(layer)
                        if layer in LEGENDS:
                            legends[layer] = {"group": group.get_name(), "label": labels[layer],
                                              "items": [(label, PALETTE.get(color, color))
                                                        for label, color in LEGENDS[layer]]}
                        view.rows.append({"Layer": labels[layer], "Features shown": len(data["features"]),
                                          "Matching features": data["matched_count"],
                                          "Display limited": bool(limited)})
                        if layer in targeted:
                            if refs:
                                view.result_available = view.features_mapped = True
                                focus.extend(group.get_bounds())
                    else:
                        view.warnings.append(f"No matching map features for {labels[layer]}.")
                    if limited:
                        view.warnings.append(f"{labels[layer]} is shown from a limited feature window.")
                except (APIError, ValueError, TypeError, KeyError):
                    view.warnings.append(f"{labels[layer]} could not be loaded.")

    if connected:
        for index, (reference, profile) in enumerate(exact):
            add_exact_result(view, base_url, reference, profile, index, legends, focus if focus_delivery else [])

    if priority_features:
        group = folium.GeoJson(
            {"type": "FeatureCollection", "features": priority_features}, name="Residential priority scores",
            style_function=lambda feature: {"color": "#183e35" if feature["properties"]["osm_id"] == selected_id else "#865c44",
                                            "weight": 3 if feature["properties"]["osm_id"] == selected_id else 1, "fillOpacity": .78,
                                            "fillColor": feature["properties"]["color"]},
            tooltip=folium.GeoJsonTooltip(fields=["area", "rank", "score"], aliases=["Area", "Rank", "Score"]),
        ).add_to(map_object)
        view.layers.append(PRIORITY)
        if references or focus_selection:
            focus.extend(group.get_bounds())
            view.result_available = view.features_mapped = True
        legends[PRIORITY] = {"group": group.get_name(), "label": "Priority score / 100", "items": LEGENDS[PRIORITY]}
        if not bounds:
            bounds = group.get_bounds()

    if hotspots:
        group = folium.GeoJson(
            {"type": "FeatureCollection", "features": hotspots}, name="Debris hotspots",
            style_function=lambda feature: {"color": feature["properties"]["color"], "weight": 1, "fillOpacity": .68},
            tooltip=folium.GeoJsonTooltip(
                fields=["cluster", "cell_count" if dissolved else "source_id", "debris"],
                aliases=["DBSCAN cluster", "Cell count" if dissolved else "Source ID", "Debris"]),
            highlight_function=lambda _: {"weight": 3, "color": "#163f2f"},
        ).add_to(map_object)
        view.layers.append(DEBRIS)
        if focus_selection:
            focus.extend(group.get_bounds())
        legends["clusters"] = {"label": "DBSCAN", "items": [
            ("Cluster colors repeat · hover for ID", "#285640"),
            *([] if dissolved else [("Noise", "#9ca3af")])
        ]}
        if not bounds:
            bounds = group.get_bounds()

    if focus:
        bounds = [[min(lat for lat, _ in focus), min(lon for _, lon in focus)],
                  [max(lat for lat, _ in focus), max(lon for _, lon in focus)]]
    if bounds:
        if focus:
            map_object.location = [(bounds[0][axis] + bounds[1][axis]) / 2 for axis in (0, 1)]
        map_object.fit_bounds(bounds, padding=(24, 24), max_zoom=15)
    title = "Gaza Strip"
    layer_title = next((labels[layer] for layer in view.layers if layer in labels and layer != BOUNDARY), None)
    if areas:
        title = " · ".join((area.get("name") or area["area_code"]) for area in areas[:2])
    if priority_features:
        title = "Reconstruction priorities"
    elif hotspots or "debris_hotspots" in view.layers or ("get_debris_clusters" in tools and DEBRIS in view.layers):
        title = "Debris hotspots"
    elif exact and view.features_mapped:
        title = " · ".join((area.get("name") or area["area_code"]) for area in areas) if areas else "Assistant results"
    elif layer_title:
        title = f"{title} — {layer_title}"
    source = next((SOURCES[layer] for layer in reversed(view.layers) if layer in SOURCES), None)
    if layer_title and not priority_features and not hotspots:
        source = next((SOURCES[layer] for layer in view.layers if layer in SOURCES and layer not in (BOUNDARY, "areas")), source)
    subtitle = f"{source[0]} · {source[1]}" if source else "Spatial data explorer"
    if exact and "residential_population_exposure" in view.layers:
        title = "Residential population"
        publishers = ["WorldPop", "OpenStreetMap"]
        if "unosat_buildings_gaza" in view.layers:
            title = "Building damage and residential population"
            publishers.insert(0, "UNOSAT")
        subtitle = " \u00b7 ".join(publishers)
    MapFurniture(title, subtitle, bounds, legends, viewport).add_to(map_object)
    return view
