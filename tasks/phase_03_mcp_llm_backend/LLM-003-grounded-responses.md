
# LLM-003 — Grounded Responses and Conversation Context

## Task Information

- Task ID: LLM-003
- Phase: MCP, LLM and Backend
- Assigned to: Lana
- Branch: `task/LLM-003-grounded-responses`
- Status: Implemented and tested; pending PR review
- Dependency: LLM-002

## Objective

Improve the reliability of the RubbleLoop assistant through
grounded responses, multi-turn conversation support, geographic
provenance, result reduction, response validation, and safe
error handling.

## Completed Work

- [x] Implement bounded conversation context.
- [x] Integrate conversation history into the orchestrator.
- [x] Implement geographic identifier provenance.
- [x] Prevent execution using unverified geographic identifiers.
- [x] Implement MCP result reduction.
- [x] Preserve original MCP execution results.
- [x] Implement historical evidence extraction.
- [x] Support follow-up questions and comparisons.
- [x] Implement structural response validation.
- [x] Implement bilingual error handling.
- [x] Implement safe assistant execution.
- [x] Implement deterministic priority scope enforcement.
- [x] Conduct live Arabic and English evaluation.
- [x] Implement automated module tests.
- [x] Implement orchestrator integration tests.
- [x] Run full project regression.
- [x] Update LLM documentation.
- [ ] Submit pull request.
- [ ] Complete review and merge.

## Files Created

### Implementation

- `src/rubbleloop/llm/conversation.py`
- `src/rubbleloop/llm/geographic_provenance.py`
- `src/rubbleloop/llm/result_reduction.py`
- `src/rubbleloop/llm/historical_evidence.py`
- `src/rubbleloop/llm/response_validation.py`
- `src/rubbleloop/llm/error_handling.py`
- `src/rubbleloop/llm/safe_execution.py`
- `src/rubbleloop/llm/priority_guard.py`

### Tests

- `tests/test_llm_conversation.py`
- `tests/test_llm_geographic_provenance.py`
- `tests/test_llm_result_reduction.py`
- `tests/test_llm_historical_evidence.py`
- `tests/test_llm_response_validation.py`
- `tests/test_llm_error_handling.py`
- `tests/test_llm_safe_execution.py`
- `tests/test_llm_priority_guard.py`

## Files Updated

- `src/rubbleloop/llm/orchestrator.py`
- `tests/test_llm_orchestrator.py`
- `documentation/llm_documentation.md`

## Implementation Decisions

- Conversation history retains up to 10 turns by default.
- Historical evidence is extracted from the latest five turns.
- Geographic identifiers must be verified through MCP resolution.
- Reduced tool results are sent to the language model while
  original results remain available in the execution trace.
- Top-level result collections are limited to 20 records
  by default when preparing language-model evidence.
- Previous generated answers are not independent evidence.
- Explicit locality and residential priority requests use
  different analysis tools.
- Structured errors support Arabic and English.
- Retryability is reported without automatic retries.
- Response validation is structural and evidence-based,
  not independent claim-level factual verification.

## Live Evaluation

Live evaluation included Arabic and English questions covering:

- Debris quantities by locality.
- Geographic ambiguity.
- Population follow-up questions.
- Historical evidence reuse.
- Comparisons between localities.
- Residential debris exposure.
- Population near debris.
- Critical facilities near debris clusters.
- Locality and residential priority rankings.
- Unknown locations.
- General conversation.

Incorrect priority tool selection was identified and corrected
through deterministic priority scope enforcement.

Three initial requests returned internal errors. Subsequent
individual retries succeeded, but the original causes remain
unconfirmed.

## Automated Testing

| Test group | New passing tests |
|---|---:|
| Conversation context | 21 |
| Geographic provenance | 43 |
| Result reduction | 26 |
| Historical evidence | 27 |
| Response validation | 31 |
| Error handling | 52 |
| Safe execution | 32 |
| Priority guard | 40 |
| Orchestrator integration | 9 |
| Total | 281 |

The complete orchestrator test suite passed 46 tests,
including 37 existing tests.

### Regression Bug Fixed

The priority guard initially failed to recognize Arabic scope
expressions with an attached conjunction waw.

The issue was identified by an automated mixed-scope test
and corrected in the locality and residential patterns.

All 40 priority guard tests subsequently passed.

## Full Project Regression

Command executed in PowerShell:

```powershell
$testTemp = Join-Path $env:TEMP ("rubbleloop-tests-" + [guid]::NewGuid().ToString())

python -m pytest -q --basetemp="$testTemp" --tb=short -k "not test_symlink_cannot_escape_repository and not test_configuration_file_cannot_escape_repository"
```

Results:

```text
1033 passed, 1 skipped, 2 deselected in 66.87s
```

The two deselected tests are existing Windows
symlink-related exclusions.

No regression failures were reported.

## Known Limitations

- No independent claim-level factual verification.
- Historical evidence is not automatically refreshed.
- Reduced payloads may omit individual records or attributes.
- Nested collections are not strictly size-bounded.
- No strict language-model token budget.
- Limited natural-language coverage of deterministic guards.
- Recovered tool errors may still produce validation warnings.
- Nested exception groups are not comprehensively classified.
- Provider initialization errors are outside safe execution.
- No automatic retries or request-level timeout enforcement
  in the safe execution wrapper.
- Initial transient live evaluation errors remain unexplained.

## Deliverables

- Multi-turn assistant conversation support.
- Geographic provenance enforcement.
- Reduced and historical MCP evidence handling.
- Structural response validation metadata.
- Bilingual structured error responses.
- Deterministic priority scope enforcement.
- Automated module and integration tests.
- Updated LLM documentation.

## Next Task

LLM-004 — API-ready assistant interface.

The next task will expose a stable assistant interface for
backend API integration and complete the final LLM handover.

## Pull Request

Pending.
