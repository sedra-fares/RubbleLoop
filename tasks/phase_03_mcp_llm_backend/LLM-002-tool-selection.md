
# LLM-002 — Natural Language Understanding and Tool Selection

## Task Information

- Task ID: LLM-002
- Phase: Phase 03 — MCP and LLM Backend
- Assigned to: Lana
- Branch: task/LLM-002-tool-selection
- Status: Implementation completed; pending PR review
- Dependency: LLM-001

## Objective

Enable the RubbleLoop assistant to interpret natural-language
questions, discover available MCP tools, select appropriate
spatial analyses, validate arguments, and execute multi-step
analytical workflows.

## Completed Work

- Extended the LLM provider data structures.
- Implemented dynamic MCP tool registration.
- Implemented Gemini function declaration conversion.
- Added JSON Schema argument validation.
- Implemented native Gemini function calling.
- Implemented automatic multi-step orchestration.
- Added Arabic and English geographic scope detection.
- Added geographic ambiguity safeguards.
- Added tool execution limits.
- Preserved structured execution traces.
- Conducted live bilingual evaluation.
- Added automated unit and orchestration tests.
- Updated LLM documentation.

## Modified Files

- requirements.txt
- src/rubbleloop/llm/provider.py
- src/rubbleloop/llm/gemini_provider.py
- documentation/llm_documentation.md

## New Implementation Files

- src/rubbleloop/llm/tool_registry.py
- src/rubbleloop/llm/gemini_tools.py
- src/rubbleloop/llm/tool_validation.py
- src/rubbleloop/llm/geographic_guard.py
- src/rubbleloop/llm/orchestrator.py

## New Test Files

- tests/test_llm_tool_registry.py
- tests/test_llm_gemini_tools.py
- tests/test_llm_tool_validation.py
- tests/test_llm_geographic_guard.py
- tests/test_llm_gemini_function_calling.py
- tests/test_llm_orchestrator.py

## Testing Results

| Test suite | Passed |
|---|---:|
| Tool registry | 23 |
| Gemini schema conversion | 13 |
| Tool argument validation | 46 |
| Geographic guard | 41 |
| Native function calling | 19 |
| Orchestrator | 37 |
| Total new tests | 179 |

Full project regression:

752 passed, 1 skipped, 2 deselected in 66.09 seconds.

Exit code: 0.

Dependency verification: No broken requirements found.

Tracked-file whitespace verification: Passed.

## Live Evaluation

Seven Arabic and English questions were evaluated using
the Gemini provider and actual MCP tools.

The evaluated scenarios included:

- Debris quantity in Jabalia.
- Localities with the highest debris quantities.
- Building damage distribution.
- Population near debris.
- Residential priority ranking.
- Critical facilities near debris clusters.
- Geographic ambiguity involving Gaza.

Appropriate tool selection was observed in all seven
evaluated scenarios.

Response presentation and grounding limitations remain
documented for subsequent development.

## Known Limitations

- No persistent conversation context.
- Incomplete enforcement of geographic resolution.
- No independent geographic-code provenance validation.
- Limited multi-location comparison handling.
- No independent final-answer verification.
- No dedicated tool-result context reduction.
- Additional user-facing error handling required.

The Windows environment also contains a non-blocking
warning about an incompletely removed pip distribution.

## Deliverables

- Dynamic MCP tool registry.
- Native Gemini function-calling integration.
- Validated tool execution.
- Multi-step orchestration.
- Initial geographic safeguards.
- Automated tests.
- Updated technical documentation.

## Pull Request

Pending creation.

## Next Task

LLM-003 — Grounded Responses and Conversation Context.
