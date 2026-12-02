"""Render local comparisons of the saved boundary and preprocessing layers."""

import argparse
from pathlib import Path

import geopandas as gpd
import matplotlib
import numpy as np
import rasterio

matplotlib.use("Agg")

from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.colors import ListedColormap, LogNorm, Normalize
from matplotlib.patches import Patch
from shapely.geometry import box

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing.residential_areas import select_residential
from rubbleloop.preprocessing.unep_debris import DEBRIS_FIELD, read_debris_reference
from rubbleloop.preprocessing.unosat_buildings import DAMAGE_CLASS_FIELD, DAMAGE_CRS
from rubbleloop.preprocessing.unosat_roads import DAMAGE_CLASS_FIELD as ROAD_DAMAGE_FIELD
from rubbleloop.preprocessing.worldpop import compare_pixels

DISPLAY_CRS = "EPSG:32636"
REFERENCE_COLOR = "#A04429"
PYTHON_COLOR = "#087E8B"
BOUNDARY_COLOR = "#343F4D"
DAMAGE_STYLES = {
    1: ("1 · Destroyed", "#A92736"),
    2: ("2 · Severe damage", "#C65C12"),
    3: ("3 · Moderate damage", "#6952A6"),
    4: ("4 · Possible damage", "#087E8B"),
    6: ("6 · No visible damage", "#4F7B38"),
    11: ("11 · Possible damage from adjacent impact or debris", "#A97A10"),
}


ROAD_DAMAGE_STYLES = {
    1: ("1 · Destroyed", "#A92736"),
    2: ("2 · Severely affected", "#C65C12"),
    3: ("3 · Moderately affected", "#6952A6"),
    4: ("4 · Obstacles", "#087E8B"),
    5: ("5 · No visible damage", "#4F7B38"),
}
MISSING_COLOR = "#667382"
OTHER_COLOR = "#A97A10"
DEBRIS_ZERO_COLOR = "#31ABC4"
DEBRIS_GAP_COLOR = "#FAEBCF"
DEBRIS_CMAP = "viridis"
DEBRIS_REFERENCE_EDGE = "#ED7B38"


def plot_debris(ax, frame, norm):
    values = frame[DEBRIS_FIELD]
    positive = frame.loc[values.gt(0)]
    if not positive.empty:
        positive.plot(ax=ax, column=DEBRIS_FIELD, cmap=DEBRIS_CMAP, norm=norm, linewidth=0)
    for mask, color in ((values.isna(), MISSING_COLOR), (values.eq(0), DEBRIS_ZERO_COLOR)):
        cells = frame.loc[mask]
        if not cells.empty:
            cells.plot(ax=ax, color=color, linewidth=0)


def plot_damage_layer(ax, frame, field, styles, size, outline):
    values = frame[field]
    groups = [(values.eq(code), color) for code, (_, color) in styles.items()]
    groups.extend([(values.isna(), MISSING_COLOR),
                   (values.notna() & ~values.isin(styles), OTHER_COLOR)])
    for mask, color in groups:
        features = frame.loc[mask]
        if features.empty:
            continue
        if field == ROAD_DAMAGE_FIELD:
            features.plot(ax=ax, color=color, linewidth=size, alpha=0.78)
        else:
            ax.scatter(
                features.geometry.x, features.geometry.y, s=size,
                facecolors="none" if outline else color,
                edgecolors=color if outline else "none",
                linewidths=0.4 if outline else 0, alpha=0.78,
            )


def horizontal_display(points):
    # Display only XY on a temporary copy, without transforming heights.
    return points.set_geometry(points.geometry.force_2d()).set_crs(
        DAMAGE_CRS.sub_crs_list[0], allow_override=True
    )


def plot_comparison(
    reference, processed, boundary, title, reference_label, path, *,
    show_boundary=True, zoom=None, damage_styles=None, damage_field=DAMAGE_CLASS_FIELD, debris=False,
    building_context=None,
):
    reference, processed, boundary = [
        frame.to_crs(DISPLAY_CRS) for frame in (reference, processed, boundary)
    ]
    if debris:
        positives = [frame.loc[frame[DEBRIS_FIELD].gt(0), DEBRIS_FIELD]
                     for frame in (reference, processed)]
        norm = LogNorm(vmin=min(values.min() for values in positives),
                       vmax=max(values.max() for values in positives))
    if zoom is None:
        min_x, min_y, max_x, max_y = boundary.total_bounds
        margin = 0.06 * (max_y - min_y)
    else:
        min_x, min_y, max_x, max_y = zoom
        reference = reference.cx[min_x:max_x, min_y:max_y]
        processed = processed.cx[min_x:max_x, min_y:max_y]
        margin = 0
    if damage_styles:
        missing_class = any(frame[damage_field].isna().any() for frame in (reference, processed))
        other_class = any(
            (frame[damage_field].notna() & ~frame[damage_field].isin(damage_styles)).any()
            for frame in (reference, processed)
        )
    if building_context is not None:
        building_context = building_context.to_crs(DISPLAY_CRS)
        if zoom is not None:
            building_context = building_context.cx[min_x:max_x, min_y:max_y]
    if building_context is None and not debris and reference.geom_type.isin(["Polygon", "MultiPolygon"]).all():
        reference, processed = reference.boundary, processed.boundary
    if debris and zoom is not None:
        line_width, bar_length, bar_label = 0.35, 500, "500 m"
    elif zoom is not None:
        line_width, bar_length, bar_label = 0.65, 100, "100 m"
    elif not show_boundary:
        line_width, bar_length, bar_label = 1.9, 5000, "5 km"
    else:
        line_width, bar_length, bar_label = 0.35, 5000, "5 km"

    fig, axes = plt.subplots(1, 3, figsize=(12, 7.1), layout="constrained")
    fig.patch.set_facecolor("#F4F7FA")
    fig.suptitle(title, fontsize=19, fontweight="bold")
    for index, ax in enumerate(axes):
        if debris:
            boundary.plot(ax=ax, color=DEBRIS_GAP_COLOR, linewidth=0)
        if show_boundary:
            boundary.boundary.plot(ax=ax, color=BOUNDARY_COLOR, linewidth=0.9, zorder=3)
        if debris:
            plot_debris(ax, reference if index == 0 else processed, norm)
            if index == 2:
                reference.boundary.plot(
                    ax=ax, color=DEBRIS_REFERENCE_EDGE, linewidth=0.45 if zoom else 0.2,
                    linestyle="--", alpha=0.75,
                )
        elif building_context is not None:
            if index == 0 and not reference.empty:
                reference.plot(ax=ax, color=REFERENCE_COLOR, alpha=0.58)
            elif index != 0 and not processed.empty:
                processed.plot(ax=ax, color=PYTHON_COLOR, alpha=0.58)
            if index == 2 and not building_context.empty:
                building_context.plot(ax=ax, color="#222E40", linewidth=0, alpha=0.53)
                if not reference.empty:
                    reference.boundary.plot(
                        ax=ax, color=REFERENCE_COLOR, linestyle="--", linewidth=0.8,
                    )
        elif damage_styles:
            size = line_width if damage_field == ROAD_DAMAGE_FIELD else (16 if zoom is not None else 1.8)
            if index in (0, 2):
                ref_size = 2 * size if index == 2 and damage_field == ROAD_DAMAGE_FIELD else size
                plot_damage_layer(ax, reference, damage_field, damage_styles, ref_size, outline=index == 2)
            if index in (1, 2):
                output_size = size * (0.4 if index == 2 else 1)
                plot_damage_layer(ax, processed, damage_field, damage_styles, output_size, outline=False)
        else:
            if index in (0, 2):
                reference.plot(ax=ax, color=REFERENCE_COLOR, linewidth=line_width, alpha=0.85)
            if index in (1, 2):
                processed.plot(ax=ax, color=PYTHON_COLOR, linewidth=line_width, alpha=0.8)
        ax.set(xlim=(min_x - margin, max_x + margin), ylim=(min_y - margin, max_y + margin))
        ax.set_aspect("equal")
        ax.set_axis_off()
        bar_x = min_x + 0.04 * (max_x - min_x)
        bar_y = min_y - 0.55 * margin if zoom is None else min_y + 0.04 * (max_y - min_y)
        ax.plot([bar_x, bar_x + bar_length], [bar_y, bar_y], color=BOUNDARY_COLOR, linewidth=2)
        ax.annotate(bar_label, (bar_x, bar_y), xytext=(0, 4), textcoords="offset points",
                    fontsize=9, color=BOUNDARY_COLOR)
    reference_count = "1 feature" if len(reference) == 1 else f"{len(reference):,} features"
    processed_count = "1 feature" if len(processed) == 1 else f"{len(processed):,} features"
    axes[0].set_title(f"{reference_label}\n{reference_count}")
    axes[1].set_title(f"Python output\n{processed_count}")
    axes[2].set_title(f"Overlay\n{len(reference):,} reference · {len(processed):,} Python")
    if building_context is not None:
        axes[2].set_title(f"Overlay\n{len(building_context):,} OSM footprints")
        entries = [
            Patch(facecolor=REFERENCE_COLOR, alpha=0.58, label="Raw residential land use"),
            Patch(facecolor=PYTHON_COLOR, alpha=0.58, label="Clipped residential land use"),
            Patch(facecolor="#222E40", alpha=0.53, label="Building footprints (context)"),
        ]
    elif debris:
        axes[2].set_title(axes[2].get_title() + "\nPython fill · QGIS outlines")
        fig.colorbar(
            plt.cm.ScalarMappable(norm=norm, cmap=DEBRIS_CMAP), ax=axes,
            location="bottom", shrink=0.55, pad=0.025, label="Estimated metric tonnes per cell (log scale)",
        )
        entries = [
            Patch(facecolor=MISSING_COLOR, label="Missing estimate"),
            Patch(facecolor=DEBRIS_ZERO_COLOR, label="Zero (none observed)"),
            Patch(facecolor=DEBRIS_GAP_COLOR, label="No hexagon coverage"),
            Line2D([], [], color=DEBRIS_REFERENCE_EDGE, linestyle="--", label="QGIS outline"),
        ]
    elif damage_styles:
        if damage_field != ROAD_DAMAGE_FIELD:
            axes[2].set_title(axes[2].get_title() + "\nQGIS rings · Python dots")
        else:
            axes[2].set_title(axes[2].get_title() + "\nQGIS wide · Python thin")
        entries = [
            Line2D([], [], marker="o", linestyle="none", color=color, label=label)
            for label, color in damage_styles.values()
        ]
        if missing_class:
            entries.append(Line2D([], [], marker="o", linestyle="none", color=MISSING_COLOR,
                                  label="Missing classification"))
        if other_class:
            entries.append(Line2D([], [], marker="o", linestyle="none", color=OTHER_COLOR,
                                  label="Other class code"))
    else:
        entries = [
            Line2D([], [], color=REFERENCE_COLOR, lw=2, label=reference_label),
            Line2D([], [], color=PYTHON_COLOR, lw=2, label="Python output"),
        ]
    if show_boundary:
        entries.append(Line2D([], [], color=BOUNDARY_COLOR, lw=2, label="Gaza boundary"))
    if debris or building_context is not None:
        fig.legend(handles=entries, loc="outside lower center", ncol=len(entries), frameon=False)
    elif damage_styles:
        fig.legend(handles=entries, loc="outside lower center", ncol=3, frameon=False)
    else:
        axes[1].legend(handles=entries, loc="upper center", bbox_to_anchor=(0.5, 0.01),
                       ncol=len(entries), frameon=False)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_population(reference, processed, boundary, path, *, zoom=None):
    comparison = compare_pixels(processed, reference)
    qgis, python = reference.read(1, masked=True), processed.read(1, masked=True)
    ref_mask, out_mask = np.ma.getmaskarray(qgis), np.ma.getmaskarray(python)
    extent = (processed.bounds.left, processed.bounds.right, processed.bounds.bottom, processed.bounds.top)
    norm = Normalize(vmin=0, vmax=max(float(qgis.max()), float(python.max())))
    cmap = "magma"
    nodata, zero, equal, qgis_only, python_only = "#CFD8E3", "#36B5D4", "#7BB68A", "#DA9032", "#9064AA"
    fig, axes = plt.subplots(1, 3, figsize=(12, 7.1), layout="constrained")
    fig.patch.set_facecolor("#F4F7FA")
    title = "DE-013 | WorldPop population estimates" if zoom is None else "DE-013 | Southern raster edge"
    fig.suptitle(title, fontsize=19, fontweight="bold")
    for ax, values in zip(axes[:2], (qgis, python)):
        mask = np.ma.getmaskarray(values)
        ax.imshow(~mask, extent=extent, cmap=ListedColormap([nodata, zero]),
                  vmin=0, vmax=1, interpolation="nearest")
        ax.imshow(np.ma.masked_where(mask | (values.data <= 0), values.data),
                  extent=extent, cmap=cmap, norm=norm, interpolation="nearest")
    axes[0].set_title("Historical QGIS")
    axes[1].set_title("Python · pixel-center")
    common = ~ref_mask & ~out_mask
    categories = np.where(common, 1, np.where(~ref_mask, 2, np.where(~out_mask, 3, 0)))
    axes[2].imshow(categories, extent=extent, cmap=ListedColormap([nodata, equal, qgis_only, python_only]),
                   vmin=0, vmax=3, interpolation="nearest")
    differences = python.data.astype(np.float64) - qgis.data
    maximum = comparison["maximum_absolute_difference"]
    if maximum:
        delta = axes[2].imshow(np.ma.masked_where(~common | (differences == 0), differences),
                               extent=extent, cmap="RdBu_r", vmin=-maximum, vmax=maximum,
                               interpolation="nearest")
        fig.colorbar(delta, ax=axes[2], location="bottom", shrink=0.75, label="Python − QGIS")
    axes[2].set_title(f"Pixel-wise difference\n{comparison['value_mismatches']:,} values · "
                      f"{comparison['mask_mismatches']:,} masks differ")
    for ax in axes:
        boundary.boundary.plot(ax=ax, color=BOUNDARY_COLOR, linewidth=0.9)
        if zoom is None:
            west, east, south, north = extent
        else:
            west, east, south, north = zoom
            ax.axhline(processed.bounds.bottom, color="#BE583A", linestyle="--", linewidth=0.9)
        ax.set(xlim=(west, east), ylim=(south, north))
        ax.set_aspect(1 / np.cos(np.deg2rad((south + north) / 2)))
        ax.set_axis_off()
    entries = [
        Patch(facecolor=nodata, label="NoData"),
        Patch(facecolor=zero, label="Valid zero"),
        Patch(facecolor=equal, label="Equal valid pixels"),
        Line2D([], [], color=BOUNDARY_COLOR, label="Gaza boundary"),
    ]
    if comparison["mask_mismatches"]:
        entries.extend([Patch(facecolor=qgis_only, label="QGIS valid only"),
                        Patch(facecolor=python_only, label="Python valid only")])
    if zoom is not None:
        entries.append(Line2D([], [], color="#BE583A", linestyle="--", label="Source raster edge"))
    fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=cmap), ax=axes, location="bottom",
                 shrink=0.7, pad=0.025, label="Modelled people per valid pixel")
    fig.legend(handles=entries, loc="outside lower center", ncol=4, frameon=False)
    fig.savefig(path, dpi=150)
    plt.close(fig)


FACILITY_COLORS = {
    "hospital": "#A13445", "clinic": "#D47735", "doctors": "#7353A5", "pharmacy": "#057D83",
    "school": "#245A91", "kindergarten": "#BD6B22", "college": "#725AA5", "university": "#348259",
}


def plot_facilities(points, polygons, boundary, title, path, *, zoom=None):
    points, polygons, boundary = [frame.to_crs(DISPLAY_CRS) for frame in (points, polygons, boundary)]
    if zoom:
        west, south, east, north = zoom
        points = points.cx[west:east, south:north]
        polygons = polygons.cx[west:east, south:north]
        margin = 0
    else:
        west, south, east, north = boundary.total_bounds
        margin = (north - south) * 0.045

    fig, ax = plt.subplots(figsize=(8, 8), layout="constrained")
    fig.patch.set_facecolor("#F4F7FA")
    fig.suptitle(title, fontsize=17, fontweight="bold")
    boundary.plot(ax=ax, color="#E7EDF4", edgecolor=BOUNDARY_COLOR, linewidth=0.9)
    styles = []
    for facility_type, color in FACILITY_COLORS.items():
        point_type = points.loc[points.facility_type.eq(facility_type)]
        polygon_type = polygons.loc[polygons.facility_type.eq(facility_type)]
        if point_type.empty and polygon_type.empty:
            continue
        styles.append(Patch(facecolor=color, label=facility_type.capitalize()))
        buildings = polygon_type.loc[polygon_type.representation.eq("building_polygon")]
        areas = polygon_type.loc[polygon_type.representation.eq("poi_polygon")]
        if not areas.empty:
            areas.boundary.plot(ax=ax, color=color, linewidth=1.45 if zoom else 1.25,
                                linestyle="--", zorder=4)
        if not buildings.empty:
            buildings.plot(ax=ax, color=color, edgecolor=color, linewidth=0.35,
                           alpha=0.52 if zoom else 0.86, zorder=2)
        if not point_type.empty:
            point_type.plot(ax=ax, color=color, edgecolor="white", linewidth=0.5,
                            markersize=43 if zoom else 18, zorder=5)

    for marker in (
        Line2D([], [], marker="o", linestyle="none", color=BOUNDARY_COLOR, label="POI point"),
        Line2D([], [], linestyle="--", color=BOUNDARY_COLOR, label="POI polygon"),
        Patch(facecolor=BOUNDARY_COLOR, alpha=0.6, label="Typed building footprint"),
    ):
        styles.append(marker)

    ax.set(xlim=(west - margin, east + margin), ylim=(south - margin, north + margin))
    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.set_title(f"{len(points):,} POI points · {len(polygons):,} polygon representations", fontsize=11)
    bar_x, bar_y = west + (east - west) * 0.04, south + (north - south) * 0.045
    length, label = (100, "100 m") if zoom else (5000, "5 km")
    ax.plot([bar_x, bar_x + length], [bar_y, bar_y], color=BOUNDARY_COLOR, linewidth=2)
    ax.annotate(label, (bar_x, bar_y), xytext=(0, 4), textcoords="offset points", color=BOUNDARY_COLOR)
    fig.legend(handles=styles, loc="outside lower center", ncol=3, frameon=False)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--buildings", action="store_true", help="Render only the DE-009 comparisons")
    mode.add_argument("--unosat-buildings", action="store_true", help="Render only the DE-010 comparisons")
    mode.add_argument("--unosat-roads", action="store_true", help="Render only the DE-011 comparisons")
    mode.add_argument("--unep-debris", action="store_true", help="Render only the DE-012 comparisons")
    mode.add_argument("--worldpop", action="store_true", help="Render only the DE-013 comparisons")
    mode.add_argument("--residential", action="store_true", help="Render only the DE-014 comparisons")
    mode.add_argument("--critical-facilities", action="store_true", help="Render the DE-015 representation maps")
    args = parser.parse_args()
    root = args.repository_root.resolve()
    config = load_configuration(root)
    output = config.python_outputs["vector_path"]
    destination = root / "data/outputs/validation"
    destination.mkdir(parents=True, exist_ok=True)

    selection = config.preprocessing["boundary"]
    dataset = config.datasets[selection["dataset"]]
    layer = dataset["layers"][selection["layer"]]
    boundary = gpd.read_file(output, layer=layer["output_layer"])
    if args.critical_facilities:
        layers = config.datasets["osm"]["layers"]
        points = gpd.read_file(output, layer=layers["facility_poi_points"]["output_layer"])
        polygons = gpd.read_file(output, layer=layers["facility_poi_polygons"]["output_layer"])
        for category in ("healthcare", "education"):
            plot_facilities(
                points.loc[points.facility_category.eq(category)],
                polygons.loc[polygons.facility_category.eq(category)], boundary,
                f"DE-015 | Mapped {category} in Gaza",
                destination / f"de015-{category}.png",
            )
        plot_facilities(
            points, polygons, boundary, "DE-015 | Overlapping facility representations",
            destination / "de015-facilities-zoom.png",
            zoom=(635650, 3486230, 635980, 3486570),
        )
        return

    if args.residential:
        osm = config.datasets["osm"]
        landuse = osm["layers"]["residential_landuse"]
        mask = boundary.to_crs(landuse["source_crs"]).geometry.iloc[0]
        raw = select_residential(gpd.read_file(
            osm["raw_path"], layer=landuse["source_layer"], bbox=tuple(mask.bounds)
        ))
        raw = raw.loc[raw.geometry.intersects(mask)]
        processed = gpd.read_file(output, layer=landuse["output_layer"])
        footprints = gpd.read_file(output, layer=osm["layers"]["buildings"]["output_layer"])
        for suffix, title, extent in (
            ("", "DE-014 | Mapped residential land use in Gaza", None),
            ("-zoom", "DE-014 | Residential land use and footprints in central Gaza",
             (627800, 3475700, 629250, 3477250)),
        ):
            plot_comparison(
                raw, processed, boundary, title, "Filtered raw land use",
                destination / f"de014-residential-areas{suffix}.png",
                zoom=extent, building_context=footprints,
            )
        return

    if args.worldpop:
        dataset = config.datasets["worldpop"]
        ref = dataset["layers"]["population"]["qgis_reference"]
        with rasterio.open(ref["path"]) as historical, rasterio.open(config.python_outputs["raster_path"]) as processed:
            boundary = boundary.to_crs(processed.crs)
            plot_population(historical, processed, boundary, destination / "de013-worldpop.png")
            with rasterio.open(dataset["raw_path"]) as source:
                gap = boundary.geometry.iloc[0].difference(box(*source.bounds))
            if not gap.is_empty:
                x, _ = gap.representative_point().coords[0]
                south = processed.bounds.bottom
                plot_population(historical, processed, boundary, destination / "de013-worldpop-south.png",
                                zoom=(x - 0.00085, x + 0.00085, south - 0.00013, south + 0.0012))
        return

    if args.unep_debris:
        layer = config.datasets["unep"]["layers"]["debris"]
        ref = layer["qgis_reference"]
        historical = read_debris_reference(ref["path"], ref["layer"])
        processed = gpd.read_file(output, layer=layer["output_layer"])
        for suffix, title, extent in (
            ("", "DE-012 | UNEP debris estimates in Gaza", None),
            ("-zoom", "DE-012 | Debris estimates and a coastal coverage gap",
             (615500, 3464100, 617600, 3467300)),
        ):
            plot_comparison(
                historical, processed, boundary, title, "Historical QGIS output",
                destination / f"de012-unep-debris{suffix}.png", zoom=extent, debris=True,
            )
        return

    if args.unosat_roads:
        damage = config.datasets["unosat_roads"]["layers"]["road_damage"]
        ref = damage["qgis_reference"]
        historical = gpd.read_file(ref["path"], layer=ref["layer"])
        processed = gpd.read_file(output, layer=damage["output_layer"])
        for suffix, title, extent in (
            ("", "DE-011 | UNOSAT road damage in Gaza", None),
            ("-zoom", "DE-011 | UNOSAT road damage in a Gaza City sample",
             (638400, 3487150, 638900, 3487650)),
        ):
            plot_comparison(
                historical, processed, boundary, title, "Historical QGIS output",
                destination / f"de011-unosat-roads{suffix}.png", zoom=extent,
                damage_styles=ROAD_DAMAGE_STYLES, damage_field=ROAD_DAMAGE_FIELD,
            )
        return

    if args.unosat_buildings:
        damage = config.datasets["unosat_buildings"]["layers"]["building_damage"]
        ref = damage["qgis_reference"]
        historical = horizontal_display(gpd.read_file(ref["path"], layer=ref["layer"]))
        processed = horizontal_display(gpd.read_file(output, layer=damage["output_layer"]))
        for suffix, title, extent in (
            ("", "DE-010 | UNOSAT building damage sites in Gaza", None),
            ("-zoom", "DE-010 | UNOSAT damage sites in a Gaza City sample",
             (638400, 3487150, 638900, 3487650)),
        ):
            plot_comparison(
                historical, processed, boundary, title, "Historical QGIS output",
                destination / f"de010-unosat-buildings{suffix}.png",
                zoom=extent, damage_styles=DAMAGE_STYLES,
            )
        return

    if args.buildings:
        buildings = config.datasets["osm"]["layers"]["buildings"]
        ref = buildings["qgis_reference"]
        historical = gpd.read_file(ref["path"], layer=ref["layer"])
        processed = gpd.read_file(output, layer=buildings["output_layer"])
        for suffix, title, extent in (
            ("", "DE-009 | OSM building footprints in Gaza", None),
            ("-zoom", "DE-009 | Building footprints in a Gaza City sample", (638400, 3487150, 638900, 3487650)),
        ):
            plot_comparison(
                historical, processed, boundary, title, "Historical QGIS output",
                destination / f"de009-osm-buildings{suffix}.png", zoom=extent,
            )
        return

    raw = gpd.read_file(dataset["raw_path"], layer=layer["source_layer"])
    raw = raw.loc[raw[selection["field"]].eq(selection["value"])]
    plot_comparison(raw, boundary, boundary, "DE-007 | Gaza boundary", "Filtered OCHA Admin 1",
                    destination / "de007-gaza-boundary.png", show_boundary=False)

    roads = config.datasets["osm"]["layers"]["roads"]
    ref = roads["qgis_reference"]
    historical = gpd.read_file(ref["path"], layer=ref["layer"])
    processed = gpd.read_file(output, layer=roads["output_layer"])
    plot_comparison(historical, processed, boundary, "DE-008 | OSM roads in Gaza",
                    "Historical QGIS output", destination / "de008-osm-roads.png")


if __name__ == "__main__":
    main()
