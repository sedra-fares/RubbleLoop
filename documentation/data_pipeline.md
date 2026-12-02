# Data pipeline

For backend and analysis work, open the approved local GeoPackage and GeoTIFF in `data/processed/`. Use the [data dictionary](data_dictionary.md) for names, fields and keys. To regenerate the package, start from the six [configured source datasets](../config/datasets.yaml) under `data/raw/`. Preflight validates the configuration and checks file and layer availability, the raster band and metadata, the DE-007 checksum manifest, required QGIS reference files and safe output paths. QGIS reference files support regression checks. A QGIS installation is unnecessary.

## Run the pipeline

From the repository root with the [Python environment](setup.md) active:

```sh
python -m rubbleloop.preprocessing.pipeline .
```

The pipeline selects the Gaza boundary with `adm1_pcode = 'PS02'`. It then clips OSM roads and footprints, filters and clips the UNOSAT assessments, clips UNEP cells, masks WorldPop, and prepares residential land use and facility representations. It preserves original unknown values, the full estimates of partially clipped UNEP cells, and the WorldPop native grid with pixel-centre inclusion. The [preprocessing configuration](../config/preprocessing.yaml) records the adopted rules.

DE-017 measures clipped and excluded road lengths and compares three debris boundary methods. These diagnostics leave the processing rules in effect. DE-018 checks the rebuilt spatial package, sources and regression results. A failed stage stops downstream processing and exits nonzero. Integrated warnings remain visible in the report and allow completion. See [quality assurance](quality_assurance.md).

## Inspect and compare runs

Each run prints its workspace under `data/outputs/pipeline/run-*/`. It holds a separate copy of the inputs and reference files and leaves the approved outputs in place. The review workflow used about 916 MiB per workspace.

| Inside the run workspace | Contents |
| --- | --- |
| `pipeline.log`, `pipeline-summary.json` | Status, elapsed time, outputs and stage errors |
| `data/processed/` | Rebuilt GeoPackage and GeoTIFF |
| `data/metadata/de015-facility-matches.json` | Unresolved facility representation candidates |
| `data/metadata/de017-road-lengths.json`, `data/metadata/de017-debris-sensitivity.json` | Methodology diagnostics |
| `data/metadata/de018-integrated-validation.json`, `data/metadata/de018-integrated-validation.md` | Full QA results |
| `data/outputs/validation/` | Optional figures |

Use `python -m rubbleloop.preprocessing.pipeline . --compare-approved` to compare the rebuilt spatial contents with the approved originals. The comparison checks attributes and geometries by source key and compares WorldPop on its native grid. It also checks earlier DE-017 reports when present. To render figures, pass the printed workspace path to `python scripts/plot_de018.py` as its positional argument.

## Clean up old workspaces

In `data/outputs/pipeline/`, identify the exact `run-*` directory by its log and summary. Confirm the run has finished or failed and that nobody needs its reports, plots or staged outputs. Then remove that single directory with a file manager or a command using its exact path. Keep the canonical `data/raw/`, `data/reference/`, `data/processed/` and the DE-007 manifest in `data/metadata/`. Avoid wildcard deletion and `git clean -fdx`, which can delete ignored datasets and environments. If a stage fails, keep the workspace until the cause is understood, then rerun into a fresh directory.
