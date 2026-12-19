# BE-008 — Assistant Endpoint Extension

## Status

Implemented and locally regression-tested; team review and final system integration pending.

## Scope

Preserve the existing AssistantResponse fields and HTTP status mapping. Add workspace delivery instructions to POST /assistant/ask from validated evidence, keeping partial and multi-analysis groups separate. No new provider call, invented geography or changes to Lana’s service. The feature delivery route is implemented in BE-009.

## Validation

Run the corresponding backend workspace tests and record actual results before merging.

## Pull request

[#72](https://github.com/sedra-fares/RubbleLoop/pull/72)
