"""Tests for the debris distribution summary."""



import geopandas as gpd
import pytest
from shapely.geometry import box

from rubbleloop.analysis.debris_distribution import analyze_debris_distribution


@pytest.fixture
def sample_project(tmp_path):
    """Create a minimal configured project with sample spatial data."""
    config_dir = tmp_path / "config"
    config_dir.mkdir()

    datasets_yaml = """
datasets:
  gaza:
    kind: vector
    raw_path: data/raw/boundary.gpkg
    layers:
      boundary:
        source_crs: EPSG:32636
        source_layer: boundary
        source_geometry: Polygon
        source_attributes: [adm1_pcode]
        output_layer: gaza_boundary
  unep:
    kind: vector
    raw_path: data/raw/debris.gpkg
    layers:
      debris:
        source_crs: EPSG:32636
        source_layer: debris
        source_geometry: MultiPolygon
        source_attributes: [debris_0725]
        output_layer: unep_debris_gaza
python_outputs:
  vector_path: data/processed/rubble_loop.gpkg
  raster_path: data/processed/worldpop_gaza_2025.tif
"""

    preprocessing_yaml = """
boundary:
  dataset: gaza
  layer: boundary
  field: adm1_pcode
  value: PS02
preserve_source_missing_values: true
unep:
  boundary_cell_estimates: retain_original
worldpop:
  preserve_source_nodata: true
  mask_rule: pixel_center
  grid_alignment: native
output_formats:
  vector: GPKG
  raster: GTiff
"""

    (config_dir / "datasets.yaml").write_text(datasets_yaml)
    (config_dir / "preprocessing.yaml").write_text(preprocessing_yaml)

    output_path = tmp_path / "data/processed/rubble_loop.gpkg"
    output_path.parent.mkdir(parents=True)

    boundary = gpd.GeoDataFrame(
        {"adm1_pcode": ["PS02"]},
        geometry=[box(0, 0, 10, 10)],
        crs="EPSG:32636",
    )

    debris = gpd.GeoDataFrame(
        {"debris_0725": [10.0, 20.0, None, 0.0, 100.0]},
        geometry=[
            box(1, 1, 2, 2),
            box(2, 2, 3, 3),
            box(3, 3, 4, 4),
            box(4, 4, 5, 5),
            box(9, 9, 11, 11),
        ],
        crs="EPSG:32636",
    )

    boundary.to_file(output_path, layer="gaza_boundary", index=False)
    debris.to_file(output_path, layer="unep_debris_gaza", index=False)

    return tmp_path


def test_debris_distribution_counts(sample_project):
    result = analyze_debris_distribution(sample_project)

    assert result["total_cells"] == 5
    assert result["known_cells"] == 4
    assert result["missing_cells"] == 1
    assert result["zero_cells"] == 1
    assert result["positive_cells"] == 3
    assert result["partially_outside_boundary_cells"] == 1


def test_debris_distribution_statistics(sample_project):
    result = analyze_debris_distribution(sample_project)

    assert result["total_known_debris_tonnes"] == pytest.approx(130.0)
    assert result["mean_debris_tonnes"] == pytest.approx(32.5)
    assert result["median_debris_tonnes"] == pytest.approx(15.0)
    assert result["min_debris_tonnes"] == pytest.approx(0.0)
    assert result["max_debris_tonnes"] == pytest.approx(100.0)
    assert result["percentiles"]["25"] == pytest.approx(7.5)
    assert result["percentiles"]["50"] == pytest.approx(15.0)
    assert result["percentiles"]["75"] == pytest.approx(40.0)


def test_debris_distribution_metadata(sample_project):
    result = analyze_debris_distribution(sample_project)

    assert result["layer"] == "unep_debris_gaza"
    assert result["crs"] == "EPSG:32636"
