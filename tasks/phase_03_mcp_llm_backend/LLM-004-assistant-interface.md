
# LLM-004 — Public Assistant Interface

## Task information

- Task ID: LLM-004
- Phase: Phase 03 — MCP and LLM Backend
- Owner: Lana
- Branch: `task/LLM-004-assistant-interface`
- Status: Implementation and testing completed; pending PR review
- Dependencies: LLM-001, LLM-002, LLM-003

## Objective

Provide a stable asynchronous assistant interface for backend API
integration, including typed request and response contracts,
conversation session management, structured error handling,
and session isolation.

## Completed work

- Implemented Pydantic request and response schemas.
- Added strict input validation and input length limits.
- Implemented conversation session management.
- Added unique UUID4 session identifiers.
- Implemented bounded conversation history.
- Added session creation, retrieval, reset, and deletion.
- Implemented the public asynchronous AssistantService.
- Integrated the existing LLM orchestrator with session management.
- Added structured Arabic and English error responses.
- Added initialization and configuration error handling.
- Implemented per-session asynchronous locking.
- Hardened unexpected execution and response-construction errors.
- Fixed session deletion and reset concurrency edge cases.
- Added public package exports.
- Completed live end-to-end evaluation.
- Completed automated testing and full project regression.
- Updated LLM technical documentation.

## Implementation files

- `src/rubbleloop/llm/assistant_schemas.py`
- `src/rubbleloop/llm/session_manager.py`
- `src/rubbleloop/llm/assistant_service.py`
- `src/rubbleloop/llm/__init__.py`

## Test files

- `tests/test_llm_assistant_schemas.py`
- `tests/test_llm_session_manager.py`
- `tests/test_llm_assistant_service.py`
- `tests/test_llm_assistant_concurrency.py`

## Public integration contract

The backend imports `AssistantService` and `AssistantRequest`
from `rubbleloop.llm`.

The service exposes:

- `ask(request)`
- `reset_session(session_id)`
- `delete_session(session_id)`
- `is_ready`

The assistant service manages provider initialization,
orchestration, MCP tool execution, conversation history,
and structured responses.

REST endpoint implementation and frontend integration remain
outside the scope of this task.

## Live evaluation

| Scenario | Result |
|---|---|
| Arabic debris quantity question for Jabalia | PASS |
| Contextual population follow-up | PASS |
| Independent conversation | PASS |
| Ambiguous Gaza location | PASS |
| Gaza city clarification follow-up | PASS |
| Unknown geographic location | PASS |
| Unknown session identifier | PASS |
| Session reset | PASS |
| Session deletion | PASS |

Total: 9/9 scenarios passed.

The evaluation exercised the configured Gemini provider,
MCP server, spatial analysis functions, and processed datasets.

## Automated testing

| Test module | Passed |
|---|---:|
| Assistant schemas | 87 |
| Session manager | 62 |
| Assistant service | 62 |
| Concurrency and isolation | 16 |
| Total | 227 |

Combined test results:

- 227 passed.
- Duration: 3.16 seconds.
- Exit code: 0.

Additional smoke verification:

- 50 smoke checks passed.

## Full regression

Results:

- 1260 passed.
- 1 skipped.
- 2 deselected.
- Duration: 87.28 seconds.
- Exit code: 0.

The two deselected tests require Windows symlink permissions
that were unavailable in the local development environment.

No regressions were detected in the executed test suite.

## Verification commands

Combined LLM-004 tests:

```powershell
python -m pytest tests/test_llm_assistant_schemas.py tests/test_llm_session_manager.py tests/test_llm_assistant_service.py tests/test_llm_assistant_concurrency.py -q --tb=short
```

Full project regression:

```powershell
$testTemp = Join-Path $env:TEMP ("rubbleloop-tests-" + [guid]::NewGuid().ToString())

python -m pytest -q --basetemp="$testTemp" --tb=short -k "not test_symlink_cannot_escape_repository and not test_configuration_file_cannot_escape_repository"
```

## Design decisions

- Use a typed asynchronous public service instead of exposing
  internal orchestration directly to the REST API.
- Initialize one assistant service per application process.
- Store conversation sessions in memory for the current
  project scope.
- Limit active sessions to 100 by default.
- Retain a maximum of 10 turns per session by default.
- Serialize requests within the same conversation session.
- Allow independent sessions to execute concurrently.
- Return structured errors without exposing internal exception
  details.
- Keep raw MCP results and internal conversation context
  outside the public response schema.
- Use existing dependencies without introducing additional
  testing or session-storage packages.

## Known limitations

- Sessions are not persistent across application restarts.
- Multi-worker session synchronization is not implemented.
- Automatic session expiration and eviction are not implemented.
- Session ownership and authentication are backend responsibilities.
- Conversation history is bounded by turn count rather than
  total memory consumption.
- Conversation history changes are not automatically rolled
  back after a response-construction failure.
- Structural response validation does not guarantee factual
  correctness of every generated statement.
- Non-spatial questions may produce unnecessary evidence warnings.
- Concurrent live provider execution and production load
  capacity have not been established.
- Cancellation does not guarantee termination of underlying
  provider network operations.
- Initialization failures require service recreation.
- Provider availability and quotas remain external dependencies.

## Deliverables

- Typed assistant request and response contracts.
- Functional public assistant service.
- Conversation session manager.
- Structured error handling.
- Session concurrency and isolation support.
- Automated test suite.
- Updated technical documentation.
- Backend integration handover.

## Documentation

- [LLM Technical Documentation](../../documentation/llm_documentation.md)

## Remaining integration work

- Complete the backend integration handover.
- Submit and review the pull request.
- Integrate the assistant service into the backend REST API.
- Complete application-level end-to-end testing.

## Pull request

Pending submission.
