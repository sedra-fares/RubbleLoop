"""Test the configuration contract with temporary YAML and paths."""

from pathlib import Path

import pytest
import yaml

from rubbleloop.core.config import (
    ConfigurationError,
    load_configuration,
    missing_raw_inputs,
)


@pytest.fixture
def repository(tmp_path):
    root = tmp_path / "checkout"
    config = root / "config"
    config.mkdir(parents=True)

    # Copy only the YAML so these tests always run without real datasets.
    source = Path(__file__).resolve().parents[1] / "config"
    for name in ("datasets.yaml", "preprocessing.yaml"):
        (config / name).write_bytes((source / name).read_bytes())
    return root


def change_yaml(root, filename, keys, value):
    path = root / "config" / filename
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    section = document
    for key in keys[:-1]:
        section = section[key]
    if value is None:
        del section[keys[-1]]
    else:
        section[keys[-1]] = value
    path.write_text(yaml.safe_dump(document), encoding="utf-8")


def test_loads_configuration_from_explicit_root(repository, monkeypatch):
    monkeypatch.chdir(repository.parent)
    config = load_configuration(repository)
    assert len(config.datasets) == 6
    assert sum(len(dataset["layers"]) for dataset in config.datasets.values()) == 10
    roads = config.datasets["osm"]["layers"]["roads"]
    assert roads["source_layer"] == "gis_osm_roads_free"
    assert roads["qgis_reference"]["path"] == repository / "data/reference/qgis/rubble_loop.gpkg"
    assert config.datasets["unep"]["layers"]["debris"]["qgis_reference"]["path"].name == (
        "rubble_loop.gpkg\n.gpkg"
    )
    assert config.python_outputs["vector_path"] == repository / "data/processed/rubble_loop.gpkg"
    assert config.preprocessing["boundary"]["field"] == "adm1_pcode"
    assert config.preprocessing["boundary"]["value"] == "PS02"
    assert config.preprocessing["preserve_source_missing_values"] is True
    assert config.preprocessing["boundary"]["dataset"] == "ocha"
    assert config.preprocessing["boundary"]["layer"] == "admin1"
    assert config.preprocessing["unep"]["boundary_cell_estimates"] == "retain_original"
    assert config.preprocessing["worldpop"] == {
        "mask_rule": "pixel_center",
        "grid_alignment": "native",
        "preserve_source_nodata": True,
    }
    population = config.datasets["worldpop"]["layers"]["population"]
    assert (population["band"], population["source_crs"], population["source_nodata"]) == (
        1, "EPSG:4326", -99999
    )
    assert population["qgis_reference"]["path"] != config.python_outputs["raster_path"]
    assert all(
        layer["qgis_reference"]["path"] != config.python_outputs["vector_path"]
        for dataset in config.datasets.values() if dataset["kind"] == "vector"
        for layer in dataset["layers"].values() if "qgis_reference" in layer
    )


def test_raw_existence_check_is_separate(repository):
    config = load_configuration(repository)
    missing = missing_raw_inputs(config)
    assert set(missing) == set(config.datasets)

    vector = missing["unosat_buildings"]
    vector.mkdir(parents=True)
    raster = missing["worldpop"]
    raster.parent.mkdir(parents=True)
    raster.touch()
    assert missing_raw_inputs(config) == {
        key: value for key, value in missing.items() if key not in {"unosat_buildings", "worldpop"}
    }


@pytest.mark.parametrize(
    ("filename", "keys", "value", "message"),
    [
        ("datasets.yaml", ("datasets",), None, "registry.datasets is required"),
        ("datasets.yaml", ("datasets", "osm", "raw_path"), 7, "raw_path must be non-empty text"),
        ("datasets.yaml", ("datasets", "osm", "layers", "roads", "source_layer"), None, "source_layer is required"),
        ("datasets.yaml", ("datasets", "worldpop", "layers", "population", "band"), True, "band must be a positive integer"),
        ("datasets.yaml", ("python_outputs", "vector_path"), "data/processed/output.tif", "must end in"),
        ("preprocessing.yaml", ("boundary", "layer"), "unknown", "configured vector dataset and layer"),
        ("preprocessing.yaml", ("boundary", "field"), None, "boundary.field is required"),
        ("preprocessing.yaml", ("boundary", "field"), "unknown", "configured source attribute"),
        ("preprocessing.yaml", ("unep", "boundary_cell_estimates"), "area_weighted", "must be retain_original"),
        ("datasets.yaml", ("datasets", "osm", "layers", "roads", "source_attributes"), ["osm_id", 2], "list of field names"),
        ("datasets.yaml", ("datasets", "worldpop", "layers", "population", "source_crs"), None, "source_crs is required"),
        ("preprocessing.yaml", ("worldpop", "mask_rule"), "all_touched", "worldpop.mask_rule must be pixel_center"),
    ],
)
def test_invalid_fields(repository, filename, keys, value, message):
    change_yaml(repository, filename, keys, value)
    with pytest.raises(ConfigurationError, match=message) as error:
        load_configuration(repository)
    assert filename in str(error.value)


def test_malformed_yaml(repository):
    (repository / "config/datasets.yaml").write_text("datasets: [\n", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="datasets.yaml: could not read YAML"):
        load_configuration(repository)


@pytest.mark.parametrize("path", ["/tmp/file.gpkg", "C:/data/file.gpkg", "../file.gpkg"])
def test_paths_cannot_escape_repository(repository, path):
    change_yaml(repository, "datasets.yaml", ("datasets", "osm", "raw_path"), path)
    with pytest.raises(ConfigurationError, match=r"datasets\.osm\.raw_path must"):
        load_configuration(repository)


def test_symlink_cannot_escape_repository(repository):
    (repository / "external").symlink_to(repository.parent, target_is_directory=True)
    change_yaml(repository, "datasets.yaml", ("datasets", "osm", "raw_path"), "external/file.gpkg")
    with pytest.raises(ConfigurationError, match="must point inside the repository"):
        load_configuration(repository)


def test_rejects_python_specific_yaml_tag(repository):
    path = repository / "config/preprocessing.yaml"
    path.write_text("boundary: !!python/name:builtins.str ''\n", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="preprocessing.yaml: could not read YAML"):
        load_configuration(repository)


def test_configuration_file_cannot_escape_repository(repository):
    path = repository / "config/datasets.yaml"
    outside = repository.parent / "datasets.yaml"
    path.rename(outside)
    path.symlink_to(outside)
    with pytest.raises(ConfigurationError, match="configuration file must be inside"):
        load_configuration(repository)


@pytest.mark.parametrize(
    "keys",
    [("preserve_source_missing_values",), ("worldpop", "preserve_source_nodata")],
)
@pytest.mark.parametrize("value", ["true", False, 1, None])
def test_mandatory_preservation_requires_boolean_true(repository, keys, value):
    change_yaml(repository, "preprocessing.yaml", keys, value)
    field = ".".join(keys)
    expectation = "is required" if value is None else "must be the boolean true"
    with pytest.raises(ConfigurationError, match=rf"{field} {expectation}"):
        load_configuration(repository)
