"""Render integrated spatial validation figures in EPSG:32636."""

import argparse
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")

from matplotlib import pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np
import rasterio
from rasterio.plot import plotting_extent
from rasterio.warp import Resampling, calculate_default_transform, reproject

from rubbleloop.core.config import load_configuration
from rubbleloop.validation.integrated import LAYERS, METRIC_CRS, horizontal

BOUNDARY = "#253447"
DATA = "#267E80"
CONTEXT = "#71879D"
DAMAGE = "#9D3D49"
UNKNOWN = "#8C6752"
NODATA = "#CBD5E1"
ZERO = "#2EB6CF"
GAP = "#FAEACA"
TITLES = (
    "Gaza boundary", "OSM roads", "OSM building footprints", "UNOSAT building damage",
    "UNOSAT road damage", "UNEP debris cells", "Residential land use",
    "Facility points", "Facility polygon representations",
)


def draw(ax, frame, color, *, alpha=1, width=0.6, point_size=3):
    if frame.empty:
        return
    if frame.geom_type.isin(["Point", "MultiPoint"]).all():
        frame.plot(ax=ax, color=color, markersize=point_size, alpha=alpha)
    else:
        frame.plot(ax=ax, color=color, linewidth=width, alpha=alpha)


def setup(ax, boundary, extent):
    boundary.boundary.plot(ax=ax, color=BOUNDARY, linewidth=0.8, zorder=5)
    left, bottom, right, top = extent
    ax.set(xlim=(left, right), ylim=(bottom, top), aspect="equal")
    ax.set_axis_off()


def finish(fig, path, entries=None):
    if entries:
        fig.legend(handles=entries, loc="outside lower center", ncol=min(len(entries), 4),
                   frameon=False)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def draw_debris(ax, frame, boundary):
    draw(ax, boundary, GAP)
    draw(ax, frame.loc[frame.debris_0725.notna()], DATA, width=0)
    draw(ax, frame.loc[frame.debris_0725.isna()], UNKNOWN, width=0)


def read_population(path):
    """Reproject a display-only array with nearest-neighbour sampling."""
    with rasterio.open(path) as source:
        transform, width, height = calculate_default_transform(
            source.crs, METRIC_CRS, source.width, source.height, *source.bounds
        )
        values = np.full((height, width), source.nodata, dtype=source.dtypes[0])
        reproject(
            source=source.read(1), destination=values,
            src_transform=source.transform, src_crs=source.crs, src_nodata=source.nodata,
            dst_transform=transform, dst_crs=METRIC_CRS, dst_nodata=source.nodata,
            resampling=Resampling.nearest,
        )
        return values, source.nodata, plotting_extent(values, transform)


def plot_population(ax, fig, population):
    values, nodata, extent = population
    for selected, color in ((values == nodata, NODATA), (values == 0, ZERO)):
        ax.imshow(np.ma.masked_where(~selected, selected), extent=extent,
                  cmap=ListedColormap([color]), interpolation="nearest", vmin=0, vmax=1)
    image = ax.imshow(np.ma.masked_where((values == nodata) | (values <= 0), values),
                      extent=extent, cmap="magma", vmin=0, interpolation="nearest")
    fig.colorbar(image, ax=ax, location="right", shrink=0.65, label="Modelled people per pixel")


def single(directory, filename, title, boundary, extent, render, entries):
    fig, ax = plt.subplots(figsize=(8, 7), layout="constrained")
    fig.suptitle(title, fontsize=16)
    render(ax, fig)
    setup(ax, boundary, extent)
    finish(fig, directory / f"de018-{filename}.png", [
        Line2D([], [], color=BOUNDARY, label="Gaza boundary"), *entries,
    ])


def render_all(layers, population, directory):
    boundary = layers["gaza_boundary"]
    west, south, east, north = boundary.total_bounds
    margin = (north - south) * 0.055
    extent = west - margin, south - margin, east + margin, north + margin
    fig, axes = plt.subplots(3, 3, figsize=(11, 12), layout="constrained")
    fig.suptitle("DE-018 | RubbleLoop vector package", fontsize=18, fontweight="bold")
    for ax, (name, frame), title in zip(axes.flat, layers.items(), TITLES):
        if name == "unep_debris_gaza":
            draw_debris(ax, frame, boundary)
        elif name == "unosat_roads_gaza":
            draw(ax, frame.loc[frame.Classification3.notna()], DATA, width=0.35)
            draw(ax, frame.loc[frame.Classification3.isna()], UNKNOWN, width=0.35)
        else:
            draw(ax, frame, DATA, width=0.27)
        setup(ax, boundary, extent)
        count = "1 feature" if len(frame) == 1 else f"{len(frame):,} features"
        ax.set_title(f"{title}\n{count}", fontsize=10)
    finish(fig, directory / "de018-vector-overview.png", [
        Patch(color=DATA, label="Mapped data"),
        Patch(color=UNKNOWN, label="Unknown estimate or road class"),
        Patch(color=GAP, label="No UNEP cell coverage"),
    ])

    population_legend = [
        Patch(color=NODATA, label="NoData"), Patch(color=ZERO, label="Valid zero"),
        Patch(facecolor="white", edgecolor=NODATA, label="Outside raster extent"),
    ]
    single(directory, "population-boundary", "WorldPop and the Gaza boundary", boundary, extent,
           lambda ax, fig: plot_population(ax, fig, population), population_legend)

    def roads(ax, _):
        draw(ax, layers["osm_roads_gaza"], CONTEXT, width=0.3)
        damage = layers["unosat_roads_gaza"]
        draw(ax, damage.loc[damage.Classification3.notna()], DAMAGE, width=0.28, alpha=0.72)
        draw(ax, damage.loc[damage.Classification3.isna()], UNKNOWN, width=0.28, alpha=0.72)

    single(directory, "roads-damage", "OSM roads and UNOSAT road damage", boundary, extent, roads,
           [Line2D([], [], color=CONTEXT, label="OSM roads"),
            Line2D([], [], color=DAMAGE, label="Known damage class"),
            Line2D([], [], color=UNKNOWN, label="Unknown class")])

    def buildings(ax, _):
        draw(ax, layers["osm_buildings_gaza"], CONTEXT, width=0, alpha=0.65)
        draw(ax, layers["unosat_buildings_gaza"], DAMAGE, point_size=0.6, alpha=0.62)

    single(directory, "buildings-damage", "OSM footprints and UNOSAT building damage", boundary, extent,
           buildings, [Patch(color=CONTEXT, label="OSM footprints"),
                       Patch(color=DAMAGE, label="UNOSAT damage sites")])

    def debris(ax, _):
        draw_debris(ax, layers["unep_debris_gaza"], boundary)
        draw(ax, layers["unosat_buildings_gaza"], DAMAGE, point_size=0.5, alpha=0.55)

    single(directory, "debris-damage", "UNEP debris coverage and building damage", boundary, extent, debris,
           [Patch(color=DATA, label="Known estimate"), Patch(color=UNKNOWN, label="Missing estimate"),
            Patch(color=GAP, label="No cell coverage"), Patch(color=DAMAGE, label="UNOSAT damage sites")])

    def residential(ax, fig):
        plot_population(ax, fig, population)
        draw(ax, layers["residential_areas_gaza"].set_geometry(layers["residential_areas_gaza"].boundary),
             "#69D68E", width=1.15)

    single(directory, "population-residential", "WorldPop and mapped residential land use", boundary, extent,
           residential, population_legend + [Line2D([], [], color="#69D68E", label="Mapped residential")])

    def facilities(ax, _):
        draw(ax, layers["osm_roads_gaza"], CONTEXT, alpha=0.55, width=0.45)
        draw(ax, layers["osm_buildings_gaza"], CONTEXT, alpha=0.40, width=0)
        draw(ax, layers["critical_facility_polygons_gaza"], DATA, width=0, alpha=0.9)
        draw(ax, layers["critical_facility_points_gaza"], "#9C345F", point_size=9)

    single(directory, "facilities-context", "Facility representations with roads and buildings", boundary, extent,
           facilities, [Patch(color=CONTEXT, label="OSM roads and footprints"),
                        Patch(color=DATA, label="Facility polygons"),
                        Line2D([], [], marker="o", linestyle="", color="#9C345F", label="Facility points")])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    root = parser.parse_args().repository_root.resolve()
    config = load_configuration(root)
    layers = {name: horizontal(gpd.read_file(config.python_outputs["vector_path"], layer=name)).to_crs(METRIC_CRS)
              for name in LAYERS}
    destination = root / "data/outputs/validation"
    destination.mkdir(parents=True, exist_ok=True)
    render_all(layers, read_population(config.python_outputs["raster_path"]), destination)


if __name__ == "__main__":
    main()
