"""Read-only integrated validation for the current RubbleLoop spatial snapshot."""

import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from pyogrio import list_layers, read_dataframe, read_info
from pyproj import CRS, Geod
from rasterio.features import geometry_mask
from shapely import orient_polygons
from shapely.geometry import box

from rubbleloop.core.config import load_configuration, missing_raw_inputs
from rubbleloop.preprocessing.boundary import AREA_TOLERANCE_KM2, REFERENCE_AREA_KM2
from rubbleloop.preprocessing.osm import COVERAGE_TOLERANCE_DEGREES
from rubbleloop.preprocessing.osm_roads import clip_roads
from rubbleloop.preprocessing.polygons import clip_polygons
from rubbleloop.preprocessing.unep_debris import COVERAGE_TOLERANCE_METRES as DEBRIS_TOLERANCE
from rubbleloop.preprocessing.unosat_roads import COVERAGE_TOLERANCE_METRES as ROAD_TOLERANCE
from rubbleloop.preprocessing.worldpop import compare_pixels, population_masks, population_stats
from rubbleloop.validation.road_debris import METRIC_CRS, road_class_lengths

OSM_CRS = "OGC:CRS84"
OSM_FIELDS = {"osm_id": "object", "code": "int32", "fclass": "object", "name": "object"}
FACILITY_FIELDS = {
    **OSM_FIELDS, "source_layer": "object", "source_fid": "int64",
    "representation": "object", "facility_category": "object", "facility_type": "object",
}


@dataclass(frozen=True)
class LayerSpec:
    count: int
    crs: str
    geometry: str
    fields: dict[str, str]
    ids: tuple[str, ...]
    tolerance: float = 0


# These expectations describe the current source snapshots, including native CRS and schema.
LAYERS = {
    "gaza_boundary": LayerSpec(1, "EPSG:4326", "Polygon", {
        "adm1_pcode": "object", "adm1_name": "object", "version": "object",
        "valid_on": "datetime64[ms]", "valid_to": "object", "area_sqkm": "float64",
    }, ("adm1_pcode",)),
    "osm_roads_gaza": LayerSpec(15547, OSM_CRS, "MultiLineString", {
        **OSM_FIELDS, "ref": "object", "oneway": "object", "maxspeed": "int32",
        "layer": "int32", "bridge": "object", "tunnel": "object",
    }, ("osm_id",), COVERAGE_TOLERANCE_DEGREES),
    "osm_buildings_gaza": LayerSpec(184523, OSM_CRS, "MultiPolygon", {
        **OSM_FIELDS, "type": "object",
    }, ("osm_id",), COVERAGE_TOLERANCE_DEGREES),
    "unosat_buildings_gaza": LayerSpec(192851, "EPSG:9707", "Point Z", {
        "OBJECTID": "int64", "SiteID": "int16", "Main_Damage_Site_Class_13": "int16",
    }, ("OBJECTID",)),
    "unosat_roads_gaza": LayerSpec(62471, "EPSG:3857", "MultiLineString Z", {
        "OBJECTID": "int64", "Classification3": "int16", "RoadType": "object",
        "SensorDate3": "datetime64[ms]", "DamageStatus3": "int16", "Governorate": "object",
        "Length_m": "float64", "Length_km": "float64",
    }, ("OBJECTID",), ROAD_TOLERANCE),
    "unep_debris_gaza": LayerSpec(6939, METRIC_CRS, "MultiPolygon", {"debris_0725": "float64"},
                                ("fid",), DEBRIS_TOLERANCE),
    "residential_areas_gaza": LayerSpec(22, OSM_CRS, "MultiPolygon", {
        **OSM_FIELDS,
    }, ("osm_id",), COVERAGE_TOLERANCE_DEGREES),
    "critical_facility_points_gaza": LayerSpec(585, OSM_CRS, "Point", FACILITY_FIELDS,
                                             ("source_layer", "source_fid")),
    "critical_facility_polygons_gaza": LayerSpec(1055, OSM_CRS, "MultiPolygon", {
        **FACILITY_FIELDS, "type": "object",
    }, ("source_layer", "source_fid"), COVERAGE_TOLERANCE_DEGREES),
}


class Report:
    def __init__(self):
        self.checks = []

    def add(self, dataset, name, status, expected, observed, explanation):
        self.checks.append({
            "dataset": dataset, "check": name, "status": status,
            "expected": expected, "observed": observed, "explanation": explanation,
        })

    def check(self, dataset, name, expected, observed, explanation, *, ok=None):
        passed = (expected == observed) if ok is None else ok
        self.add(dataset, name, "PASS" if passed else "FAIL", expected, observed, explanation)

    def warning(self, dataset, name, observed, explanation):
        self.add(dataset, name, "WARNING", "Documented source limitation", observed, explanation)

    @property
    def totals(self):
        counts = Counter(row["status"] for row in self.checks)
        return {name: counts[name] for name in ("PASS", "WARNING", "FAIL")}

    @property
    def exit_code(self):
        return int(self.totals["FAIL"] > 0)

    def write(self, directory):
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "de018-integrated-validation.json").write_text(
            json.dumps({"totals": self.totals, "checks": self.checks}, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        counts = ", ".join(f"{status} {count}" for status, count in self.totals.items())
        lines = ["# DE-018 integrated spatial validation", "", counts, ""]
        lines += [
            f'- **{r["status"]} · {r["dataset"]} · {r["check"]}**. {r["explanation"]} '
            f'Expected `{json.dumps(r["expected"])}`. Observed `{json.dumps(r["observed"])}`.'
            for r in self.checks
        ]
        (directory / "de018-integrated-validation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def check_layer_inventory(report, observed, expected=LAYERS):
    missing = sorted(set(expected) - set(observed))
    extra = sorted(set(observed) - set(expected))
    report.check("GeoPackage", "missing vector layers", [], missing, "All current snapshot layers are required.")
    report.add("GeoPackage", "unexpected layers", "WARNING" if extra else "PASS", [], extra,
               "Extra layers are reported and excluded from expected-layer validation.")


def identifiers(frame, fields):
    values = frame.reset_index()[list(fields)]
    missing = values.isna()
    for field in fields:
        missing[field] |= values[field].astype("string").str.strip().eq("").fillna(False)
    return {"incomplete": int(missing.any(axis=1).sum()),
            "duplicate_rows": int(values.duplicated().sum())}


def horizontal(frame):
    """Drop Z only on temporary copies and use the declared horizontal component."""
    crs = CRS.from_user_input(frame.crs)
    if crs.is_compound:
        crs = crs.sub_crs_list[0]
    return frame.set_geometry(frame.geometry.force_2d()).set_crs(crs, allow_override=True)


def check_vector(report, name, frame, schema, spec, boundary):
    report.check(name, "snapshot feature count", spec.count, len(frame), "Reference for the current snapshot.")
    actual_crs = CRS.from_user_input(frame.crs) if frame.crs else None
    report.check(name, "native CRS", spec.crs, actual_crs.to_string() if actual_crs else None,
                 "Native CRS must agree, including the vertical component where present.",
                 ok=actual_crs == CRS.from_user_input(spec.crs))
    report.check(name, "required fields and storage types", spec.fields,
                 {field: schema.get(field) for field in spec.fields}, "Types come from the stored GeoPackage schema.")
    geometry = frame.geometry
    defects = {
        "missing": int(geometry.isna().sum()),
        "empty": int(geometry.is_empty.sum()),
        "invalid": int((geometry.notna() & ~geometry.is_valid).sum()),
    }
    report.check(name, "geometry defects", dict.fromkeys(defects, 0), defects, "Every record needs a valid, nonempty geometry.")
    kind, _, suffix = spec.geometry.partition(" ")
    dimensions = {
        "geometry_types": sorted(geometry.geom_type.dropna().unique().tolist()),
        "features_with_z": int(geometry.has_z.sum()),
    }
    report.check(name, "geometry type and dimensionality",
                 {"geometry_types": [kind], "features_with_z": len(frame) if suffix == "Z" else 0},
                 dimensions, "Z is required only for the two UNOSAT output layers.")
    bounds = frame.total_bounds
    finite = bool(np.isfinite(bounds).all())
    report.check(name, "native extent", "finite XY bounds", bounds.tolist() if finite else None,
                 "Bounds are west, south, east, north in the native horizontal CRS.", ok=finite)
    available = set(frame.columns) | {frame.index.name}
    observed_ids = identifiers(frame, spec.ids) if set(spec.ids) <= available else "missing identifier fields"
    report.check(name, "identifiers", {"incomplete": 0, "duplicate_rows": 0}, observed_ids,
                 "Key fields: " + ", ".join(spec.ids) + ". SiteID is not used as a unique key.")
    if boundary is None or actual_crs is None or any(defects.values()):
        report.check(name, "boundary containment", 0, "not checkable", "Requires a valid boundary, CRS, and geometry.")
        return
    native = horizontal(frame)
    mask = horizontal(boundary).to_crs(native.crs).geometry.iloc[0]
    exact = native.geometry.covered_by(mask)
    accepted = native.geometry.covered_by(mask.buffer(spec.tolerance)) if spec.tolerance else exact
    report.check(name, "boundary containment", 0, int((~accepted).sum()),
                 f"{int((~exact).sum())} exact exceptions. Temporary mask tolerance: {spec.tolerance:g} native CRS units.")


def snapshot(root):
    result = {}
    for directory in ("raw", "reference", "processed"):
        for p in sorted((root / "data" / directory).rglob("*")):
            if p.is_file():
                with p.open("rb") as f:
                    result[p.relative_to(root).as_posix()] = hashlib.file_digest(f, "sha256").hexdigest()
    return result


def check_manifest(report, root, files):
    path = root / "data/metadata/de007-copy-sha256.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    missing = sorted(set(manifest) - files.keys())
    mismatch = sorted(k for k in manifest.keys() & files.keys() if manifest[k]["sha256"] != files[k])
    report.check("DE-007 manifest", "raw and QGIS SHA-256",
                 {"missing": [], "mismatched": []}, {"missing": missing, "mismatched": mismatch},
                 f"Compared {len(manifest)} manifest entries, including the newline-named reference.")


def _numeric(report, dataset, name, expected, actual, tolerance, units):
    report.check(dataset, name, expected, actual, f"Absolute tolerance {tolerance:g} {units}.",
                 ok=abs(expected - actual) <= tolerance)


def _classes(values):
    return {("NULL" if pd.isna(key) else str(int(key))): int(value)
            for key, value in values.astype(float).value_counts(dropna=False).items()}


def vector_regressions(report, config, layers, boundary):
    area, _ = Geod(ellps="WGS84").geometry_area_perimeter(
        orient_polygons(boundary.to_crs(4326).geometry.iloc[0])
    )
    _numeric(report, "gaza_boundary", "geodesic area", REFERENCE_AREA_KM2, abs(area) / 1e6,
             AREA_TOLERANCE_KM2, "km²")
    report.check("gaza_boundary", "Gaza identifier", ["PS02"], boundary.adm1_pcode.tolist(), "OCHA Admin 1 selection.")
    osm = config.datasets["osm"]
    native = boundary.to_crs(OSM_CRS)
    for key, clip in (("roads", clip_roads), ("buildings", clip_polygons)):
        spec = osm["layers"][key]
        raw = gpd.read_file(osm["raw_path"], layer=spec["source_layer"], bbox=tuple(native.total_bounds))
        expected = set(clip(raw, native).osm_id)
        observed = set(layers[spec["output_layer"]].osm_id)
        report.check(spec["output_layer"], "source IDs", {"missing": 0, "extra": 0},
                     {"missing": len(expected - observed), "extra": len(observed - expected)},
                     "Compared against configured raw IDs after the accepted boundary clip.")
    report.check("unosat_buildings_gaza", "damage class distribution",
                 {"1": 102067, "2": 17421, "3": 41895, "4": 28649, "6": 39, "11": 2780},
                 _classes(layers["unosat_buildings_gaza"].Main_Damage_Site_Class_13),
                 "Counts use the original source class codes.")
    roads = layers["unosat_roads_gaza"]
    report.check("unosat_roads_gaza", "damage class distribution",
                 {"1": 20000, "2": 6847, "3": 20945, "4": 26, "5": 1316, "NULL": 13337},
                 _classes(roads.Classification3), "Unknown road damage is counted separately.")
    _numeric(report, "unosat_roads_gaza", "summed XY feature length", 4493.654066,
             road_class_lengths(roads)["total_length_km"], 1e-6, "km")
    debris = layers["unep_debris_gaza"]
    reported = debris.debris_0725
    report.check("unep_debris_gaza", "estimate availability", {"known": 5542, "missing": 1397, "zero": 0},
                 {"known": int(reported.notna().sum()), "missing": int(reported.isna().sum()),
                  "zero": int(reported.eq(0).sum())}, "Missing estimates remain null.")
    _numeric(report, "unep_debris_gaza", "known estimate sum", 54720544.34, float(reported.sum()), 0.01, "t")
    mask = boundary.to_crs(METRIC_CRS).geometry.iloc[0]
    gap_area = mask.difference(debris.geometry.union_all()).area / 1e6
    _numeric(report, "unep_debris_gaza", "area without cell coverage", 3.501648, gap_area, 1e-6, "km²")
    residential = layers["residential_areas_gaza"]
    _numeric(report, "residential_areas_gaza", "mapped residential union area", 5.514889,
             residential.to_crs(METRIC_CRS).geometry.union_all().area / 1e6, 1e-6, "km²")
    report.check("residential_areas_gaza", "explicit residential tags", ["residential"],
                 sorted(residential.fclass.unique().tolist()), "Generic building footprints are not classified.")
    facilities = gpd.GeoDataFrame(
        pd.concat(
            [layers["critical_facility_points_gaza"], layers["critical_facility_polygons_gaza"]],
            ignore_index=True,
        ), crs=OSM_CRS,
    )
    report.check("facilities", "combined source key", {"incomplete": 0, "duplicate_rows": 0},
                 identifiers(facilities, ("source_layer", "source_fid")), "Key is checked across both outputs.")
    report.check("facilities", "representation counts", {"poi_point": 585, "poi_polygon": 453, "building_polygon": 602},
                 facilities.representation.value_counts().to_dict(), "These are representations, not a unique facility inventory.")
    report.check("facilities", "category counts", {"education": 998, "healthcare": 642},
                 facilities.facility_category.value_counts().to_dict(), "Pharmacy remains a distinct healthcare type.")
    categories = {tag: key for key, tags in osm["facility_categories"].items() for tag in tags}
    valid = 0
    for representation, key, field in (
        ("poi_point", "facility_poi_points", "fclass"),
        ("poi_polygon", "facility_poi_polygons", "fclass"),
        ("building_polygon", "buildings", "type"),
    ):
        source = osm["layers"][key]["source_layer"]
        rows = facilities.loc[facilities.representation.eq(representation)]
        raw = read_dataframe(osm["raw_path"], layer=source, columns=["osm_id", field],
                             read_geometry=False, fids=rows.source_fid.to_numpy(), fid_as_index=True)
        aligned = raw.reindex(rows.source_fid)
        valid += int((
            rows.source_layer.eq(source).to_numpy()
            & rows.osm_id.eq(aligned.osm_id.to_numpy()).fillna(False).to_numpy()
            & rows.facility_type.eq(aligned[field].to_numpy()).fillna(False).to_numpy()
            & rows.facility_category.eq(rows.facility_type.map(categories)).fillna(False).to_numpy()
        ).sum())
    report.check("facilities", "raw source provenance", len(facilities), valid,
                 "Checked source layer, native FID, original OSM ID, explicit tag and category.")


def raster_checks(report, config, boundary):
    layer = config.datasets["worldpop"]["layers"]["population"]
    path = config.python_outputs["raster_path"]
    with rasterio.open(path) as saved, rasterio.open(config.datasets["worldpop"]["raw_path"]) as source:
        expected = {"crs": "EPSG:4326", "shape": [450, 420], "dtype": "float32", "nodata": -99999}
        report.check("WorldPop", "snapshot raster metadata", expected,
                     {"crs": str(saved.crs), "shape": list(saved.shape), "dtype": saved.dtypes[0], "nodata": saved.nodata},
                     "Required native raster structure and NoData value.")
        mask = boundary.to_crs(source.crs).geometry.iloc[0]
        window, center, _ = population_masks(source, mask, layer["band"])
        aligned = (saved.crs == source.crs and saved.transform == source.window_transform(window)
                   and saved.res == source.res)
        report.check("WorldPop", "native grid and pixel center",
                     {"affine": list(source.window_transform(window))[:6], "resolution": list(source.res),
                      "matches_source_selection": True},
                     {"affine": list(saved.transform)[:6], "resolution": list(saved.res),
                      "matches_source_selection": bool(np.array_equal(saved.read(1), center))},
                     "Compared to source-window values using the accepted pixel-center mask, no resampling.",
                     ok=bool(aligned and np.array_equal(saved.read(1), center)))
        stats = population_stats(saved.read(1), saved.nodata)
        expected_counts = {"valid_pixels": 43593, "nodata_pixels": 145407, "zero_pixels": 603}
        report.check("WorldPop", "valid, NoData and zero pixels", expected_counts,
                     {key: stats[key] for key in expected_counts}, "Valid zero and NoData remain distinct.")
        _numeric(report, "WorldPop", "known population sum", 2293514.960959, stats["sum"], 0.00001, "people")
        with rasterio.open(layer["qgis_reference"]["path"]) as reference:
            observed = compare_pixels(saved, reference)
        report.check("WorldPop", "saved QGIS pixel agreement",
                     {"mask_mismatches": 0, "common_valid_pixels": 43593, "value_mismatches": 0,
                      "maximum_absolute_difference": 0.0}, observed, "QGIS grid coefficients may differ by roundoff.")
        gap = mask.difference(box(*source.bounds))
        gap_area, _ = Geod(ellps="WGS84").geometry_area_perimeter(orient_polygons(gap))
        _numeric(report, "WorldPop", "southern source coverage gap", 7.95, abs(gap_area), 0.05, "m²")
        return box(*saved.bounds), _population_residential(saved, boundary)


def _population_residential(saved, boundary):
    # Report Gaza valid support here; the separate overlay uses metric copies.
    inside = geometry_mask(boundary.to_crs(saved.crs).geometry, saved.shape, saved.transform, invert=True)
    valid = saved.read_masks(1) != 0
    return {"valid_gaza_pixels": int((inside & valid).sum()), "valid_outside_gaza_pixels": int((~inside & valid).sum())}


def spatial_consistency(report, layers, config, raster_bounds, raster_support):
    metric = {name: horizontal(frame).to_crs(METRIC_CRS) for name, frame in layers.items()}
    mask = metric["gaza_boundary"].geometry.iloc[0]
    footprints = {
        name: box(*frame.total_bounds) for name, frame in metric.items()
        if np.isfinite(frame.total_bounds).all()
    }
    footprints["WorldPop"] = gpd.GeoSeries([raster_bounds], crs=4326).to_crs(METRIC_CRS).iloc[0]
    aligned = sorted(name for name, extent in footprints.items() if extent.intersects(mask))
    report.check("integrated", "metric extents intersect Gaza", sorted([*layers, "WorldPop"]), aligned,
                 "Finite projected bounds and a package extent check supplement native containment and raster-grid checks.")

    pairs = [
        ("osm_roads_gaza", "unosat_roads_gaza"),
        ("osm_buildings_gaza", "unosat_buildings_gaza"),
        ("unep_debris_gaza", "unosat_buildings_gaza"),
    ]
    pairs.extend(
        (facility, context)
        for facility in ("critical_facility_points_gaza", "critical_facility_polygons_gaza")
        for context in ("osm_roads_gaza", "osm_buildings_gaza")
    )
    for left, right in pairs:
        indices, _ = metric[right].sindex.query(metric[left].geometry, predicate="intersects")
        report.check(f"{left} / {right}", "exploratory intersections", "Counts reported",
                     {"left_features_intersecting": int(np.unique(indices).size),
                      "left_features": len(metric[left]), "intersection_pairs": len(indices)},
                     "Uses exact intersections in temporary EPSG:32636 copies. No matching rate or proximity threshold is imposed.",
                     ok=True)
    with rasterio.open(config.python_outputs["raster_path"]) as raster:
        residential = metric["residential_areas_gaza"].to_crs(raster.crs)
        pixels = geometry_mask(residential.geometry, raster.shape, raster.transform, invert=True)
        valid = raster.read_masks(1) != 0
        report.check("WorldPop / residential", "residential pixel-center overlap", "Counts reported",
                     {"centers_inside_mapped_land_use": int(pixels.sum()),
                      "valid_centers_inside": int((pixels & valid).sum()),
                      "nodata_centers_inside": int((pixels & ~valid).sum())},
                     "Back-projected the temporary residential geometries to the native raster. This is alignment context, not a population estimate.",
                     ok=True)
    report.check("WorldPop", "valid pixels outside Gaza mask", 0, raster_support["valid_outside_gaza_pixels"],
                 "Uses valid pixel centers on the original raster grid.")


def source_warnings(report):
    for dataset, name, observed, note in (
        ("unep_debris_gaza", "unknown and uncovered estimates", {"missing_cells": 1397, "uncovered_km²": 3.501648},
         "Null cells and uncovered area describe different limitations. Partial cells retain full estimates."),
        ("unosat_roads_gaza", "unknown damage classes", 13337, "NULL indicates unknown damage. No class establishes passability."),
        ("osm_buildings_gaza", "incomplete building types", "95.70% without an explicit type in DE-014",
         "Generic building tags do not establish function."),
        ("residential_areas_gaza", "incomplete land-use coverage", "1.51% of the Gaza area",
         "Only explicitly mapped residential polygons are included. The layer is supplementary."),
        ("facilities", "unresolved representations", "DE-015 retains separate source features",
         "No unique facility or accessibility inference is made."),
        ("integrated", "different source dates", "July 2025 damage versus November 2026 OSM",
         "Cross-layer overlap does not imply feature correspondence across sources or dates."),
        ("WorldPop", "model and source coverage", {"southern_gap_m²": 7.95},
         "Model estimates cannot verify current population or displacement. The southern gap remains uncovered."),
    ):
        report.warning(dataset, name, observed, note)


def _failure(report, layer, check, error):
    report.check(layer, check, "Successful validation", str(error), "Investigate the input or configuration separately.")


def run_validation(repository_root):
    root = Path(repository_root).resolve()
    report = Report()
    before = None
    try:
        before = snapshot(root)
        check_manifest(report, root, before)
    except (OSError, ValueError, KeyError) as error:
        _failure(report, "file integrity", "before snapshot or manifest", error)
    try:
        config = load_configuration(root)
        raw = missing_raw_inputs(config)
        report.check("raw inputs", "configured inputs", {"count": 6, "missing": {}},
                     {"count": len(config.datasets), "missing": {key: str(path) for key, path in raw.items()}},
                     "Checks all six configured raw paths.")
        gpkg = config.python_outputs["vector_path"]
        raster = config.python_outputs["raster_path"]
        report.check("GeoPackage", "file exists", True, gpkg.is_file(), "Configured processed vector package.")
        report.check("WorldPop", "file exists", True, raster.is_file(), "Configured processed population GeoTIFF.")
        frames, schemas = {}, {}
        try:
            observed = {name for name, _ in list_layers(gpkg)}
            check_layer_inventory(report, observed)
            for name in LAYERS.keys() & observed:
                try:
                    frames[name] = gpd.read_file(gpkg, layer=name, fid_as_index=True)
                    info = read_info(gpkg, layer=name)
                    schemas[name] = dict(zip(info["fields"].tolist(), info["dtypes"].tolist()))
                except Exception as error:
                    _failure(report, name, "read vector layer", error)
        except Exception as error:
            _failure(report, "GeoPackage", "read vector inventory", error)

        boundary = frames.get("gaza_boundary")
        if boundary is not None and (len(boundary) != 1 or boundary.crs is None or not (
            boundary.geom_type.eq("Polygon") & boundary.geometry.is_valid & ~boundary.geometry.is_empty
        ).all()):
            boundary = None
        for name in LAYERS:
            if name in frames and name in schemas:
                try:
                    check_vector(report, name, frames[name], schemas[name], LAYERS[name], boundary)
                except Exception as error:
                    _failure(report, name, "validate vector layer", error)

        bounds = support = None
        try:
            if boundary is None:
                raise ValueError("A valid Gaza boundary is required for WorldPop validation")
            bounds, support = raster_checks(report, config, boundary)
        except Exception as error:
            _failure(report, "WorldPop", "read and validate raster", error)
        if boundary is not None and set(frames) == set(LAYERS):
            try:
                vector_regressions(report, config, frames, boundary)
            except Exception as error:
                _failure(report, "integrated", "vector regression checks", error)
            if bounds is not None:
                try:
                    spatial_consistency(report, frames, config, bounds, support)
                except Exception as error:
                    _failure(report, "integrated", "cross-layer spatial checks", error)
    except Exception as error:
        _failure(report, "configuration", "load validation inputs", error)

    source_warnings(report)
    try:
        if before is None:
            raise ValueError("Before-validation checksum snapshot unavailable")
        after = snapshot(root)
        differences = sorted(key for key in before.keys() | after.keys() if before.get(key) != after.get(key))
        report.check("file integrity", "before-and-after SHA-256", [], differences,
                     f"Compared {len(before)} files under raw, reference and processed directories.")
    except (OSError, ValueError) as error:
        _failure(report, "file integrity", "after snapshot", error)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    root = parser.parse_args().repository_root.resolve()
    result = run_validation(root)
    result.write(root / "data/metadata")
    print(result.totals)
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
