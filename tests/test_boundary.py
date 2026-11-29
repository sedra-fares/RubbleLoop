"""Gaza boundary preprocessing tests with synthetic Admin 1 geometries."""

from pathlib import Path

import geopandas as gpd
import pytest
from shapely.geometry import Polygon, box

from rubbleloop.core.config import load_configuration
from rubbleloop.preprocessing import boundary


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    source_config = Path(__file__).resolve().parents[1] / "config"
    for name in ("datasets.yaml", "preprocessing.yaml"):
        (config_dir / name).write_bytes((source_config / name).read_bytes())
    monkeypatch.setattr(boundary, "REFERENCE_AREA_KM2", 123.0907)
    return tmp_path, load_configuration(tmp_path)


def write_admin1(config, codes, geometries):
    input_path = config.datasets["ocha"]["raw_path"]
    input_path.parent.mkdir(parents=True, exist_ok=True)
    frame = gpd.GeoDataFrame(
        {"adm1_pcode": codes, "adm1_name": ["Test region"] * len(codes)},
        geometry=geometries,
        crs="EPSG:4326",
    )
    frame.to_file(input_path, driver="GeoJSON", engine="pyogrio", index=False)
    return input_path


def test_writes_only_gaza_to_configured_layer(checkout):
    root, config = checkout
    geometry = box(0, 0, 0.1, 0.1)
    path = write_admin1(config, ["PS01", "PS02"], [box(1, 1, 2, 2), geometry])
    original = path.read_bytes()
    output = config.python_outputs["vector_path"]
    output.parent.mkdir(parents=True)
    existing = gpd.GeoDataFrame({"label": ["keep"]}, geometry=[geometry], crs="EPSG:4326")
    existing.to_file(output, layer="existing", driver="GPKG", engine="pyogrio", index=False)

    assert boundary.prepare_gaza_boundary(root) == pytest.approx(123.0907, abs=0.0001)
    result = gpd.read_file(output, layer="gaza_boundary")
    assert result["adm1_pcode"].tolist() == ["PS02"]
    assert result["adm1_name"].tolist() == ["Test region"]
    assert result.crs.to_epsg() == 4326
    assert result.geometry.iloc[0].is_valid and result.geometry.iloc[0].equals(geometry)
    assert gpd.read_file(output, layer="existing")["label"].tolist() == ["keep"]
    assert path.read_bytes() == original


@pytest.mark.parametrize("codes", [["PS01"], ["PS02", "PS02"]])
def test_rejects_missing_or_duplicate_boundary(checkout, codes):
    root, config = checkout
    write_admin1(config, codes, [box(0, 0, 0.1, 0.1)] * len(codes))
    with pytest.raises(ValueError, match="Expected one Gaza boundary feature"):
        boundary.prepare_gaza_boundary(root)
    assert not config.python_outputs["vector_path"].exists()


@pytest.mark.parametrize(
    ("geometry", "message"),
    [
        (Polygon([(0, 0), (1, 1), (1, 0), (0, 1), (0, 0)]), "valid Polygon"),
        (box(0, 0, 1, 1), "differs from the historical reference"),
    ],
)
def test_rejects_invalid_geometry_or_area(checkout, geometry, message):
    root, config = checkout
    write_admin1(config, ["PS02"], [geometry])
    with pytest.raises(ValueError, match=message):
        boundary.prepare_gaza_boundary(root)
    assert not config.python_outputs["vector_path"].exists()


def test_rejects_wrong_crs():
    frame = gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1)], crs="EPSG:3857")
    with pytest.raises(ValueError, match="Expected boundary CRS EPSG:4326"):
        boundary._validate_boundary(frame, "EPSG:4326", "Polygon")
