# Important decisions

## Agreed

- Start development in one shared, clean Git repository. Preserve the legacy QGIS workspace separately, including its raw datasets, project files, and reference outputs. Git tracks code, documentation, and directory markers for local data paths.
- Run production spatial processing in Python and store spatial data in GeoPackage and GeoTIFF files.
- Preserve original raw files and use QGIS outputs as validation references.
- Manage Python environments with venv and pip.
- Record DE-001 through DE-003 as historical work performed before Git initialization. The historical exception allows documentation on the foundation branch without retrospective branches or pull requests.
- Start every new implementation task from current `main` on a separate task branch and open a dedicated pull request for review before merging.
- Let component owners organize their implementations. Track decisions and tasks in Markdown.

## Open

- Verify team Python installations and compatible dependency versions in DE-005.
- Obtain approval for a separate data copy and record SHA-256 checksums for its sources and copies.
- Verify dataset schemas and preprocessing methods in subsequent data engineering tasks.

See the [task workflow](../tasks/README.md) and [architecture](architecture.md).
