# DE-023 — Supplementary Gaza Data Engineering and Access

- **Owner:** Lana
- **Date:** 2026-12-03
- **Branch:** `feature/supplementary-data-engineering`
- **Status:** Local preprocessing, output validation, and data-access smoke tests complete. Team handoff and branch review pending.
- **Pull request:** Not yet recorded.
- **Initial implementation commit:** `ec04852` — `Add staged supplementary preprocessing and validation tests`

## Goal

Extend the approved RubbleLoop spatial dataset with PCBS locality boundaries, historical population projections, and Gaza neighborhood boundaries. Provide read-only Python data access so the spatial-analysis and MCP/backend teams can use the processed outputs without rerunning preprocessing. Preserve the existing approved nine-layer GeoPackage and WorldPop raster.

## Sources and preparation

1. **PCBS localities (2017):** Extracted 33 Gaza localities across five governorates from the PCBS ArcGIS locality source. Standardized locality and governorate identifiers. Output: `data/outputs/supplementary/gaza_localities.gpkg` (`gaza_localities` layer).
2. **PCBS population projections (2017–2026):** Parsed five governorate CSV files, removed five governorate summary rows from the locality-level dataset, linked all 33 locality codes to the locality polygons using the last six digits of the source code, and reshaped ten yearly columns into 330 locality-year records. Output: `data/outputs/supplementary/pcbs_population_by_locality.csv`. **These are pre-2023 projections, not observed post-war population figures.**
3. **Gaza neighborhoods (January 2026 snapshot):** Exported and validated 193 polygon features. Output: `data/outputs/supplementary/gaza_neighborhoods.gpkg` (`gaza_neighborhoods` layer).
4. **Neighborhood–locality intersections:** Generated 245 positive-area spatial intersection records. Forty-five neighborhoods intersect multiple PCBS localities; thirteen have a dominant-locality area share below 95%. Output: `data/outputs/supplementary/neighborhood_locality_intersections.csv`. These are **spatial intersections, not official administrative assignments**.

Source registration: `config/supplementary_datasets.yaml`. The contributing team member confirmed permission to use, share, and redistribute neighborhood data for this project; the original publisher's terms have not been independently verified. Update `approval_status` to `approved` in the configuration if not already saved.

## Implementation

- `src/rubbleloop/preprocessing/pcbs_localities.py`
- `src/rubbleloop/preprocessing/pcbs_statistics.py`
- `src/rubbleloop/preprocessing/neighborhoods.py`
- `src/rubbleloop/data_access/supplementary.py`

The supplementary outputs are staged separately from the approved main pipeline. The read-only access functions are `load_localities`, `load_neighborhoods`, `load_pcbs_population`, and `load_neighborhood_locality_relationships`. The original shared interface in `src/rubbleloop/data_access/spatial.py` remains in place for the nine existing vector layers and WorldPop.

## Validation evidence

- Locality processing: **33 features**, matched to **33/33** population locality codes.
- Population processing: **5 source files**, **5 excluded governorate summary rows**, **330 locality-year records** covering **2017–2026**.
- Neighborhood processing: **193 features**, **245 intersection records**, **45 multi-locality neighborhoods**, **13 dominant locality shares below 95%**.
- Staged output tests: `python -m pytest tests/test_supplementary_outputs.py -v` — **4 passed**.
- Supplementary data-access tests: `python -m pytest tests/test_supplementary_data_access.py -v` — **10 passed**.
- Full local test suite: `python -m pytest -q` — **138 passed, 1 skipped**, no failures. The skipped historical UNEP filename test is incompatible with Windows filenames; it has **not** been validated on Linux in this work.
- Manual read-only smoke test: **33 localities**, **193 neighborhoods**, **33 population rows for 2026**, **245 relationships** loaded successfully.
- Local handoff directory contains the two existing approved outputs and four supplementary outputs; all **6/6 package SHA-256 hashes** passed the post-copy verification.

The full supplementary pipeline was **not** verified as repeatable from raw sources, and the project-wide source-manifest/integrated QA baseline was **not** extended to cover these new inputs.

## Handoff package

Local directory: `data/outputs/RubbleLoop-team-handoff/`

- `processed/rubble_loop.gpkg`
- `processed/worldpop_gaza_2025.tif`
- `supplementary/gaza_localities.gpkg`
- `supplementary/gaza_neighborhoods.gpkg`
- `supplementary/pcbs_population_by_locality.csv`
- `supplementary/neighborhood_locality_intersections.csv`
- `checksums.sha256`

The six dataset files were verified locally. The handoff README, ZIP archive, upload/share link, and Aya's independent receipt/verification must be recorded only after actually completed. Processed binaries and raw source files are not intended to be committed to Git.

## Remaining work / exit criteria

- [x] Acquire and preprocess the three supplementary source groups.
- [x] Produce and verify spatial locality–neighborhood intersection records.
- [x] Implement supplementary read-only data-access functions.
- [x] Pass supplementary tests and full local regression tests.
- [x] Copy six processed deliverables and verify package SHA-256 checksums locally.
- [ ] Confirm `approval_status: approved` is saved and committed.
- [ ] Add and commit `supplementary.py`, its tests, and this task record.
- [ ] Add DE-023 to `tasks/README.md`.
- [ ] Finish the package README and ZIP archive; publish a controlled team download link.
- [ ] Push branch, open/review/merge a pull request, and record its link here.
- [ ] Have Aya extract the snapshot, verify checksums on her machine, and run the loaders.
- [ ] Follow-up: implement repeatable supplementary pipeline runs and deeper source-level QA before declaring full data-engineering reproducibility.

## Usage notes for Aya and the MCP/backend team

- Place the main GeoPackage and WorldPop raster in `data/processed/`.
- Place all four supplementary files in `data/outputs/supplementary/`.
- Use `rubbleloop.data_access.spatial` for the existing approved layers and `rubbleloop.data_access.supplementary` for the new datasets.
- Do not interpret 2026 PCBS projections as observed population or assume a one-to-one neighborhood–locality relationship.
- Spatial aggregation across debris-cell boundaries requires an explicit allocation method; summing whole intersecting cells can overcount.
