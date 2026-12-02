"""Render local road-length and UNEP boundary-sensitivity diagnostics."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np

from rubbleloop.validation.road_debris import DEBRIS_VALUE, debris_diagnostics, load_diagnostics

ROAD_LABELS = {
    1: "1 · Destroyed", 2: "2 · Severely affected", 3: "3 · Moderately affected",
    4: "4 · Obstacles", 5: "5 · No visible damage", None: "Unknown (NULL)",
}
KNOWN, UNKNOWN, OUTLINE = "#137D83", "#AC8053", "#223849"


def save(fig, path):
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_roads(roads, directory):
    rows = roads["processed"]["by_classification"]
    labels = [ROAD_LABELS.get(row["classification"], str(row["classification"])) for row in rows]
    positions = np.arange(len(rows))
    fig, ax = plt.subplots(figsize=(9, 4.6), layout="constrained")
    bars = ax.barh(positions, [row["length_km"] for row in rows],
                   color=[UNKNOWN if row["classification"] is None else KNOWN for row in rows])
    ax.bar_label(bars, fmt="%.2f", padding=4)
    ax.set(yticks=positions, yticklabels=labels, xlabel="Summed feature length (km)",
           title="DE-017 | UNOSAT road length by class")
    ax.invert_yaxis()
    ax.margins(x=0.15)
    save(fig, directory / "de017-road-lengths.png")

    fig, ax = plt.subplots(figsize=(9, 4.7), layout="constrained")
    ax.barh(positions - 0.16, [100 * row["feature_count"] / roads["processed"]["feature_count"] for row in rows],
            height=0.30, color="#517EB0", label="Share of features")
    ax.barh(positions + 0.16, [row["percent_total_length"] for row in rows],
            height=0.30, color=KNOWN, label="Share of summed length")
    ax.set(yticks=positions, yticklabels=labels, xlabel="Percent of all processed features or length",
           title="DE-017 | Road feature counts versus measured length")
    ax.invert_yaxis()
    ax.legend(frameon=False)
    save(fig, directory / "de017-road-count-vs-length.png")


def plot_debris(cells, boundary, report, directory):
    crossing = cells.loc[cells.crossing]
    fig, ax = plt.subplots(figsize=(6, 7), layout="constrained")
    boundary.plot(ax=ax, color="#EAF0F4", edgecolor=OUTLINE, linewidth=0.9)
    for subset, color in ((crossing.loc[crossing[DEBRIS_VALUE].notna()], KNOWN),
                          (crossing.loc[crossing[DEBRIS_VALUE].isna()], UNKNOWN)):
        subset.plot(ax=ax, color=color, linewidth=0)
    ax.set_title(f"DE-017 | {len(crossing):,} boundary-crossing UNEP cells")
    ax.set_axis_off()
    ax.legend(handles=[Patch(color=KNOWN, label="Known estimate"),
                       Patch(color=UNKNOWN, label="Unknown estimate")], loc="lower left", frameon=False)
    save(fig, directory / "de017-debris-crossing-cells.png")

    fig, ax = plt.subplots(figsize=(9, 4.2), layout="constrained")
    totals = [m["total_known_tonnes"] / 1e6 for m in report["methods"].values()]
    bars = ax.barh(["A · Full on intersection", "B · Full if centroid inside", "C · Area-weighted"], totals,
                   color=[KNOWN, "#6F87B0", "#8E765A"])
    ax.bar_label(bars, fmt="%.5f", padding=5)
    ax.margins(x=0.17)
    ax.invert_yaxis()
    ax.set(xlabel="Total known estimates (million metric tonnes)",
           title="DE-017 | UNEP boundary sensitivity")
    save(fig, directory / "de017-debris-method-totals.png")

    west, south, east, north = 629300, 3480450, 630900, 3482050
    local = crossing.cx[west:east, south:north]
    fig, axes = plt.subplots(1, 3, figsize=(12, 5), layout="constrained")
    fig.suptitle("DE-017 | How the three rules treat crossing cells", fontsize=16, fontweight="bold")
    for ax, title, selection in zip(
        axes,
        ("A · Full intersecting cells", "B · Full cells with centroid inside", "C · Weight by inside fraction"),
        (local, local.loc[local.center_inside], local.set_geometry("intersection_geometry")),
    ):
        boundary.plot(ax=ax, color="#EAF0F4", edgecolor=OUTLINE, linewidth=1, zorder=3, alpha=0.28)
        for subset, color in ((selection.loc[selection[DEBRIS_VALUE].notna()], KNOWN),
                              (selection.loc[selection[DEBRIS_VALUE].isna()], UNKNOWN)):
            if not subset.empty:
                subset.plot(ax=ax, color=color, alpha=0.67)
        local.boundary.plot(ax=ax, color=OUTLINE, linewidth=0.5, alpha=0.7)
        boundary.boundary.plot(ax=ax, color=OUTLINE, linewidth=1.1, zorder=4)
        ax.set(xlim=(west, east), ylim=(south, north), title=title, aspect="equal")
        ax.set_axis_off()
    centers = local.geometry.centroid
    axes[1].scatter(centers.x, centers.y, s=10, color=OUTLINE, zorder=5)
    fig.legend(handles=[Patch(color=KNOWN, label="Known estimate"),
                        Patch(color=UNKNOWN, label="Unknown estimate"),
                        Line2D([], [], color=OUTLINE, linewidth=1.1, label="Gaza boundary"),
                        Line2D([], [], color=OUTLINE, linestyle="none", marker=".", label="Original centroid")],
               loc="outside lower center", ncol=4, frameon=False)
    save(fig, directory / "de017-debris-rules-zoom.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    root = parser.parse_args().repository_root.resolve()
    directory = root / "data/outputs/validation"
    directory.mkdir(parents=True, exist_ok=True)
    roads, cells, boundary = load_diagnostics(root)
    plot_roads(roads, directory)
    plot_debris(cells, boundary, debris_diagnostics(cells, boundary.geometry.iloc[0]), directory)


if __name__ == "__main__":
    main()
