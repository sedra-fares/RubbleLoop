"""Synthetic tests for integrated spatial QA reporting and failure behavior."""

import json
import subprocess
import sys

import geopandas as gpd
import pytest
from shapely.geometry import Polygon, box

from rubbleloop.validation.integrated import LayerSpec, Report, check_layer_inventory, check_vector

SPEC = LayerSpec(1, "EPSG:4326", "Polygon", {"source_id": "object"}, ("source_id",))


def polygon_frame(geometries, ids):
    return gpd.GeoDataFrame({"source_id": ids}, geometry=geometries, crs="EPSG:4326")


def test_inventory_reports_missing_and_unexpected_layers_separately():
    report = Report()
    check_layer_inventory(report, ["present", "extra"], {"present": SPEC, "missing": SPEC})
    assert [(item["status"], item["observed"]) for item in report.checks] == [
        ("FAIL", ["missing"]), ("WARNING", ["extra"]),
    ]


@pytest.mark.parametrize(
    ("issue", "check"),
    [
        ("fields", "required fields and storage types"),
        ("invalid", "geometry defects"),
        ("count", "snapshot feature count"),
        ("identifier", "identifiers"),
    ],
)
def test_vector_reports_failures_for_synthetic_inputs(issue, check):
    boundary = polygon_frame([box(0, 0, 4, 4)], ["Gaza"])
    valid = box(0, 0, 1, 1)
    frame = polygon_frame([valid], ["a"])
    schema = {"source_id": "object"}
    if issue == "fields":
        frame, schema = frame.drop(columns="source_id"), {}
    elif issue == "invalid":
        frame = polygon_frame([Polygon([(0, 0), (1, 1), (1, 0), (0, 1), (0, 0)])], ["a"])
    elif issue == "count":
        frame = polygon_frame([valid, valid], ["a", "b"])
    else:
        frame = polygon_frame([valid, valid, valid], ["", "b", "b"])
    report = Report()
    check_vector(report, "fixture", frame, schema, SPEC, boundary)
    failed = {item["check"]: item["observed"] for item in report.checks if item["status"] == "FAIL"}
    assert check in failed
    if issue == "identifier":
        assert failed[check] == {"incomplete": 1, "duplicate_rows": 1}


def test_report_preserves_warning_and_status_summary(tmp_path):
    report = Report()
    report.check("fixture", "known count", 3, 3, "Matching value.")
    report.warning("fixture", "limitation", 2, "Known gap.")
    assert report.exit_code == 0
    report.check("fixture", "snapshot count", 3, 4, "Unexpected count.")
    report.write(tmp_path)
    data = json.loads((tmp_path / "de018-integrated-validation.json").read_text())
    assert data["totals"] == {"PASS": 1, "WARNING": 1, "FAIL": 1}
    assert report.exit_code == 1
    assert "WARNING" in (tmp_path / "de018-integrated-validation.md").read_text()


def test_cli_returns_nonzero_and_writes_report_without_real_data(tmp_path):
    run = subprocess.run(
        [sys.executable, "-m", "rubbleloop.validation.integrated", str(tmp_path)],
        capture_output=True, text=True, check=False,
    )
    assert run.returncode == 1
    report = json.loads((tmp_path / "data/metadata/de018-integrated-validation.json").read_text())
    assert report["totals"]["FAIL"] > 0
    assert report["totals"]["WARNING"] == 7
    assert any(row["dataset"] == "configuration" and row["status"] == "FAIL" for row in report["checks"])
