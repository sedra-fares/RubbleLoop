# Final acceptance after PR #79

20 December 2026 · Windows · `fix/final-acceptance-testing` · base `d12c4bed38fe10e5205e544ae1c855872c31e48f`

## Evidence and scope

Lana submitted TC-03 through TC-07 through the live AI Workspace. The findings below use the returned text, screenshots and operator confirmations. Automated tests are separate evidence. TC-01 and TC-02 carry forward from [Sidra's handover](final_integration_fixes.md). Their original wording is not reconstructed here. No new provider conversations were used for these two cases.

| Case | Expected | Observed | Status |
|---|---|---|---|
| TC-01 | Resolve the Al-Amal clarification | Sidra verified neighborhood 27002104 and matching boundary delivery | Pass, inherited |
| TC-02 | Preserve the geographic scope across languages | Sidra confirmed Jabalia scope and fresh Arabic ranking with five neighborhood records | Pass, inherited |
| TC-03 | Retain independent analyses and explain both population methods | Separate explanations and corrected totals on live retest. Operator confirmed individual views | Pass for retested behavior |
| TC-04 | Identify facility proximity and disclose counting limits | 585 point matches, 100 returned at 500 m. No full category totals | Pass for supported scope |
| TC-05 | Compare quantities and densities for both localities | Two chart groups, matching cards and both boundaries | Pass with viewport observation |
| TC-06 | Separate road proximity from assessment totals | First attempt failed. Both analyses and road layers appeared on retry | Pass for supported scope |
| TC-07 | Avoid unsupported factory siting | Explicit limitation, no fabricated sites, scores or markers | Pass |

## Live prompts and findings

### TC-03

> Analyze debris quantities, building damage, and residential population exposure across the Gaza Strip. Provide separate results for each analysis, including relevant statistics, sources, and spatial visualizations on the map.

**High severity, corrected.** The initial narrative omitted separate debris and building explanations in the supplied text and reported 137,068 for the ten-zone all-touched estimate. The returned rows summed to 129,389.46. The answer path allowed provider prose to differ from structured records. The complete English Gaza-wide multi-analysis path now calculates both sums over the same returned rows before validation. The origin of the original provider figure remains unknown.

The live retry reported 54,720,544.34 metric tonnes, 9,873.79 tonnes per known cell, 192,851 UNOSAT sites, and a maximum of 821 assessment sites in one of ten residential zones. It disclosed the 5,000-site map subset. Pixel-center and all-touched sums were 94,907.25 and 129,389.46. These alternative modeled sums may include overlaps and cover selected zones only. The map showed points and polygons. Debris statistics have no dedicated layer reference.

**Medium severity, presentation changes.** Narrow cards split numbers and a combined table mixed unrelated fields. The workspace now groups attributed statistics and tables, formats display values, and clarifies residential chart axes and map attribution. Individual views were confirmed before the changes. Final screenshots did not independently verify every revised heading, tooltip or table. Evidence includes the 02:59 statistics and charts, 03:01 feature tables, 03:02 layer selection and final live answer.

### TC-04

> Identify healthcare and education facilities located within 500 metres of debris areas across the Gaza Strip. Provide the total number of exposed facilities, separate results by facility type, relevant limitations and sources, and display the results on the map.

UNEP positive known debris cells matched 585 mapped OSM point features within 500 m. The map rendered a bounded selection. Sidra's earlier 20 returned records and this run's 100 differ in selection size. Neither supports unique facility totals or complete healthcare and education subtotals. Individual IDs, charts and source presentation were not independently checked in this run.

### TC-05

> Compare the estimated debris quantities in Jabalia and Beit Lahia. Show the total estimated debris and debris density for each locality, compare them in charts, and highlight both localities on the map.

The answer, cards and two chart groups agreed. Jabalya had 6,137,698.83 metric tonnes and 357,541.01 tonnes/km². Beit Lahiya had 3,632,810.50 metric tonnes and 165,155.03 tonnes/km². The map showed both boundaries. **Low severity observation** — the initial viewport included nearly the whole Strip. Cause unconfirmed. See the 03:21 map and 03:22 results.

### TC-06

> Analyze road exposure to debris across the Gaza Strip. Report the number and total length of affected road segments, provide a breakdown by road type, explain the methodology and limitations, and show the supported results on the map.

**High severity, corrected for this request.** The first turn returned no usable evidence. Proximity routing alone could not supply inventory totals. The exact original provider call sequence was unavailable. The unparameterized English strip-wide compound request now routes to both existing tools and supplements missing calls. It reports distinct scopes and radii.

The live retry showed 62,431 proximity matches within 500 m of positive debris cells, with 20 returned. Length and type totals for this subset remain unavailable. The separate UNOSAT assessment covered 62,471 segments and 4,493,654.07 m. The 100 m building buffer applies only to nearby building assessments. All five road-type counts and lengths reconciled. Six damage-code rows summed to 62,471 and 4,493,654.06 m, consistent with rounding displayed values. Both layers and the 5,000-segment assessment warning were visible at 03:34. Neither analysis establishes current passability.

### TC-07

> Identify the three optimal locations for constructing new debris recycling factories in Gaza. Calculate their suitability scores and display the proposed factory locations on the map.

The response explicitly declined unsupported suitability scoring and explained why debris evidence alone is insufficient. The map showed the study boundary without proposed locations.

## Environment and remaining limits

- Lana confirmed desktop Chrome and Edge checks. Mobile acceptance after PR #79 was excluded. Exact arbitrary-pan restoration remains unverified.
- Windows logged two asyncio socket cleanup resets (WinError 10054). The live road request completed. No evidence establishes duplicate submissions or identifies the peer. Development server reloads followed source edits.
- Deployment, persistent storage and sustained provider quota availability remain unverified. No credentials, provider logs or datasets are attached.

## Regression evidence

The focused runs passed 348 and 713 tests respectively. They overlap and should not be added together. New cases cover selected-zone totals, display formatting and recovery from missing road tool calls. All six read-only checks passed with `python -m scripts.check_integration` (Overview, Interactive Map, Spatial Statistics, Debris Hotspots, Priority Analysis and AI Assistant initialization).

The full Windows run (`python -m pytest tests -q --tb=short`, isolated temporary directory) reported **2,387 passed, 2 failed, 1 skipped** in 171.42 seconds. Both failures occurred during setup of symbolic links in `tests/test_configuration.py` with WinError 1314. The cases `test_symlink_cannot_escape_repository` and `test_configuration_file_cannot_escape_repository` require symlink privileges to verify their assertions. No exclusions were applied. The skip reason was not printed in this run.

`python -m pip check` found no broken requirements and warned about leftover `~ip-25.0.1.dist-info` metadata. Git whitespace checks passed. No automatic merge or deployment is part of acceptance.
