# DE-004 — Project Foundation

- Author: Sidra
- Phase: Data Engineering
- Branch: `task/DE-004-project-foundation`
- Start date: 2026-11-29
- Implementation and validation completed: 2026-11-29
- Status: Implementation and validation complete. Pull request review and merge pending.
- Pull request: [DE-004 — Project Foundation (#1)](https://github.com/sedra-fares/RubbleLoop/pull/1), targeting `main`

## Objective and motivation

Prepare a shared repository for spatial decision support in Gaza and establish a task-branch workflow for the team.

## Inputs and dependencies

The GitHub repository was public, configured for `main`, and had no refs before bootstrapping. The legacy QGIS exploration project provides local source data and reference outputs. Python 3.12.13 was available for foundation checks.

## Approach and implementation

Cloned the existing repository into a new `RubbleLoop` folder alongside the legacy project and opened the checkout in Visual Studio Code. Created the approved README-only bootstrap commit (`25afd60`) and pushed it with `git push --set-upstream origin main`.

Ran `git fetch origin main` and `git switch -c task/DE-004-project-foundation origin/main`. Verified the active branch before creating foundation files.

## Decisions and reasons

Keep original data and QGIS project files in the exploration folder until a separate data-copy operation is approved. Use directory markers for local data paths. Follow the shared [task workflow](../README.md) and the [project decisions](../../documentation/important_decisions.md).

## Results and output files

Added the directory scaffold, editable-install configuration, dependency list, local environment template, and initial documentation. The data destinations contain only Git directory markers. Added [historical records](../README.md#phase-01--data-engineering) for DE-001 through DE-003 and documented the separate branch and pull request workflow for new tasks.

## Validation and testing

- Verified the clone root, remote URL, and active task branch. The final `git fetch origin` confirmed that `origin/main` still pointed to the expected bootstrap commit `25afd60`.
- During initial foundation setup, compared before-and-after SHA-256 file manifests and directory paths for the legacy project. All 170 entries matched, including the raw data, QGIS project, and existing reference files.
- Used `git check-ignore --no-index` to verify 156 legacy file paths mapped to repository-relative locations, 10 representative dataset and output paths, and 11 credential paths were ignored. Verified 25 intended paths remained trackable, including directory markers, the environment template, and small GeoJSON fixtures.
- Parsed `pyproject.toml` with Python 3.12 and imported `rubbleloop` from `src/`. Confirmed the 11 dependency names matched the documented stack and the environment template contained comments only. Editable installation and dependency compatibility checks belong to DE-005.
- Checked relative file links across all 12 Markdown files. Reviewed the 39 staged paths and ran `git diff --cached --check` successfully. The index contained only directory markers under `data/`, `logs/`, and `config/`. No tracked paths matched the ignore rules, and the staged-additions scan found no common credential signatures.

## Historical documentation follow-up

Expanded DE-001 through DE-003 using the planning debrief, inventory details retained in the request, official source references, and read-only inspection of the legacy files. Added [data sources](../../documentation/data_sources.md) and [limitations](../../documentation/limitations.md). The [reference record](DE-003-qgis-reference-preprocessing.md) preserves the reported OSM building count and the conflicting local count, and separates historical QGIS validation from outstanding checks and future Python verification.

## Challenges, limitations and unresolved issues

The legacy QGIS project references filenames and relative paths in the exploration folder. One GeoPackage filename contains a literal newline, and the WorldPop GeoTIFF has a sidecar. A future copy should preserve original names and include the referenced outputs and sidecar. The [project structure](../../documentation/project_structure.md#pending-files) lists the deferred configuration and documentation files.

## Files created or modified

- Updated the bootstrap `README.md`.
- Added `.gitignore`, `.env.example`, `pyproject.toml`, `requirements.txt`, and `src/rubbleloop/__init__.py`.
- Added six foundation guides in `documentation/`, the task workflow, DE-001 through DE-003 historical records, this record, and directory markers listed in the [project structure](../../documentation/project_structure.md).

## Next steps and references

Review the GitHub pull request. Record the review outcome and merge after approval. See the [setup guide](../../documentation/setup.md) for the upcoming DE-005 task.
