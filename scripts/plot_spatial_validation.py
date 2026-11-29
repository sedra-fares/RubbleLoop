"""Render local comparisons of the saved DE-007 and DE-008 layers."""

import argparse
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")

from matplotlib import pyplot as plt
from matplotlib.lines import Line2D

from rubbleloop.core.config import load_configuration

DISPLAY_CRS = "EPSG:32636"
REFERENCE_COLOR = "#A04429"
PYTHON_COLOR = "#087E8B"
BOUNDARY_COLOR = "#343F4D"


def plot_comparison(reference, processed, boundary, title, reference_label, path):
    reference, processed, boundary = [
        frame.to_crs(DISPLAY_CRS) for frame in (reference, processed, boundary)
    ]
    min_x, min_y, max_x, max_y = boundary.total_bounds
    margin = 0.06 * (max_y - min_y)
    is_polygon = reference.geom_type.isin(["Polygon", "MultiPolygon"]).all()
    if is_polygon:
        reference, processed = reference.boundary, processed.boundary
    line_width = 1.9 if is_polygon else 0.35

    fig, axes = plt.subplots(1, 3, figsize=(12, 7.1), layout="constrained")
    fig.patch.set_facecolor("#F4F7FA")
    fig.suptitle(title, fontsize=19, fontweight="bold")
    for index, ax in enumerate(axes):
        if not is_polygon:
            boundary.boundary.plot(ax=ax, color=BOUNDARY_COLOR, linewidth=0.9, zorder=3)
        if index in (0, 2):
            reference.plot(ax=ax, color=REFERENCE_COLOR, linewidth=line_width, alpha=0.85)
        if index in (1, 2):
            processed.plot(ax=ax, color=PYTHON_COLOR, linewidth=line_width, alpha=0.8)
        ax.set(xlim=(min_x - margin, max_x + margin), ylim=(min_y - margin, max_y + margin))
        ax.set_aspect("equal")
        ax.set_axis_off()
        bar_x, bar_y = min_x, min_y - 0.55 * margin
        ax.plot([bar_x, bar_x + 5000], [bar_y, bar_y], color=BOUNDARY_COLOR, linewidth=2)
        ax.annotate("5 km", (bar_x, bar_y), xytext=(0, 4), textcoords="offset points",
                    fontsize=9, color=BOUNDARY_COLOR)
    reference_count = "1 feature" if len(reference) == 1 else f"{len(reference):,} features"
    processed_count = "1 feature" if len(processed) == 1 else f"{len(processed):,} features"
    axes[0].set_title(f"{reference_label}\n{reference_count}")
    axes[1].set_title(f"Python output\n{processed_count}")
    axes[2].set_title(f"Overlay\n{len(reference):,} reference · {len(processed):,} Python")
    entries = [
        Line2D([], [], color=REFERENCE_COLOR, lw=2, label=reference_label),
        Line2D([], [], color=PYTHON_COLOR, lw=2, label="Python output"),
    ]
    if not is_polygon:
        entries.append(Line2D([], [], color=BOUNDARY_COLOR, lw=2, label="Gaza boundary"))
    axes[1].legend(handles=entries, loc="upper center", bbox_to_anchor=(0.5, 0.01),
                   ncol=len(entries), frameon=False)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    root = parser.parse_args().repository_root.resolve()
    config = load_configuration(root)
    output = config.python_outputs["vector_path"]
    destination = root / "data/outputs/validation"
    destination.mkdir(parents=True, exist_ok=True)

    selection = config.preprocessing["boundary"]
    dataset = config.datasets[selection["dataset"]]
    layer = dataset["layers"][selection["layer"]]
    raw = gpd.read_file(dataset["raw_path"], layer=layer["source_layer"])
    raw = raw.loc[raw[selection["field"]].eq(selection["value"])]
    boundary = gpd.read_file(output, layer=layer["output_layer"])
    plot_comparison(raw, boundary, boundary, "DE-007 | Gaza boundary", "Filtered OCHA Admin 1",
                    destination / "de007-gaza-boundary.png")

    roads = config.datasets["osm"]["layers"]["roads"]
    ref = roads["qgis_reference"]
    historical = gpd.read_file(ref["path"], layer=ref["layer"])
    processed = gpd.read_file(output, layer=roads["output_layer"])
    plot_comparison(historical, processed, boundary, "DE-008 | OSM roads in Gaza",
                    "Historical QGIS output", destination / "de008-osm-roads.png")


if __name__ == "__main__":
    main()
