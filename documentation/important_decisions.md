# Important decisions

## Agreed

- Start development in one shared, clean Git repository. Preserve the legacy QGIS workspace separately, including its raw datasets, project files, and reference outputs. Git tracks code, documentation, and directory markers for local data paths.
- Run production spatial processing in Python and store spatial data in GeoPackage and GeoTIFF files.
- Preserve original raw files and use QGIS outputs as validation references.
- Manage Python environments with venv and pip.
- Record DE-001 through DE-003 as historical work performed before Git initialization. The historical exception allows documentation on the foundation branch without retrospective branches or pull requests.
- Start every new implementation task from current `main` on a separate task branch and open a dedicated pull request for review before merging.
- Let component owners organize their implementations. Track decisions and tasks in Markdown.

## Completed verification

- DE-005 verified the Python environment on macOS arm64. DE-019 added successful Ubuntu CI for Python 3.12 and verified isolated reproduction on macOS.
- DE-007 recorded SHA-256 checksums for the approved data copies. DE-018 checked the manifest and validated the completed snapshot. [Quality assurance](quality_assurance.md)

## Open

- DE-016 comprehensive building classification remains deferred because OSM building tags are insufficient. [Follow-up decision](../tasks/phase_01_data_engineering/DE-014-residential-areas.md#follow-up-decision)
- Verify redistribution conditions for the retained UNEP and UNOSAT assets before external distribution. [Source and licence evidence](data_sources.md#source-links-and-reuse)

See the [task workflow](../tasks/README.md) and [architecture](architecture.md).
