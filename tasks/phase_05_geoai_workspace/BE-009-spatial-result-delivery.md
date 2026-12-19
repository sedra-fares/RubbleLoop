# BE-009 — Spatial Result Delivery

## Status

Implemented and locally regression-tested; team review and final system integration pending.

## Scope

Expose POST /workspace/features using registered raw source IDs and existing derived geometry producers. Use existing /areas/geometry for exact area boundaries. Explicit parameters are required for parameter-dependent derived outputs. Unsupported result types remain visible as unsupported references rather than incorrectly mapped features.

## Validation

Run the corresponding backend workspace tests and record actual results before merging.

## Pull request

[#72](https://github.com/sedra-fares/RubbleLoop/pull/72)
