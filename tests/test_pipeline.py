import json
from datetime import datetime
from pathlib import Path
from shutil import copytree

import geopandas as gpd
import pytest
from shapely.geometry import LineString

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing import pipeline
from rubbleloop.validation.integrated import Report
from rubbleloop.validation.reproduction import _compare_layer

REPOSITORY = Path(__file__).resolve().parents[1]
EXPECTED_ORDER = [
    "Gaza boundary", "OSM roads", "OSM buildings", "UNOSAT building damage",
    "UNOSAT road damage", "UNEP debris", "WorldPop", "Residential land use",
    "Critical facilities", "DE-017 diagnostics",
]


@pytest.fixture
def configured_root(tmp_path):
    copytree(REPOSITORY / "config", tmp_path / "config")
    return tmp_path


@pytest.fixture
def simulated_pipeline(configured_root, monkeypatch):
    root = configured_root
    original = load_configuration(root).python_outputs["vector_path"]
    original.parent.mkdir(parents=True)
    original.write_bytes(b"approved package")
    raster = load_configuration(root).python_outputs["raster_path"]
    raster.write_bytes(b"approved raster")
    calls = []

    monkeypatch.setattr(pipeline, "preflight",
                        lambda original_root: (load_configuration(original_root), pipeline.snapshot(original_root), 150))

    def isolate(original_root, workspace):
        copytree(original_root / "config", workspace / "config")
        return load_configuration(workspace)

    def action(name):
        def process(workspace):
            calls.append(name)
            assert workspace != root
            output = load_configuration(workspace).python_outputs["vector_path"]
            output.parent.mkdir(exist_ok=True, parents=True)
            output.write_bytes(b"isolated package")
        return process

    monkeypatch.setattr(pipeline, "_copy_inputs", isolate)
    monkeypatch.setattr(pipeline, "STAGES", tuple(
        (name, action(name), outputs) for name, _, outputs in pipeline.STAGES
    ))
    return root, original, raster, calls


def test_preflight_reports_missing_raw_before_writing(configured_root, monkeypatch):
    def unexpected(_root):
        pytest.fail("preprocessing ran despite unavailable raw data")

    monkeypatch.setattr(pipeline, "STAGES", (("unexpected", unexpected, ()),))
    result = pipeline.run_pipeline(configured_root)
    assert result["status"] == "FAIL"
    assert all(name in result["error"] for name in pipeline.REQUIRED_LAYERS)
    assert [row["name"] for row in result["stages"]] == ["Preflight"]
    assert not (Path(result["workspace"]) / "data").exists()
    assert not (configured_root / "data/processed").exists()


def test_preflight_rejects_outputs_under_raw(configured_root):
    registry = configured_root / "config/datasets.yaml"
    registry.write_text(registry.read_text().replace("data/processed/rubble_loop.gpkg",
                                                    "data/raw/rubble_loop.gpkg"))
    result = pipeline.run_pipeline(configured_root)
    assert result["status"] == "FAIL"
    assert "Unsafe output destination" in result["error"]
    assert not (Path(result["workspace"]) / "data").exists()


@pytest.mark.parametrize("failure", [False, True])
def test_integrated_status_and_summary(simulated_pipeline, monkeypatch, failure):
    root, original, raster, calls = simulated_pipeline

    def validate(workspace):
        calls.append("DE-018 integrated validation")
        assert load_configuration(workspace).python_outputs["vector_path"].read_bytes() == b"isolated package"
        result = Report()
        result.warning("source", "known limitation", 7, "Documented warning.")
        if failure:
            result.check("synthetic", "example", 0, 1, "Expected failure.")
        return result

    monkeypatch.setattr(pipeline, "run_validation", validate)
    captured = []
    run_pipeline = pipeline.run_pipeline

    def record(*args, **kwargs):
        captured.append(run_pipeline(*args, **kwargs))
        return captured[0]

    monkeypatch.setattr(pipeline, "run_pipeline", record)
    monkeypatch.setattr("sys.argv", ["pipeline", str(root)])
    assert pipeline.main() == int(failure)
    result = captured[0]
    assert calls == [*EXPECTED_ORDER, "DE-018 integrated validation"]
    assert result["validation"] == {"PASS": 0, "WARNING": 1, "FAIL": int(failure)}
    assert result["status"] == ("FAIL" if failure else "PASS")
    assert original.read_bytes() == b"approved package"
    assert raster.read_bytes() == b"approved raster"
    assert result["original_file_integrity"] == {"checked": 2, "changed": []}
    workspace = Path(result["workspace"])
    assert json.loads((workspace / "pipeline-summary.json").read_text()) == result
    assert all((workspace / name).is_file() for name in pipeline.QA_REPORTS)
    assert "Integrated validation" in (workspace / "pipeline.log").read_text()
    for row in result["stages"]:
        assert datetime.fromisoformat(row["started_at"]) <= datetime.fromisoformat(row["finished_at"])
        assert row["duration_seconds"] >= 0
        assert all(Path(path).is_relative_to(workspace) for path in row["output_paths"])


def test_preprocessing_failure_stops_downstream(simulated_pipeline, monkeypatch):
    root, original, raster, calls = simulated_pipeline

    def stop(workspace):
        assert load_configuration(workspace).python_outputs["vector_path"].read_bytes() == b"isolated package"
        raise RuntimeError("synthetic clipping error")

    first, second, *remaining = pipeline.STAGES
    monkeypatch.setattr(pipeline, "STAGES", (first, (second[0], stop, second[2]), *remaining))
    result = pipeline.run_pipeline(root)
    assert calls == ["Gaza boundary"]
    assert result["status"] == "FAIL"
    assert result["stages"][-2]["error"] == "RuntimeError: synthetic clipping error"
    assert result["stages"][-1]["name"] == "Original file integrity"
    assert original.read_bytes() == b"approved package"
    assert raster.read_bytes() == b"approved raster"
    assert result["original_file_integrity"]["changed"] == []
    assert "synthetic clipping error" in (Path(result["workspace"]) / "pipeline.log").read_text()


def test_semantic_comparison_uses_source_keys_and_checks_z(tmp_path):
    a = tmp_path / "approved.gpkg"
    b = tmp_path / "rebuilt.gpkg"
    coords = [(0, 0, 2), (1, 0, 3)]
    roads = gpd.GeoDataFrame(
        {"OBJECTID": [1, 2], "class_code": [None, 2]},
        geometry=[LineString(coords), LineString([(1, 0, 3), (2, 0, 5)])],
        crs="EPSG:3857",
    )
    roads.to_file(a, layer="roads", index=False)
    reordered = roads.iloc[::-1].copy()
    reordered.loc[0, "geometry"] = LineString(coords[::-1])
    reordered.to_file(b, layer="roads", index=False)
    assert _compare_layer(a, b, "roads", ("OBJECTID",))["features"] == 2
    reordered.loc[0, "geometry"] = LineString([(0, 0, 9), (1, 0, 3)])
    reordered.to_file(b, layer="roads", index=False)
    with pytest.raises(ValueError, match="0 XY and 1 XYZ"):
        _compare_layer(a, b, "roads", ("OBJECTID",))
