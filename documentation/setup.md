# Setup

Use Python 3.12 for the team setup. DE-005 tested CPython 3.12.13 on macOS arm64. The package metadata permits Python 3.12 and newer. Windows, Linux, and other Python versions remain unverified.

Clone the shared repository and follow the [task workflow](../tasks/README.md) before editing.

```sh
git clone https://github.com/sedra-fares/RubbleLoop.git
cd RubbleLoop
```

## Create and activate the environment

On macOS or Linux, run from the repository root:

```sh
python3.12 --version
python3.12 -m venv .venv
source .venv/bin/activate
```

On Windows PowerShell with the Python launcher available:

```powershell
py -3.12 --version
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

The Windows Command Prompt activation command is `.venv\Scripts\activate.bat`. If the Python launcher is unavailable, use `python -m venv .venv` after confirming that `python --version` reports 3.12.

Verify that both the interpreter and pip resolve inside `.venv` before installing dependencies.

```sh
python -c "import sys; print(sys.executable)"
python -m pip --version
```

## Install and test

With the environment activated, run these commands from the repository root:

```sh
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e .
python -m pip check
python -m pytest -v
```

`requirements.txt` pins the direct dependencies. DE-005 verified its original 12 pins in two macOS arm64 environments with CPython 3.12.13. DE-006 added and locally verified PyYAML 6.0.4 for [data configuration](project_structure.md#data-configuration). DE-008 added Matplotlib 3.11.2 for local spatial validation PNGs. Pip resolves transitive dependencies during installation, so their versions can vary.

The editable installation makes changes under `src/rubbleloop/` available to the installed package. The tests use temporary synthetic vector and raster files and temporary copies of the configuration YAML. The tested environment uses pip wheels and the spatial libraries they supply. QGIS and PostGIS are unnecessary for these checks.

The VS Code workspace defaults to the repository-relative `.venv` directory. If the workspace already has a different interpreter selected, open **Python: Select Interpreter** from the Command Palette in VS Code with the Python extension enabled. Select the repository's `.venv` interpreter, at `.venv/bin/python` on macOS or Linux or `.venv\Scripts\python.exe` on Windows. Open a new terminal if the previous one was using another interpreter. Keep absolute interpreter paths local.

Run `deactivate` when finished.

## Troubleshooting

- If the interpreter is missing or is the wrong version, locate a Python 3.12 installation before creating the environment. Inspect any existing `.venv` with its own Python executable first.
- If PowerShell blocks activation, use Command Prompt activation or run the commands with `.venv\Scripts\python.exe -m …` directly.
- If pip tries to build a spatial dependency from source, check the Python version, CPU architecture, pip version, and whether the package provides a wheel for the platform. Record the failing package and version before changing dependencies.
- If importing `rubbleloop` fails, verify the active interpreter and rerun `python -m pip install -e .` from the repository root.
- If `pip check` reports incompatible dependencies, capture the conflict and try resolving it in a fresh local virtual environment before changing the shared requirements.

See the [DE-005 version record](../tasks/phase_01_data_engineering/DE-005-python-environment.md) for the tested dependency set and reproducibility approach.

Keep local environment values in `.env`. The `.env.example` template contains comments until component tasks define configuration keys. Place datasets in the [local data directories](project_structure.md) after the separate data-copy review.
