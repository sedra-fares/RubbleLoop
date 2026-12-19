# BE-010 — Overview Statistics

## Status

Implemented and locally regression-tested; team review and final system integration pending.

## Scope

Add GET /workspace/overview with compact metrics from current configured datasets. Reuse existing debris, building and population analyses and read vector metadata for counts. Each section explicitly reports availability; facility representations must not be summed as unique facilities.

## Validation

Run the corresponding backend workspace tests and record actual results before merging.

## Pull request

[#72](https://github.com/sedra-fares/RubbleLoop/pull/72)
