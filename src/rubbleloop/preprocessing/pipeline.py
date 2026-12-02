"""Rebuild spatial outputs in an isolated run directory and validate them."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from shutil import copy2, copytree
from tempfile import mkdtemp
from time import perf_counter

import rasterio
from pyogrio import list_layers
from rasterio.windows import Window

from rubbleloop.core.config import load_configuration, missing_raw_inputs
from rubbleloop.preprocessing.boundary import prepare_gaza_boundary
from rubbleloop.preprocessing.critical_facilities import prepare_critical_facilities
from rubbleloop.preprocessing.osm_buildings import prepare_osm_buildings
from rubbleloop.preprocessing.osm_roads import prepare_osm_roads
from rubbleloop.preprocessing.residential_areas import prepare_residential_areas
from rubbleloop.preprocessing.unep_debris import prepare_unep_debris, read_debris_reference
from rubbleloop.preprocessing.unosat_buildings import prepare_unosat_buildings
from rubbleloop.preprocessing.unosat_roads import prepare_unosat_roads
from rubbleloop.preprocessing.worldpop import prepare_worldpop
from rubbleloop.validation.integrated import Report, check_manifest, run_validation, snapshot
from rubbleloop.validation.reproduction import compare_outputs
from rubbleloop.validation.road_debris import write_diagnostics

INPUT_TREES = ("data/raw", "data/reference")
MANIFEST = "data/metadata/de007-copy-sha256.json"
DIAGNOSTICS = ("data/metadata/de017-road-lengths.json", "data/metadata/de017-debris-sensitivity.json")
QA_REPORTS = ("data/metadata/de018-integrated-validation.json", "data/metadata/de018-integrated-validation.md")

STAGES = (
    ("Gaza boundary", prepare_gaza_boundary, ("vector_path",)),
    ("OSM roads", prepare_osm_roads, ("vector_path",)),
    ("OSM buildings", prepare_osm_buildings, ("vector_path",)),
    ("UNOSAT building damage", prepare_unosat_buildings, ("vector_path",)),
    ("UNOSAT road damage", prepare_unosat_roads, ("vector_path",)),
    ("UNEP debris", prepare_unep_debris, ("vector_path",)),
    ("WorldPop", prepare_worldpop, ("raster_path",)),
    ("Residential land use", prepare_residential_areas, ("vector_path",)),
    ("Critical facilities", prepare_critical_facilities,
     ("vector_path", "data/metadata/de015-facility-matches.json")),
    ("DE-017 diagnostics", write_diagnostics, DIAGNOSTICS),
)

REQUIRED_LAYERS = {
    "osm": {"roads", "buildings", "residential_landuse", "facility_poi_points", "facility_poi_polygons"},
    "unosat_buildings": {"building_damage"},
    "unosat_roads": {"road_damage"},
    "unep": {"debris"},
    "ocha": {"admin1"},
    "worldpop": {"population"},
}
REQUIRED_REFERENCES = {"roads", "buildings", "building_damage", "road_damage", "debris", "population"}


def _check_raster(path, band, layer=None):
    with rasterio.open(path) as source:
        if band not in source.indexes or source.crs is None:
            raise ValueError(f"{str(path)!r}: expected band {band} and a declared CRS")
        if layer and (source.crs != layer["source_crs"] or source.nodatavals[band - 1] != layer["source_nodata"]):
            raise ValueError(f"{str(path)!r}: raster CRS or NoData differs from configuration")
        source.read(band, window=Window(0, 0, 1, 1))


def _require_layer(path, layer):
    if layer not in {name for name, _ in list_layers(path)}:
        raise ValueError(f"{str(path)!r}: missing layer {layer!r}")


def _check_inputs(root, config):
    missing = missing_raw_inputs(config)
    if missing:
        details = ", ".join(f"{name} ({path})" for name, path in missing.items())
        raise ValueError(f"Missing raw inputs: {details}")
    sources = set()
    for dataset_name, required in REQUIRED_LAYERS.items():
        dataset = config.datasets[dataset_name]
        source = dataset["raw_path"]
        if not source.is_relative_to(root / INPUT_TREES[0]):
            raise ValueError(f"{source} must be under data/raw")
        sources.add(source)
        absent = required - dataset["layers"].keys()
        if absent:
            raise ValueError(f"{dataset_name}: missing configured layers {sorted(absent)}")
        for name, layer in dataset["layers"].items():
            if dataset["kind"] == "vector":
                _require_layer(source, layer["source_layer"])
            else:
                _check_raster(source, layer["band"], layer)
            reference = layer.get("qgis_reference")
            if reference is None:
                if name in REQUIRED_REFERENCES:
                    raise ValueError(f"{dataset_name}.{name}: QGIS reference is required")
                continue
            path = reference["path"]
            if not path.is_relative_to(root / INPUT_TREES[1]) or not path.is_file():
                raise ValueError(f"Expected a QGIS reference file under data/reference: {str(path)!r}")
            sources.add(path)
            if dataset["kind"] == "raster":
                _check_raster(path, 1)
            elif "\n" in path.name:
                read_debris_reference(path, reference["layer"])
            else:
                _require_layer(path, reference["layer"])
    return sources


def preflight(root):
    """Check the complete current registry, file integrity, and destinations."""
    config = load_configuration(root)
    if config.datasets.keys() != REQUIRED_LAYERS.keys():
        raise ValueError(f"Expected these six raw datasets: {', '.join(REQUIRED_LAYERS)}")
    for path in config.python_outputs.values():
        if not path.is_relative_to(root / "data/processed") or (path.exists() and not path.is_file()):
            raise ValueError(f"Unsafe output destination: {path}. Use a file under data/processed.")
    for relative in INPUT_TREES:
        directory = root / relative
        if directory.resolve() != directory or any(path.is_symlink() for path in directory.rglob("*")):
            raise ValueError(f"Use regular local inputs under {directory}; symbolic links are unsupported")
    sources = _check_inputs(root, config)

    manifest_path = root / MANIFEST
    if not manifest_path.is_file() or manifest_path.resolve() != manifest_path:
        raise ValueError(f"Missing or redirected DE-007 manifest: {manifest_path}")
    before = snapshot(root)
    report = Report()
    check_manifest(report, root, before)
    if report.exit_code:
        raise ValueError(f"DE-007 manifest mismatch: {report.checks[0]['observed']}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not manifest:
        raise ValueError("DE-007 manifest contains no checksum entries")
    required = set()
    for path in sources:
        if path.is_dir():
            required.update(file.relative_to(root).as_posix() for file in path.rglob("*") if file.is_file())
        else:
            required.add(path.relative_to(root).as_posix())
    unlisted = sorted(required - manifest.keys())
    if unlisted:
        raise ValueError(f"Configured inputs lack DE-007 manifest entries: {unlisted}")
    return config, before, len(manifest)


def _copy_inputs(root, workspace):
    (workspace / "config").mkdir()
    for name in ("datasets.yaml", "preprocessing.yaml"):
        copy2(root / "config" / name, workspace / "config" / name)
    for relative in INPUT_TREES:
        copytree(root / relative, workspace / relative)
    (workspace / MANIFEST).parent.mkdir(parents=True)
    copy2(root / MANIFEST, workspace / MANIFEST)
    return load_configuration(workspace)


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class _Run:
    def __init__(self, workspace):
        self.workspace = workspace
        self.clock = perf_counter()
        self.summary = {"workspace": str(workspace), "started_at": _utc_now(), "stages": []}

    def log(self, message):
        line = f"{_utc_now()} {message}"
        print(line, flush=True)
        with (self.workspace / "pipeline.log").open("a", encoding="utf-8") as log:
            log.write(f"{line}\n")

    def stage(self, name, action, paths=()):
        record = {"name": name, "started_at": _utc_now(), "output_paths": [str(path) for path in paths]}
        self.summary["stages"].append(record)
        self.log(f"START {name}")
        start = perf_counter()
        try:
            result = action()
        except Exception as error:
            record.update(status="FAIL", error=f"{type(error).__name__}: {error}")
            raise
        else:
            record["status"] = "PASS"
            return result
        finally:
            record.update(finished_at=_utc_now(), duration_seconds=round(perf_counter() - start, 3))
            details = f" — {record['error']}" if "error" in record else ""
            self.log(f"{record['status']} {name} ({record['duration_seconds']:.3f}s){details}")
            for path in record["output_paths"]:
                self.log(f"  Output: {path}")

    def finish(self):
        status = "FAIL" if "error" in self.summary else "PASS"
        self.summary.update(status=status, finished_at=_utc_now(),
                            duration_seconds=round(perf_counter() - self.clock, 3))
        self.log(f"{status} pipeline ({self.summary['duration_seconds']:.3f}s)")
        (self.workspace / "pipeline-summary.json").write_text(
            json.dumps(self.summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        return self.summary


def _validate_workspace(run):
    report = run_validation(run.workspace)
    report.write(run.workspace / "data/metadata")
    run.summary["validation"] = report.totals
    run.log(f"Integrated validation: {report.totals}")
    if report.exit_code:
        raise ValueError(f"Integrated validation found {report.totals['FAIL']} failed checks; see QA reports")


def _verify_original(run, root, before):
    after = snapshot(root)
    changed = sorted(path for path in before.keys() | after.keys() if before.get(path) != after.get(path))
    run.summary["original_file_integrity"] = {"checked": len(before), "changed": changed}
    if changed:
        raise ValueError(f"Original file SHA-256 checks detected changes: {changed}")


def _compare_approved(run, root, config, staged):
    run.summary["comparison"] = compare_outputs(config, staged)
    diagnostics = {}
    for relative in DIAGNOSTICS:
        original = root / relative
        if original.is_file():
            expected = json.loads(original.read_text(encoding="utf-8"))
            actual = json.loads((run.workspace / relative).read_text(encoding="utf-8"))
            if expected != actual:
                raise ValueError(f"Rebuilt diagnostic differs from original report: {relative}")
            diagnostics[relative] = "equal"
        else:
            diagnostics[relative] = "original report unavailable"
    run.summary["comparison"]["diagnostics"] = diagnostics


def run_pipeline(repository_root, *, compare_approved=False):
    """Run locally, keeping staged outputs and reports for inspection."""
    root = Path(repository_root).resolve()
    parent = root / "data/outputs/pipeline"
    if not root.is_dir() or parent.resolve() != parent:
        raise ValueError(f"Unsafe pipeline workspace: {parent}")
    parent.mkdir(parents=True, exist_ok=True)
    workspace = Path(mkdtemp(prefix="run-", dir=parent))
    run = _Run(workspace)
    run.log(f"Workspace: {workspace}")
    before = None
    try:
        config, before, count = run.stage("Preflight", lambda: preflight(root))
        run.summary["manifest_entries"] = count
        staged = run.stage("Isolate inputs", lambda: _copy_inputs(root, workspace),
                           tuple(workspace / path for path in (*INPUT_TREES, MANIFEST)))
        for name, action, outputs in STAGES:
            paths = [staged.python_outputs[item] if item in staged.python_outputs else workspace / item
                     for item in outputs]
            run.stage(name, lambda: action(workspace), paths)
        run.stage("DE-018 integrated validation", lambda: _validate_workspace(run),
                  tuple(workspace / path for path in QA_REPORTS))
        if compare_approved:
            run.stage("Compare approved outputs", lambda: _compare_approved(run, root, config, staged))
    except Exception as error:
        run.summary["error"] = f"{type(error).__name__}: {error}"
    if before is not None:
        try:
            run.stage("Original file integrity", lambda: _verify_original(run, root, before))
        except Exception as error:
            run.summary.setdefault("error", f"{type(error).__name__}: {error}")
    return run.finish()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository_root", type=Path)
    parser.add_argument("--compare-approved", action="store_true", help="Compare against existing processed outputs")
    args = parser.parse_args()
    try:
        result = run_pipeline(args.repository_root, compare_approved=args.compare_approved)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    return int(result["status"] == "FAIL")


if __name__ == "__main__":
    raise SystemExit(main())
