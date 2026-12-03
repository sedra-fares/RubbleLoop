# Data engineering handover

Aya and Lana can start from the approved Gaza snapshot. Data engineering registered six source datasets, produced nine vector layers and the WorldPop raster, and delivered automated preprocessing, integrated QA, synthetic GitHub Actions tests and a shared read-only Python interface. The QA baseline is **111 PASS, 7 WARNING, 0 FAIL**. All 150 source manifest entries matched and the isolated build reproduced the approved spatial contents. [Data dictionary](data_dictionary.md) · [QA summary](quality_assurance.md) · [Main CI run](https://github.com/sedra-fares/RubbleLoop/actions/runs/46984069063)

## Get started

From the repository root, use Python 3.12. The following commands set up the environment on macOS or Linux. If you already have a working `.venv`, activate it and run the install and check commands. Windows setup and platform notes are in the [setup guide](setup.md).

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e .
python -m pip check
python -m pytest -q
```

Place approved local copies at the configured paths:

| File | Contents |
| --- | --- |
| `data/processed/rubble_loop.gpkg` | Nine approved vector layers |
| `data/processed/worldpop_gaza_2025.tif` | WorldPop band 1 on the native masked grid |

From the repository root with the environment active:

```sh
python - <<'PY'
from rubbleloop.data_access.spatial import (
    get_population_info, get_vector_info, list_available_layers,
    load_vector_layer, read_population_window,
)

root = "."
bounds = (34.40, 31.48, 34.41, 31.49)  # west, south, east, north
print(list_available_layers(root))
print(get_vector_info(root, "osm_roads_gaza")["feature_count"])
roads = load_vector_layer(root, "osm_roads_gaza", bbox=bounds, columns=["fclass"])
print(len(roads), "selected road features")
print(get_population_info(root)["dtype"])
values, valid, transform = read_population_window(root, bounds)
print(values.shape, int(valid.sum()), "valid pixels")
PY
```

Vector bounding boxes use the layer's native horizontal CRS and select whole features. Use temporary XY copies in EPSG:32636 for metric measurements. Keep WorldPop on its native grid and use the returned validity mask to distinguish valid zeros from NoData. [Data access guide](data_access.md)

## Decisions for the next phase

| Owner | Decisions and inputs to carry forward |
| --- | --- |
| Aya · spatial analysis | Agree on reporting boundaries, indicators, units and denominators. Define how analyses represent unknowns and coverage gaps. Document overlap, sensitivity and any weighting assumptions before combining indicators. Verify additional inputs before using them, including lower-level reporting boundaries or independently verified facility and road conditions. |
| Lana · MCP/backend | Agree with Aya on the analysis functions and result schemas exposed to clients. Define request bounds and CRS validation, limits for large requests, and error handling. Carry units, source dates, provenance, missingness and warnings in responses. Use the shared readers for access and keep approved files read-only. |
| Aya and Lana | Agree on how results communicate coverage and uncertainty. Record the data snapshot and any additional evidence used in each analysis. |

**Limits to carry into analysis.** OSM building types are incomplete and DE-016 remains deferred. Mapped residential land use covers about 1.51% of Gaza and provides supplementary context. Facility points and polygons can describe the same site and cannot establish a unique facility count. Unclassified road damage and unknown UNEP estimates remain unknown. WorldPop contains modelled estimates, and source dates differ, including July 2025 damage assessments and the November 2026 OSM snapshot. Road passability, facility operation and accessibility require independent evidence. [Known warnings](quality_assurance.md#seven-known-warnings) · [Interpretation limits](limitations.md)

## Download the team snapshot

Open the [restricted RubbleLoop data folder](https://drive.google.com/drive/folders/1PMDuwg7aJ4etgiOJnfmUnGLoih6TJ-j4) with your authorized Google account. Keep the Drive folder and its contents restricted to the project team.

1. For analysis and backend work, download both files from `processed/` and put them in your repository's `data/processed/` directory with their original filenames. The two files are sufficient for the data loader example above.
2. Use `metadata/` for the DE-007 manifest, facility matching report, diagnostics and integrated QA reports. Copy these files into `data/metadata/` to follow the QA and pipeline commands.
3. For a full reproduction, download `raw/raw.zip` and `reference/reference.zip`. Extract both archives into your repository's `data/` directory so that they restore `data/raw/` and `data/reference/qgis/`. The reference archive preserves the literal newline in the historical UNEP filename. Use macOS or Linux for that extraction and reproduction.
4. Use `SHA256SUMS.txt` to verify the downloaded bytes. Keep the downloaded folder layout for the check. For just the two processed files, run the first command below from the download directory. For the complete download, run the second command. On Windows, compare `Get-FileHash -Algorithm SHA256` results with the corresponding entries in the file.

```sh
grep '  processed/' SHA256SUMS.txt | shasum -a 256 -c -
shasum -a 256 -c SHA256SUMS.txt
```

After placing the two processed files in the repository, run the [data loader example](#get-started) from the repository root. The supplied snapshot should report nine available vector layers, 55 roads for the example bounds and a 13 × 13 WorldPop window with 166 valid pixels.

## QA and reproduction

Read the existing reports at `data/metadata/de018-integrated-validation.md` and `data/metadata/de018-integrated-validation.json` when available. Checks against the approved package require the configured raw inputs, QGIS reference files and the DE-007 manifest. Reproduce only when needed, with those inputs in place:

```sh
python -m rubbleloop.preprocessing.pipeline . --compare-approved
```

Review `pipeline-summary.json`, `pipeline.log` and the QA reports in the printed run workspace. The rebuild stays separate from the approved files. [Pipeline guide and cleanup instructions](data_pipeline.md)

## Share approved files safely

Keep data and generated reports outside Git. Before transfer, confirm that the recipients, channel and files are authorized and that relevant terms cover the combined processed GeoPackage as well as any individual assets. Keep raw datasets and QGIS references local until their redistribution terms are verified. Use publisher links for sources until sharing is authorized. The source register records open UNEP and UNOSAT terms and attribution evidence. [Source and licence register](data_sources.md#source-links-and-reuse)

For an authorized handoff, share the two approved files through a team-approved private channel, with snapshot details, attribution and SHA-256 digests. Sender and recipient can run the same command from the repository root and compare the digests before use.

```sh
shasum -a 256 data/processed/rubble_loop.gpkg data/processed/worldpop_gaza_2025.tif
```
