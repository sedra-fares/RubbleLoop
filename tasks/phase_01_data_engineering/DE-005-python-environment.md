# DE-005 — Python Environment Setup

- Author: Sidra
- Phase: Data Engineering
- Branch: `task/DE-005-python-environment`
- Start date: 2026-11-29
- Status: Complete. PR #2 merged into `main` on 2026-11-29 (merge commit `697a0f0`).
- Pull request: [DE-005 — Python Environment Setup (#2)](https://github.com/sedra-fares/RubbleLoop/pull/2)

## Objective and motivation

Provide a reproducible starting point for the team and verify the local Python environment with small synthetic vector and raster tests.

## Inputs and dependencies

GitHub confirmed that [DE-004 PR #1](https://github.com/sedra-fares/RubbleLoop/pull/1) merged into `main` at `1e209cc91a9ab28b1c47095d8ceb574b442b3629`. The checkout was clean. Fetched `origin`, switched to `main`, ran `git pull --ff-only origin main`, confirmed the foundation and historical records, and created the DE-005 branch from the updated `main`.

The local machine ran macOS 26.6.2 (25G83), Darwin arm64. The interpreter reported CPython 3.12.13 at `/opt/homebrew/opt/python@3.12/bin/python3.12`, reached through `/opt/homebrew/bin/python3.12`. Both `venv` and `ensurepip` were available.

## Approach and implementation

The checkout had no existing `.venv` at the start of DE-005. Created it and used its Python for the initial installations.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
command -v python pip
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e .
python -m pip check
```

Python and pip resolved to `.venv/bin/python` and `.venv/bin/pip`. The pip upgrade installed version 26.3. Git ignored `.venv/`. The workspace setting points VS Code to `${workspaceFolder}/.venv`. A prior editor interpreter selection may still need to be changed using **Python: Select Interpreter**.

## Decisions and reasons

Pin the 12 direct dependencies in `requirements.txt` to the tested versions read from the working virtual environment with `importlib.metadata.version`. Pip resolves transitive versions at installation time and the full transitive set remains unlocked. With the team on Python 3.12, start from a fresh venv and run the documented install, `pip check`, and smoke tests.

For an exact repeat of a validated environment, capture its resolved third-party packages with `python -m pip freeze --exclude-editable` in a separate file labelled with the OS, architecture, and Python version. Use it as a constraints file with `python -m pip install -r requirements.txt -c <constraints-file>`, then install RubbleLoop in editable mode. A freeze mixes direct and transitive packages and can include platform-specific dependencies or versions without wheels on other targets. Generate and test a separate snapshot on each platform that needs one. The repository currently uses direct pins. A platform-specific snapshot remains an option if the team needs to repeat a particular resolution.

## Results and output files

The table records the pinned direct-dependency versions. Runtime GDAL, GEOS, and PROJ versions are reported per wheel where available. Editable RubbleLoop version is `0.1.0`.

| Direct dependency | Installed version |
| --- | --- |
| geopandas | 1.2.0 |
| shapely | 2.2.0 |
| pyogrio | 0.13.0 |
| pyproj | 3.8.0 |
| rasterio | 1.5.2 |
| pandas | 3.1.1 |
| numpy | 2.5.5 |
| mcp | 2.3.0 |
| fastapi | 0.165.0 |
| streamlit | 1.67.0 |
| folium | 1.0.0 |
| pytest | 9.2.0 |

| Runtime | Reported version |
| --- | --- |
| GDAL via Pyogrio | 3.12.4 |
| GDAL via Rasterio | 3.12.2 |
| GEOS via Shapely and Pyogrio | 3.14.1 |
| PROJ via PyProj and Rasterio | 9.8.1 |

## Validation and testing

- `python -m pytest -v` passed all 17 tests. These included the editable package import, all 12 dependency imports, a GeoDataFrame and geometry buffer, coordinate transformation, and two temporary file round-trips.
- The tests ran with a minimal PATH and without `PYTHONPATH`, GIS data paths, or dynamic library path overrides. The installed wheels supplied the runtime libraries used by the checks.
- `python -m pip check` reported `No broken requirements found.`
- `python -m pip list --editable` listed RubbleLoop 0.1.0 at the checkout. The interpreter in isolated mode imported it from outside the checkout, and installed metadata confirmed the editable flag.
- Repeated the installation in a fresh virtual environment outside the repository using CPython 3.12.13 and pip 26.3. Ran `python -m pip install -r requirements.txt` and `python -m pip install -e .`, verified all 12 pins and the editable installation, and ran the full smoke suite. All 17 tests passed in 38.53 seconds. `python -m pip check` reported `No broken requirements found`.
- Reviewed the spatial assertions for expected geometry and coordinates, plus driver, data, CRS, and relevant metadata on round-trip. Test files stayed in the temporary test directory. Removed the temporary verification environment and its test outputs. The working `.venv` remained in place and passed a final `pip check`.
- Reviewed eight intended paths and checked whitespace, relative Markdown links, and Git ignore rules.

## Challenges, limitations and unresolved issues

Validation covered macOS arm64 with CPython 3.12.13. Windows, Linux, and other Python versions remain unverified. Pip disabled its user cache because it was unwritable in the execution environment. The installs completed successfully. The smoke tests establish environment readiness with temporary synthetic inputs. Dataset-specific validation, production preprocessing, and the team-wide environment check are future work.

## Files created or modified

- Added `tests/test_environment.py` and a portable VS Code workspace default in `.vscode/settings.json`.
- Updated the [setup guide](../../documentation/setup.md), [technology stack](../../documentation/technology_stack.md), task index, and [DE-004 merge record](DE-004-project-foundation.md).
- Pinned the 12 direct dependencies in `requirements.txt` and added this version record.

## Next steps and references

See [DE-006](DE-006-data-configuration.md) for the configuration loader and its PyYAML dependency. See [setup](../../documentation/setup.md) for teammate installation instructions.
