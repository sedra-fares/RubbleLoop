"""Load and validate repository configuration without opening spatial datasets."""

from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

import yaml


class ConfigurationError(ValueError):
    """The repository configuration could not be read or is invalid."""


@dataclass
class Configuration:
    datasets: dict
    python_outputs: dict[str, Path]
    preprocessing: dict


def load_configuration(repository_root: str | Path) -> Configuration:
    """Read both YAML files and resolve their data paths from repository_root."""
    root = Path(repository_root).resolve()
    datasets_file = root / "config/datasets.yaml"
    preprocessing_file = root / "config/preprocessing.yaml"

    try:
        registry = _read_yaml(datasets_file, root)
        datasets = _mapping(registry, "datasets", "registry")
        outputs = _mapping(registry, "python_outputs", "registry")
        for key, extension in (("vector_path", ".gpkg"), ("raster_path", ".tif")):
            path = _resolve_path(outputs, key, "python_outputs", root)
            if path.suffix.lower() != extension:
                raise ConfigurationError(f"python_outputs.{key} must end in {extension}")
        for dataset_id, dataset in datasets.items():
            _validate_dataset(dataset, f"datasets.{dataset_id}", root)
    except ConfigurationError as error:
        raise ConfigurationError(f"{datasets_file}: {error}") from error

    try:
        preprocessing = _read_yaml(preprocessing_file, root)
        _validate_preprocessing(preprocessing, datasets)
    except ConfigurationError as error:
        raise ConfigurationError(f"{preprocessing_file}: {error}") from error

    return Configuration(datasets, outputs, preprocessing)


def missing_raw_inputs(configuration: Configuration) -> dict[str, Path]:
    """Explicitly check for missing raw files or File Geodatabase directories."""
    return {
        name: dataset["raw_path"]
        for name, dataset in configuration.datasets.items()
        if not dataset["raw_path"].exists()
    }


def _read_yaml(path: Path, root: Path) -> dict:
    try:
        resolved = path.resolve()
        if not resolved.is_relative_to(root):
            raise ConfigurationError("configuration file must be inside the repository")
        document = yaml.safe_load(resolved.read_text(encoding="utf-8"))
    except (OSError, RuntimeError, UnicodeError, yaml.YAMLError) as error:
        raise ConfigurationError(f"could not read YAML: {error}") from error
    if not isinstance(document, dict):
        raise ConfigurationError("expected a YAML mapping")
    return document


def _required(mapping: dict, key: str, location: str):
    if key not in mapping:
        raise ConfigurationError(f"{location}.{key} is required")
    return mapping[key]


def _mapping(mapping: dict, key: str, location: str) -> dict:
    value = _required(mapping, key, location)
    if not isinstance(value, dict) or not value:
        raise ConfigurationError(f"{location}.{key} must be a non-empty mapping")
    if any(not isinstance(name, str) or not name.strip() for name in value):
        raise ConfigurationError(f"{location}.{key} must have non-empty text keys")
    return value


def _text(mapping: dict, key: str, location: str) -> str:
    value = _required(mapping, key, location)
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError(f"{location}.{key} must be non-empty text")
    return value


def _resolve_path(mapping: dict, key: str, location: str, root: Path) -> Path:
    value = _text(mapping, key, location)
    if PureWindowsPath(value).anchor or "\\" in value:
        raise ConfigurationError(f"{location}.{key} must be a relative path using '/'")
    try:
        path = (root / value).resolve()
    except (ValueError, OSError, RuntimeError) as error:
        raise ConfigurationError(f"{location}.{key} is an invalid path: {error}") from error
    if path == root or not path.is_relative_to(root):
        raise ConfigurationError(f"{location}.{key} must point inside the repository")
    mapping[key] = path
    return path


def _validate_dataset(dataset: dict, location: str, root: Path) -> None:
    if not isinstance(dataset, dict):
        raise ConfigurationError(f"{location} must be a mapping")
    _resolve_path(dataset, "raw_path", location, root)
    kind = _text(dataset, "kind", location)
    if kind not in ("vector", "raster"):
        raise ConfigurationError(f"{location}.kind must be vector or raster")

    for name, layer in _mapping(dataset, "layers", location).items():
        layer_location = f"{location}.layers.{name}"
        if not isinstance(layer, dict):
            raise ConfigurationError(f"{layer_location} must be a mapping")
        _text(layer, "source_crs", layer_location)
        if kind == "vector":
            _text(layer, "source_layer", layer_location)
            _text(layer, "source_geometry", layer_location)
            attributes = _required(layer, "source_attributes", layer_location)
            if not isinstance(attributes, list) or not attributes or any(
                not isinstance(attribute, str) or not attribute.strip() for attribute in attributes
            ):
                raise ConfigurationError(f"{layer_location}.source_attributes must be a list of field names")
            _text(layer, "output_layer", layer_location)
        else:
            band = _required(layer, "band", layer_location)
            if type(band) is not int or band < 1:
                raise ConfigurationError(f"{layer_location}.band must be a positive integer")
            nodata = _required(layer, "source_nodata", layer_location)
            if type(nodata) not in (int, float):
                raise ConfigurationError(f"{layer_location}.source_nodata must be numeric")
        if "qgis_reference" in layer:
            reference = _mapping(layer, "qgis_reference", layer_location)
            ref_location = f"{layer_location}.qgis_reference"
            _resolve_path(reference, "path", ref_location, root)
            if kind == "vector":
                _text(reference, "layer", ref_location)


def _validate_preprocessing(preprocessing: dict, datasets: dict) -> None:
    boundary = _mapping(preprocessing, "boundary", "preprocessing")
    dataset_name = _text(boundary, "dataset", "boundary")
    layer_name = _text(boundary, "layer", "boundary")
    dataset = datasets.get(dataset_name)
    if dataset is None or dataset["kind"] != "vector" or layer_name not in dataset["layers"]:
        raise ConfigurationError("boundary must refer to a configured vector dataset and layer")
    field = _text(boundary, "field", "boundary")
    if field not in dataset["layers"][layer_name]["source_attributes"]:
        raise ConfigurationError("boundary.field must be a configured source attribute")
    _text(boundary, "value", "boundary")

    preserve = _required(preprocessing, "preserve_source_missing_values", "preprocessing")
    if preserve is not True:
        raise ConfigurationError("preserve_source_missing_values must be the boolean true")

    unep = _mapping(preprocessing, "unep", "preprocessing")
    worldpop = _mapping(preprocessing, "worldpop", "preprocessing")
    if _required(worldpop, "preserve_source_nodata", "worldpop") is not True:
        raise ConfigurationError("worldpop.preserve_source_nodata must be the boolean true")
    formats = _mapping(preprocessing, "output_formats", "preprocessing")
    for section, location, key, expected in (
        (unep, "unep", "boundary_cell_estimates", "retain_original"),
        (worldpop, "worldpop", "mask_rule", "pixel_center"),
        (worldpop, "worldpop", "grid_alignment", "native"),
        (formats, "output_formats", "vector", "GPKG"),
        (formats, "output_formats", "raster", "GTiff"),
    ):
        if _text(section, key, location) != expected:
            raise ConfigurationError(f"{location}.{key} must be {expected}")
