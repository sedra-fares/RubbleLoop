"""Print a Markdown inventory of the configured OSM snapshot and Gaza classifications."""

import argparse
from pathlib import Path

import geopandas as gpd
from pyogrio import list_layers, read_info
from pyproj import CRS

from rubbleloop.core.config import load_configuration

CLASSIFICATION_LAYERS = {
    "buildings_a": ("fclass", "type"),
    "landuse_a": ("fclass",),
    "pois": ("fclass",),
    "pois_a": ("fclass",),
    "pofw": ("fclass",),
    "pofw_a": ("fclass",),
    "places": ("fclass",),
    "places_a": ("fclass",),
}


def print_inventory(root: Path) -> None:
    config = load_configuration(root)
    path = config.datasets["osm"]["raw_path"]
    selection = config.preprocessing["boundary"]
    layer = config.datasets[selection["dataset"]]["layers"][selection["layer"]]
    boundary = gpd.read_file(config.python_outputs["vector_path"], layer=layer["output_layer"])

    print("| Raw layer | Geometry | Regional features | Attribute schema (in field order) |")
    print("| --- | --- | ---: | --- |")
    for name, geometry in list_layers(path):
        info = read_info(path, layer=name)
        crs = CRS.from_user_input(info["crs"])
        if crs.to_authority() != ("OGC", "CRS84"):
            raise ValueError(f"Unexpected source CRS for {name}: {crs}")
        schema = ", ".join(
            f"{field}{' (int32)' if dtype == 'int32' else ''}"
            for field, dtype in zip(info["fields"], info["dtypes"])
        )
        print(f"| `{name}` | {geometry} | {info['features']:,} | {schema} |")

    mask = boundary.to_crs("OGC:CRS84").geometry.iloc[0]
    for name, fields in CLASSIFICATION_LAYERS.items():
        raw = gpd.read_file(path, layer=f"gis_osm_{name}_free", bbox=tuple(mask.bounds))
        selected = raw.loc[raw.geometry.intersects(mask)]
        print(f"\n- **{name}** ({len(selected):,} features, "
              f"{selected.osm_id.duplicated().sum()} repeated-ID rows after the first)")
        for field in fields:
            counts = selected[field].value_counts(dropna=False)
            keys = ["<null>" if not isinstance(value, str) else value or "<empty>" for value in counts.index]
            listing = ", ".join(f"`{key}` {count:,}" for key, count in zip(keys, counts))
            print(f"  - `{field}` — {listing or '(none)'}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    print_inventory(parser.parse_args().repository_root)


if __name__ == "__main__":
    main()
