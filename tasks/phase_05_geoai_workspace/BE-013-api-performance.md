# BE-013 — API Performance

## Status

Implemented and locally regression-tested; team review and final system integration pending.

## Scope

Bound feature pages to 500 geometries and explicit selections to 5,000 IDs. Scan only source identifier attributes before reading exact native FIDs for the requested page. Use separate geometry requests rather than duplicating IDs or geometry in every chat message. No cross-request cache is introduced; derived geometry producers can still recalculate and require future snapshot/result-handle integration for large repeated analyses.

## Validation

Run the corresponding backend workspace tests and record actual results before merging.

## Pull request

[#72](https://github.com/sedra-fares/RubbleLoop/pull/72)
