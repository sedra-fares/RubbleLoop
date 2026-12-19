# RubbleLoop LLM Documentation

> Historical task sections describe their original implementation milestones. For the current merged contracts and outstanding integration work, see the [frontend integration handover](geoai_frontend_handover.md) and the later MCP-008, MCP-009 and LLM-010 sections.

## 1. Overview

The RubbleLoop LLM layer provides the foundation for natural-language interaction with the spatial decision support system for debris management and reconstruction planning in Gaza.

The LLM layer communicates with Google Gemini for language generation and with the RubbleLoop MCP server for access to spatial and geographic analysis tools.

## 2. Architecture

The intended application workflow is:

Frontend → Backend API → LLM Assistant → MCP Server → Spatial Analysis → Processed Data

The LLM does not independently calculate spatial statistics. Spatial calculations are performed by the existing spatial analysis modules and accessed through MCP tools.

## 3. LLM Provider

- Provider: Google Gemini
- Default model: `gemini-3.1-flash-lite`
- Python SDK: `google-genai==3.9.0`
- Environment configuration: `python-dotenv==1.2.4`
- Generation temperature: 0.2

The model is configurable through environment variables. The provider-independent interface allows additional providers to be implemented in the future.

## 4. Package Structure

| Module | Responsibility |
|---|---|
| `llm/__init__.py` | Public package interface |
| `llm/config.py` | Configuration loading and validation |
| `llm/provider.py` | Abstract provider interface and standardized response |
| `llm/gemini_provider.py` | Gemini API integration |
| `llm/mcp_client.py` | MCP session management, tool discovery and execution |

All modules are located under `src/rubbleloop/llm/`.

## 5. Environment Configuration

Create a local `.env` file in the repository root with the following variables:

```dotenv
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_api_key
GEMINI_MODEL=gemini-3.1-flash-lite
```

API keys must not be committed to Git or included in documentation, logs or test fixtures.

Existing environment variables take precedence over values in `.env`. Configuration objects are immutable, and API keys are excluded from their string representation.

## 6. Provider Interface

The `LLMProvider` abstract class defines a common text-generation interface.

The `GeminiProvider` implementation supports:

- Configurable model selection.
- System instructions.
- Prompt validation.
- Text response generation.
- Empty response detection.
- Standardized `LLMResponse` objects.

## 7. MCP Client Integration

The `RubbleLoopMCPClient` communicates with the existing MCP server using the stdio transport and asynchronous sessions.

The client supports:

- MCP server initialization.
- Dynamic discovery of all 19 registered tools.
- Retrieval of tool descriptions and schemas.
- Tool execution with supplied arguments.
- Structured and JSON text response handling.
- Strict JSON compatibility validation.
- Tool execution error detection.
- Automatic session cleanup.

The default read timeout is 120 seconds.

## 8. Integration Verification

Live Gemini response generation was successfully verified.

MCP connectivity was verified through discovery of all 19 tools and successful execution of the health check.

A real spatial integration test manually chained `resolve_location` and `get_debris_by_area` to retrieve debris estimates for Jabalia.

| Field | Result |
|---|---|
| Location | Jabalya (جباليا) |
| Area type | Locality |
| Locality code | 24552790 |
| Estimated debris | 6,137,698.83 metric tonnes |
| Intersecting debris cells | 353 |
| Source | UNEP July 2025 |
| Method | Proportional spatial intersection |

Unknown debris quantities are excluded. Debris is assumed to be uniformly distributed within each cell.

## 9. Automated Testing

| Test file | Passed |
|---|---:|
| `test_llm_config.py` | 15 |
| `test_llm_provider.py` | 20 |
| `test_llm_mcp_client.py` | 28 |
| Total | 63 |

Automated Gemini tests use mocked responses and do not require API credentials or consume API quota.

Full project regression results:

- 573 passed.
- 1 skipped.
- 2 deselected.
- Execution time: 83.74 seconds.
- Exit code: 0.

The two deselected tests concern Windows symlink permissions. A unique pytest temporary directory was used to avoid the known Windows cleanup permission issue.

## 10. Current Limitations and Next Steps

LLM-001 establishes provider integration and MCP communication but does not yet implement a complete conversational assistant.

Remaining functionality includes:

- Natural-language question understanding.
- Automatic tool selection and execution.
- Geographic ambiguity handling.
- Schema-based tool argument validation.
- Multi-step tool orchestration.
- Grounded responses with sources and limitations.
- Conversation context management.
- User-friendly error handling.
- Backend API integration.
- Arabic and English end-to-end evaluation.

These capabilities will be implemented in LLM-002, LLM-003 and LLM-004.

Gemini Flash-Lite is the initial development model. Its suitability for the complete assistant remains subject to evaluation. Free-tier usage limits and external-provider data handling must also be considered.


## LLM-002 — Natural Language Understanding and Tool Orchestration

### Overview

LLM-002 extends the LLM provider integration with automatic
MCP tool discovery, native Gemini function calling, argument
validation, geographic resolution safeguards, and multi-step
tool execution.

The assistant supports Arabic and English natural-language
questions about debris, building damage, population exposure,
critical facilities, and reconstruction priorities.

### Implementation Components

| Module | Responsibility |
|---|---|
| provider.py | Provider response and tool-related data structures |
| gemini_provider.py | Native Gemini function calling |
| tool_registry.py | MCP tool discovery and registration |
| gemini_tools.py | Conversion of MCP schemas into Gemini function declarations |
| tool_validation.py | JSON Schema argument validation |
| geographic_guard.py | Geographic scope detection and ambiguity safeguards |
| orchestrator.py | Multi-step LLM and MCP execution workflow |

### Execution Workflow

1. Receive a natural-language question.
2. Establish an MCP server connection.
3. Discover available MCP tools and their input schemas.
4. Convert MCP schemas into Gemini function declarations.
5. Submit the question and available tools to Gemini.
6. Extract requested function calls.
7. Validate tool names and arguments.
8. Apply geographic resolution safeguards.
9. Execute validated tools through the MCP client.
10. Return structured tool results to Gemini.
11. Repeat when additional analysis is required.
12. Return the final answer and execution trace.

### Tool Discovery

The MCP server exposes 19 tools.

The assistant makes 18 analytical and geographic tools
available to Gemini. The health_check tool is reserved
for infrastructure verification.

Tool definitions are discovered dynamically from the MCP
server rather than maintained as a separate hardcoded list.

### Tool Argument Validation

The jsonschema library is used to validate LLM-generated
arguments against MCP input schemas.

Validation rejects:

- Unknown or unauthorized tools.
- Missing required arguments.
- Unexpected arguments.
- Invalid argument types.
- Unsupported enumeration values.
- Values outside defined constraints.
- Non-finite numeric values.
- Non-serializable arguments.

MCP server-side validation remains the final validation layer.

### Geographic Resolution

The geographic guard recognizes explicit administrative
scope indicators in Arabic and English.

Supported geographic levels are:

- Governorate.
- Locality.
- Neighborhood.

The guard removes inferred geographic scope when the user
has not explicitly specified a geographic level.

When exactly one geographic level is explicitly specified,
the guard applies that level to the resolution request.

Ambiguous, unresolved, or failed geographic resolution
blocks subsequent tool execution within the current request.

### Execution Limits

Default orchestration limits:

- Maximum model rounds: 6.
- Maximum tool-call attempts: 12.

These limits prevent uncontrolled execution loops.

Gemini automatic function execution is disabled because
tool execution is managed explicitly through the MCP client.

Original Gemini response content is preserved to retain
function-call metadata and thought signatures.

### Assistant Result

The orchestrator returns an AssistantResult containing:

- Original question.
- Final answer.
- Model identifier.
- Provider identifier.
- Tool-call attempts.
- Tool results and errors.
- Number of model rounds.

### Example Usage

```python
import asyncio

from rubbleloop.llm.config import load_llm_config
from rubbleloop.llm.gemini_provider import GeminiProvider
from rubbleloop.llm.orchestrator import RubbleLoopOrchestrator


async def main():
    config = load_llm_config()
    provider = GeminiProvider(config)
    assistant = RubbleLoopOrchestrator(provider)

    result = await assistant.ask(
        "How much debris is in Jabalia?"
    )

    print(result.answer)


asyncio.run(main())
```

### Additional Dependency

- jsonschema==4.26.0

### Validation Results

| Test suite | Passed |
|---|---:|
| Tool registry | 23 |
| Gemini schema conversion | 13 |
| Tool argument validation | 46 |
| Geographic guard | 41 |
| Native Gemini function calling | 19 |
| Orchestrator | 37 |
| Total new tests | 179 |
| Total LLM tests | 242 |

Full project regression:

- 752 passed.
- 1 skipped.
- 2 deselected.
- Execution time: 66.09 seconds.
- Exit code: 0.

The two deselected tests require Windows symbolic-link
permissions unavailable in the local development environment.

Live Gemini and MCP evaluation also demonstrated appropriate
tool selection across seven Arabic and English questions.

### Known Limitations

- Geographic resolution is not yet mandatory at the
  orchestration level for every location-specific request.
- Geographic codes are not independently checked against
  previously resolved locations before analytical execution.
- Geographic scope detection operates at question level,
  which limits complex multi-location comparisons.
- Conversation context is not persisted between requests.
- Final answer claims are not independently verified
  against tool results.
- Large MCP tool responses are forwarded without a
  dedicated context-size reduction strategy.
- Response terminology, numerical presentation, and
  unnamed residential area identification require
  further refinement.
- Provider and infrastructure exceptions require
  additional user-facing error handling.

These limitations will be addressed or explicitly scoped
during LLM-003 and LLM-004.


## LLM-003 — Grounded Responses and Conversation Context

### Objective

Improve the reliability of the RubbleLoop assistant by grounding
responses in MCP tool results, maintaining conversation context,
enforcing geographic identifier provenance, and providing safe,
localized error handling.

### Implemented Components

| Module | Responsibility |
|---|---|
| `conversation.py` | Bounded conversation history and independent turn storage |
| `geographic_provenance.py` | Verification of geographic identifiers before analysis |
| `result_reduction.py` | Reduction of large MCP payloads before sending them to Gemini |
| `historical_evidence.py` | Extraction of supporting MCP evidence from previous turns |
| `response_validation.py` | Structural response validation and evidence metadata |
| `error_handling.py` | Error classification and Arabic/English localization |
| `safe_execution.py` | Safe assistant execution and structured error responses |
| `priority_guard.py` | Deterministic enforcement of explicit priority analysis scope |
| `orchestrator.py` | Integration of all components into the assistant workflow |

### Conversation Context

The assistant supports multi-turn conversations through
`ConversationContext`.

- Stores questions, answers, tool calls, and original tool results.
- Retains up to 10 conversation turns by default.
- Supports follow-up questions and geographic identifier reuse.
- Protects stored conversation data through defensive copying.
- Extracts historical MCP evidence from the latest five turns
  by default.

Previously generated answers are not treated as independent
analytical evidence.

### Geographic Provenance

Geographic identifiers must originate from successful
`resolve_location` results before being used in geographic
analysis tools.

The provenance mechanism:

- Rejects unverified geographic identifiers.
- Distinguishes governorates, localities, and neighborhoods.
- Reuses verified identifiers from previous conversation turns.
- Prevents analysis from proceeding when geographic resolution
  is incomplete.

### MCP Result Reduction

Large MCP results are reduced before being forwarded to the
language model.

Reduction includes:

- Removal of geometry and coordinate payloads.
- Selection of relevant spatial feature attributes.
- Limiting top-level result collections to 20 records by default.
- Preservation of summary statistics and available metadata.
- Explicit metadata indicating reduction and truncation.

Original MCP results remain available in the execution trace
and conversation context.

### Historical Evidence

Historical evidence is extracted from previous successful MCP
executions.

Failed tool results and unresolved geographic locations are
excluded. Original numerical precision and tool arguments
are preserved.

This enables follow-up questions and comparisons without
unnecessarily repeating spatial analysis.

### Response Validation

Each completed assistant response includes validation metadata:

- `is_valid`
- `has_evidence`
- `requires_clarification`
- `warnings`

Validation checks response structure, supporting evidence
availability, geographic clarification requirements, and
tool execution failures.

This mechanism does not independently verify every numerical
claim or determine whether all available evidence is relevant
to the current question.

### Priority Scope Enforcement

The priority guard distinguishes between:

- Locality-level priority comparison.
- Residential-area priority ranking.

Explicit locality questions must use
`get_locality_priority_comparison`.

Explicit residential-area questions must use
`get_priority_ranking`.

Incorrect tool selections are rejected before MCP execution,
allowing the language model to recover and select the correct
tool.

Arabic and English scope expressions are supported, including
Arabic expressions with the attached conjunction waw.

### Safe Execution and Error Handling

The `safe_ask()` interface returns structured success or
error results.

Supported error categories:

- Invalid question
- Rate limit
- Timeout
- Service unavailable
- Processing limit
- Configuration error
- Internal error

Error messages are localized in Arabic or English according
to the question.

Raw internal exception messages are not exposed through
the structured assistant error response.

Retryability is reported without automatically retrying
failed requests.

### Live Evaluation

Live bilingual evaluation covered:

- Debris quantities by locality.
- Geographic ambiguity and clarification.
- Follow-up population questions.
- Historical evidence reuse.
- Comparison of debris quantities between localities.
- Residential debris exposure.
- Population near debris.
- Critical facilities near debris clusters.
- Locality and residential priority rankings.
- Unknown geographic locations.
- General conversational questions.

The evaluation identified incorrect priority tool selection,
which was addressed through deterministic scope enforcement.

Three requests in the initial evaluation returned internal
errors. Subsequent individual retries succeeded, but the
original causes were not established.

### Automated Testing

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

The complete orchestrator test suite contains 46 passing
tests, including 37 existing tests.

Full project regression:

- 1,033 passed
- 1 skipped
- 2 deselected
- 0 failed
- Execution time: 66.87 seconds

The two deselected tests require Windows symlink capabilities
that are unavailable in the local development environment.

### Known Limitations

- Response validation is structural rather than claim-level
  factual verification.
- Historical evidence is not automatically refreshed.
- Result reduction may omit individual records or attributes.
- Nested result collections do not have a strict size limit.
- No strict language-model token budget is enforced.
- Geographic and priority guards do not cover every possible
  natural-language expression.
- Recovered tool-selection errors may still produce warnings.
- Error classification does not comprehensively unwrap
  nested exception groups.
- Provider initialization errors are outside the current
  safe execution wrapper.
- Automatic retries and request-level timeout enforcement
  are not implemented by the safe execution wrapper.

### Status

Implementation, live evaluation, automated testing, and
full project regression are completed.

The API-ready assistant interface and final integration
contract will be addressed in LLM-004.


## LLM-004 — Public Assistant Interface and Session Management

### Objective

Provide a stable, typed, asynchronous interface that allows the
backend API to access the RubbleLoop assistant without directly
managing the LLM provider, MCP client, tool execution, or
conversation context.

### Architecture

Frontend
    -> Backend REST API
    -> AssistantService
    -> RubbleLoopOrchestrator
    -> Gemini LLM and MCP client
    -> MCP spatial analysis tools
    -> Processed spatial datasets

The REST API and frontend remain separate responsibilities.

### Implementation files

| File | Responsibility |
|---|---|
| `llm/assistant_schemas.py` | Public request, response, validation, and error schemas |
| `llm/session_manager.py` | Conversation session lifecycle and isolation |
| `llm/assistant_service.py` | Public asynchronous assistant interface |
| `llm/__init__.py` | Public package exports |

### Public interface

The backend can import the assistant directly:

```python
from rubbleloop.llm import (
    AssistantService,
    AssistantRequest,
)

service = AssistantService()

response = await service.ask(
    AssistantRequest(
        question="How much debris is in Jabalia?"
    )
)

payload = response.model_dump(mode="json")
```

The service should be initialized once per application process,
rather than recreated for every request.

The `is_ready` property indicates successful local initialization.
It does not guarantee live Gemini or MCP connectivity.

### Request contract

| Field | Type | Description |
|---|---|---|
| `question` | string | Required natural-language question, 1–4000 characters |
| `session_id` | string or null | Optional existing session identifier, maximum 128 characters |

Leading and trailing whitespace is removed.

Unexpected fields and invalid input types are rejected.

When no session identifier is supplied, a new conversation
session is created if capacity is available.

An unknown session identifier returns an `invalid_session`
error rather than silently creating another session.

### Response contract

| Field | Type |
|---|---|
| `success` | boolean |
| `session_id` | string or null |
| `answer` | string or null |
| `model` | string or null |
| `provider` | string or null |
| `tools_used` | list of strings |
| `rounds` | integer |
| `validation` | object or null |
| `error` | object or null |

Successful responses contain the answer, session identifier,
provider information, orchestration rounds, and validation
metadata.

The `tools_used` field contains unique successful tool names
from the current request.

Raw MCP tool results, internal conversation context, system
instructions, and API credentials are not exposed as response
fields.

### Validation metadata

| Field | Description |
|---|---|
| `is_valid` | Structural response validation status |
| `has_evidence` | Whether supporting MCP evidence is available |
| `requires_clarification` | Whether geographic clarification is required |
| `warnings` | Validation warnings |

Structural validation does not independently guarantee the
factual accuracy of every generated statement.

A geographic clarification response is a successful assistant
interaction, not a service execution error.

### Conversation sessions

Conversation sessions use UUID4 identifiers and independent
conversation contexts.

Default limits:

- Maximum active sessions: 100.
- Maximum retained turns per session: 10.

The backend must retain the returned session identifier and
supply it with subsequent questions:

```python
followup = await service.ask(
    AssistantRequest(
        question="What about its population?",
        session_id=response.session_id,
    )
)
```

Supported lifecycle operations:

```python
await service.reset_session(session_id)
await service.delete_session(session_id)
```

Reset clears conversation history while retaining the session
identifier.

Deletion clears history, removes the session, and releases
session capacity.

Unknown sessions raise `SessionNotFoundError` for reset and
deletion operations.

### Concurrency

Each session has an independent asynchronous lock.

Requests within the same session are serialized to preserve
conversation consistency.

Independent sessions can execute concurrently.

Session reset and deletion are coordinated using the same
session lock.

Session existence is checked again after acquiring the lock
to prevent operations on sessions deleted while waiting.

### Error handling

Failed assistant requests return structured errors containing:

- `code`
- `message`
- `retryable`

Supported error codes:

| Code | Retryable |
|---|---|
| `invalid_question` | No |
| `invalid_session` | No |
| `session_limit` | Yes |
| `rate_limit` | Yes |
| `timeout` | Yes |
| `service_unavailable` | Yes |
| `processing_limit` | No |
| `configuration_error` | No |
| `internal_error` | No |

Error messages support Arabic and English where applicable.

Unexpected execution and response-construction exceptions
are converted into sanitized structured errors.

The retryable flag indicates that another attempt may succeed
after the underlying condition is resolved. Automatic retries
are not implemented.

HTTP status mapping remains the responsibility of the
backend REST API.

### Live evaluation

Nine service-level scenarios passed:

1. Arabic debris quantity question for Jabalia.
2. Contextual population follow-up within the same session.
3. Independent conversation and capability question.
4. Ambiguous Gaza location clarification.
5. Clarification follow-up selecting Gaza city.
6. Unknown geographic location handling.
7. Unknown session rejection.
8. Conversation reset.
9. Session deletion and subsequent rejection.

The live evaluation exercised the configured Gemini provider,
MCP server, spatial analysis functions, and processed datasets.

### Automated testing

| Test module | Passed |
|---|---:|
| `test_llm_assistant_schemas.py` | 87 |
| `test_llm_session_manager.py` | 62 |
| `test_llm_assistant_service.py` | 62 |
| `test_llm_assistant_concurrency.py` | 16 |
| Total | 227 |

Additional verification:

- 50 smoke checks passed.
- 9 live evaluation scenarios passed.
- Combined automated tests: 227 passed in 3.16 seconds.
- Full regression: 1260 passed, 1 skipped, 2 deselected.
- Full regression duration: 87.28 seconds.
- Exit code: 0.

The two deselected tests require Windows symlink permissions
that were unavailable in the local development environment.

### Known limitations

- Sessions are stored in memory and are lost when the
  application process restarts.
- Session storage is not shared across multiple workers.
- Automatic session expiration and eviction are not implemented.
- Session identifiers do not provide authentication or
  authorization.
- Session ownership and access control must be handled by
  the backend if required.
- Conversation history is bounded by turn count, not by
  total memory consumption.
- Conversation changes are not automatically rolled back
  if public response construction fails after a turn is saved.
- Non-spatial questions may receive a warning indicating
  that no supporting MCP evidence is available.
- Concurrency tests use simulated assistant execution and
  do not establish production load capacity or live provider
  thread safety.
- Cancelling an asynchronous request does not guarantee
  cancellation of an underlying provider network operation.
- Initialization failures require service recreation after
  the underlying problem is resolved.
- Live provider availability and quota limits remain
  external dependencies.

### Integration status

The public assistant interface is implemented and tested.

The backend team can integrate the assistant without directly
handling MCP sessions, Gemini function calling, geographic
provenance, tool validation, or conversation history.

No REST endpoints or frontend components are introduced
by LLM-004.

Backend integration and final application-level testing remain
separate activities.

## LLM-005 — Assistant Response Extension

### Overview

The public assistant response supports an optional `visualization` field that preserves structured spatial metadata alongside the natural-language answer.

This extension connects the MCP spatial response contracts introduced in MCP-007 to the public assistant service.

### Visualization Contract

The `AssistantVisualization` schema contains:

| Field | Description |
|---|---|
| `areas` | Geographic area references and identifiers |
| `layers` | Spatial feature references, layer names and identifier fields |
| `metrics` | Numerical analysis results and units |
| `limitations` | Relevant data and analysis limitations |

The implementation reuses `SpatialAreaReference`, `SpatialMetric` and `SpatialFeatureReference` from the MCP schemas.

### Metadata Extraction

The assistant service extracts spatial metadata directly from original MCP tool results rather than Gemini-generated text.

The extraction process:

- Requires a valid assistant response with supporting evidence.
- Excludes failed tool results.
- Validates spatial metadata against the `SpatialMetadata` schema.
- Ignores missing or malformed spatial metadata.
- Preserves missing numerical values as null.
- Removes identical area references, feature references and limitations.
- Preserves numerical metrics without aggregation.
- Suppresses visualization when geographic clarification is required.

### Backward Compatibility

All existing assistant response fields and validation rules remain unchanged.

Ordinary conversations and responses without usable spatial metadata return `visualization: null`.

Failed responses cannot contain visualization data.

No changes to the orchestrator, spatial calculations or external dependencies are required.

### Testing

Added 23 dedicated test cases:

- 11 assistant schema tests.
- 12 assistant service tests.

The targeted assistant schema and service test suite passed all 172 tests.

All new spatial test fixtures use synthetic data.

### Historical limitations at this task milestone

- Live spatial metadata population depends on MCP-008 and MCP-009.
- Visualization currently uses current-turn tool results only.
- Analysis type and per-analysis metric provenance are not yet exposed in the public visualization object.
- Geographic conversation context will be addressed in LLM-007.
- Multiple analysis grouping and provenance will be addressed in LLM-008.
- Additional grounding and fallback behavior will be addressed in LLM-009.
- Chart definitions and map actions remain pending further contract integration.
- Live frontend map rendering has not yet been verified.


## LLM-007 — Geographic Conversation Context

### Objective

Maintain verified geographic context across conversation turns,
allowing the assistant to handle geographic follow-up questions
without unnecessarily resolving the same location again.

### Implementation

The geographic context implementation introduces:

- `GeographicArea`: a verified geographic area type and identifier.
- `GeographicContext`: the current geographic conversation state.
- `update_geographic_context()`: updates context using MCP
  location-resolution results.
- `register_context()`: restores verified geographic identifiers.
- `validate_context_call()`: prevents unsupported reuse of
  historical geographic identifiers.

### Geographic Context States

| State | Description |
| --- | --- |
| `none` | No geographic context has been established. |
| `resolved` | One verified geographic area is active. |
| `multiple` | Multiple verified geographic areas are available. |
| `unresolved` | Geographic resolution failed or requires clarification. |

### Conversation Integration

Each ConversationContext maintains its own geographic context.

The context is updated using location-resolution results rather
than identifiers generated by the language model.

Geographic context persists across follow-up questions and
conversation history truncation.

Clearing the conversation also resets its geographic context.

### Orchestrator Integration

The orchestrator provides structured geographic context to
Gemini alongside the conversation history and historical
MCP evidence.

Before executing an area-specific MCP tool, the orchestrator
validates:

1. Tool arguments.
2. Geographic identifier provenance.
3. Compatibility with the current geographic context.

A previously verified identifier outside the active geographic
context requires fresh location resolution.

An unresolved geographic context prevents area-specific
analysis using previously verified identifiers until successful
location resolution establishes a valid context.

### Supported Scenarios

- Reusing a verified location in follow-up questions.
- Switching between geographic areas.
- Maintaining multiple verified geographic areas.
- Handling ambiguous or unsuccessful location resolution.
- Recovering geographic context after clarification.
- Preserving context after conversation history truncation.
- Maintaining independent geographic context per conversation.
- Resetting geographic context when a conversation is cleared.

### Testing

LLM-007 adds 38 automated test cases:

- 29 geographic context, conversation and provenance tests.
- 9 orchestrator integration tests.

The tests cover geographic state transitions, malformed
resolution results, historical identifier rejection, Arabic
and English follow-up scenarios, clarification recovery,
conversation isolation and multiple geographic areas.

All integration tests use mocked Gemini responses and
synthetic MCP results.

LLM regression result:

- 811 passed.
- 718 deselected.
- 0 failures.

### Limitations and Future Work

- Geographic context does not replace numerical MCP evidence.
- Natural-language geographic interpretation remains dependent
  on the language model.
- Mocked Arabic and English tests do not establish live
  Gemini language-understanding accuracy.
- The current implementation cannot independently detect every
  newly introduced geographic name or ambiguous reference.
- Multiple verified areas do not guarantee that the model
  selects the intended area in an ambiguous follow-up.
- Geographic context does not maintain a dedicated structured
  history of previous analysis parameters.
- Geographic context does not automatically generate map
  visualizations.

Further spatial query routing, multiple-analysis handling,
grounding and fallback behavior will be addressed in
LLM-006, LLM-008 and LLM-009.

## LLM-009 — Grounding and Fallback Behavior

### Objective

Strengthen assistant response grounding by distinguishing usable MCP evidence from failed, missing or unsupported analysis results.

Ensure that unavailable analytical results trigger appropriate fallback responses and prevent unsupported spatial visualizations.

### Implementation

The implementation updates the following modules:

| Module | Responsibility |
|---|---|
| `response_validation.py` | Evidence validation and analytical evidence classification |
| `historical_evidence.py` | Filtering unusable historical MCP results |
| `grounding.py` | Deterministic analytical fallback behavior |
| `orchestrator.py` | Applying grounding before response validation and conversation storage |
| `assistant_service.py` | Suppressing unsupported spatial visualizations |

### Evidence Validation

MCP results are evaluated before being accepted as supporting evidence.

The validation process rejects:

- Failed tool executions.
- Empty or malformed result payloads.
- Explicit error and unavailable statuses.
- Health-check results.
- Payloads without usable values.
- Unresolved geographic location results.

Missing numerical values remain distinct from valid zero values.

Non-finite numerical values are not considered usable values.

### Geographic and Analytical Evidence

Geographic evidence and analytical evidence serve different purposes.

Location resolution, area geometry and geographic relationships are classified separately from analytical results.

Successful location resolution alone cannot support an analytical answer when all attempted analyses lack usable evidence.

### Historical Evidence

Historical MCP results are filtered before being included in the assistant's context.

When current-turn tool results exist, response evidence validation prioritizes those results instead of relying on historical evidence.

Failed current-turn analyses cannot be treated as supported solely because earlier conversation turns contain usable evidence.

Geographic clarification suppresses the supporting evidence flag.

### Deterministic Fallback Behavior

The grounding module introduces:

- `has_unavailable_analysis()`
- `apply_grounding_fallback()`

When analytical tools have been attempted but none provides usable analytical evidence, the assistant replaces the generated answer with a deterministic fallback message.

Fallback messages support Arabic and English.

The orchestrator applies the fallback before final response validation and conversation storage.

This prevents the original unsupported generated answer from being stored as the final conversation response in these scenarios.

Successful analytical responses, including valid zero-value results, remain unchanged.

### Visualization Grounding

The assistant service applies additional evidence checks before constructing spatial visualizations.

Visualization is suppressed when:

- Response validation fails.
- Supporting evidence is unavailable.
- Geographic clarification is required.
- All attempted analyses lack usable evidence.

Individual unusable MCP results are excluded from spatial metadata extraction.

Spatial metadata must still satisfy the existing `SpatialMetadata` schema.

Missing metric values remain null rather than being converted to zero.

### Backward Compatibility

No new public assistant response fields or external dependencies are introduced.

Existing assistant and MCP response contracts remain unchanged.

The supporting evidence flag is intentionally more conservative when requested analytical results are unavailable.

Ordinary conversation remains supported without requiring analytical MCP results.

### Testing

LLM-009 introduces 75 automated test cases.

| Test category | Added cases |
|---|---:|
| Evidence validation | 24 |
| Analytical evidence classification | 13 |
| Historical evidence filtering and validation | 9 |
| Deterministic fallback behavior | 13 |
| Orchestrator integration | 4 |
| Visualization grounding | 7 |
| Evidence consistency | 5 |
| **Total** | **75** |

The tests cover:

- Empty, malformed and failed MCP results.
- Missing values and valid zero values.
- Geographic versus analytical evidence.
- Historical evidence filtering.
- Arabic and English fallback responses.
- Successful analysis preservation.
- Unsupported answer replacement before conversation storage.
- Visualization suppression.
- Evidence consistency after successful geographic resolution and unavailable analysis.

LLM regression results:

- 886 passed.
- 718 deselected.
- 0 failures.
- Duration: 14.20 seconds.

### Full Project Regression

- 1601 passed.
- 1 skipped.
- 2 deselected.
- 0 failures.
- Duration: 71.39 seconds.
- Exit code: 0.

The two deselected tests require Windows symlink permissions that were unavailable in the local development environment.

The full regression confirms compatibility with the existing project components covered by the automated test suite.

### Limitations and Future Work

- Evidence validation does not independently verify every numerical or factual claim generated by the language model.
- Generic payload validation does not establish complete semantic validity.
- Metadata-only payloads may still satisfy the generic evidence check.
- Fallback behavior requires at least one attempted analytical tool.
- Incorrect tool selection or analytical questions answered without tool execution are not fully addressed.
- Partially successful multi-analysis requests require additional per-analysis grounding.
- Historical evidence relevance is not independently verified against every follow-up question.
- Geographic clarification and analytical fallback precedence may require further refinement.
- Spatial metadata identifiers, metrics and geometries are not independently verified against the underlying spatial datasets.
- Automated tests use mocked provider responses and synthetic MCP results.
- Live Gemini, MCP and frontend integration have not been verified as part of LLM-009.

Further improvements depend on spatial query routing, multiple-analysis handling, spatial output integration and visualization metadata development in LLM-006, LLM-008, MCP-008 and MCP-009.

## LLM-006 — Spatial Query Routing

### Objective

Implement spatial query routing for the RubbleLoop assistant so that spatial data requests are directed toward relevant MCP tools, while ordinary conversational and informational questions remain supported.

### Implementation

The routing implementation is located in `src/rubbleloop/llm/spatial_routing.py` and is integrated into `src/rubbleloop/llm/orchestrator.py`.

The implementation follows a hybrid routing approach combining deterministic intent detection, MCP tool candidate selection, Gemini function calling, geographic context, and response grounding safeguards.

No additional dependencies or direct spatial analysis operations were introduced into the LLM layer.

### Supported Spatial Intents

| Intent | Relevant MCP tools |
| --- | --- |
| Debris | get_debris_statistics, get_debris_by_area, get_residential_debris_exposure |
| Buildings | get_building_damage, get_features_by_area |
| Roads | get_road_damage, get_features_by_area |
| Population | get_locality_population, get_population_exposure |
| Clusters | get_debris_clusters |
| Reconstruction priority | get_priority_ranking, get_locality_priority_comparison |
| Facilities | get_features_by_area |
| Residential areas | get_residential_exposure, get_residential_debris_exposure, get_population_exposure, get_features_by_area |
| Proximity | find_nearby_features |
| Geography | resolve_location, get_area_geometry, get_area_relationships |

Specialized combinations of intents identify candidates for population proximity to debris, cluster-facility proximity, and nearby features.

Candidate tools are not an exclusive allowlist. Supporting geographic tools may be used when required.

### Spatial Request Detection

The routing module distinguishes spatial data requests from ordinary conversation and informational questions using Arabic and English patterns.

Examples of spatial requests include:

- How much debris is in Jabalia?
- Show damaged roads.
- Show population near debris.
- كم كمية الركام في جباليا؟
- اعرض الطرق المتضررة.

General greetings and conceptual questions do not automatically require spatial analysis.

### Geographic Context and Follow-ups

The routing module uses the existing ConversationContext and geographic context implementation introduced in LLM-007.

Contextual follow-ups can inherit analysis intents from the latest explicit spatial question. Explicit new analysis topics take precedence over inherited topics.

Contextual guidance instructs the assistant to resolve newly named locations, reuse verified geographic areas only when appropriate, preserve geographic scope, and request clarification when necessary.

Contextual candidates remain advisory and do not automatically enforce inherited analysis requirements.

### Historical Evidence

Explicit repetition and summarization requests are recognized in Arabic and English.

Historical evidence eligibility checks consider the latest conversation turn, matching tool calls and results, relevant tool candidates, usable evidence, and unresolved geographic context.

Historical guidance instructs the assistant to preserve the original geographic scope, parameters, units, and limitations and not present historical results as newly executed analysis.

These checks provide advisory guidance rather than strict runtime enforcement of historical evidence eligibility.

### Grounding and Fallback Behavior

For recognized direct spatial data requests, the routing layer checks whether relevant usable MCP evidence was obtained.

When required evidence is missing, the assistant returns a localized fallback instead of presenting unsupported spatial statistics. Response validation marks the answer as lacking evidence and records a warning.

Existing LLM-009 grounding fallback behavior and geographic clarification handling are preserved.

Valid zero-valued results are distinguished from missing values.

### Testing

LLM-006 introduces 306 additional tests covering:

- Arabic and English spatial intent detection.
- Spatial and informational request classification.
- MCP tool candidate selection.
- Specialized combinations of spatial intents.
- Relevant evidence checks and localized fallback behavior.
- Geographic context and contextual follow-ups.
- Historical evidence eligibility and guidance.
- Orchestrator integration.
- Bilingual routing equivalence.

The LLM regression suite completed with 1192 passing tests and 719 deselected tests before the final repository-wide regression.

Tests use mocked Gemini and MCP responses and do not require live provider API calls.

The repository-wide regression completed with 1908 passing
tests, 1 skipped test, and 2 deselected tests.

The two deselected tests require Windows symlink permissions.
They remain unchanged and should be executed by GitHub CI.

### Current Limitations

- Intent detection is pattern-based and does not cover every possible natural-language formulation.
- Contextual routing and historical evidence guidance remain advisory.
- Chained implicit follow-ups are not fully supported.
- Candidate tool selection does not guarantee that a tool supports the requested geographic scope or analysis parameters.
- Evidence checks establish candidate-tool relevance but do not independently verify every numerical claim or every requested analysis component.
- Historical conversation turns do not preserve their original response validation status.
- Live Gemini tool selection and end-to-end spatial visualization behavior require further integration testing.
- Multiple-analysis handling is addressed separately in LLM-008.
- Spatial output and visualization integration are addressed separately in MCP-008 and MCP-009.

### Task Status

Implementation, bilingual routing coverage, documentation,
and local repository-wide regression testing completed.
These task implementations were subsequently merged. See the current integration handover for remaining system verification.

## LLM-008 — Multiple Analysis Results

### Objective

Extend the RubbleLoop assistant to support requests involving multiple spatial analyses, repeated analytical tool executions, and comparisons across multiple geographic areas.

Preserve individual analysis results and their provenance while distinguishing complete, partial, unavailable, and undetermined analysis coverage.

### Implementation

| Module | Responsibility |
|---|---|
| `multiple_analysis.py` | Analysis result collection, requirement construction, geographic scoping, and coverage evaluation |
| `orchestrator.py` | Multiple-analysis execution integration and partial-result handling |
| `assistant_schemas.py` | Public analysis result and coverage schemas |
| `assistant_service.py` | Extraction and validation of individual analysis metadata |

No additional external dependencies or direct spatial calculations were introduced into the LLM layer.

### Individual Analysis Results

Each analytical tool execution is represented by an independent `AnalysisResult`.

The internal result contains:

- Unique analysis identifier within the current response.
- MCP tool name.
- Effective tool arguments.
- Analysis availability status.
- Original usable result payload.
- Geographic area reference, when supported.

Tool calls and results are matched by position, tool name, and call identifier.

Repeated executions of the same tool remain separate analysis results.

Geographic resolution, geographic relationships, area geometry, and infrastructure health checks are excluded from the analytical result collection.

Original tool results remain available internally.

### Analysis Availability

| Status | Description |
|---|---|
| `available` | The analytical tool returned usable evidence according to the existing evidence validator. |
| `unavailable` | The tool returned no usable analytical evidence. |
| `failed` | The tool execution or validation failed. |

Failed and unavailable results are not interpreted as zero-valued results.

### Analysis Requirements and Coverage

Analysis requirements are constructed using recognized spatial intents from the routing implementation introduced in LLM-006.

Each requirement identifies relevant analytical tools and, where applicable, geographic scope and permitted spatial layers.

Coverage evaluation matches available analytical results against these requirements.

| Coverage status | Description |
|---|---|
| `complete` | All identified requirements have matching available results. |
| `partial` | Some identified requirements have matching available results. |
| `unavailable` | None of the identified requirements have matching available results. |
| `undetermined` | No explicit requirements could be established. |

Complete coverage refers to identified requirements rather than guaranteed completeness of every natural-language request.

Specialized proximity requests are excluded from generic independent requirement construction to avoid incorrectly separating compound analytical intents.

### Geographic Coverage

For recognized single-analysis requests involving multiple successfully resolved geographic areas, the assistant creates a separate requirement for each distinct area.

Coverage matching checks both the relevant analytical tool and geographic identifier.

This prevents an available result for one resolved area from satisfying a requirement for another resolved area.

Geographic coverage uses current-turn resolution results rather than automatically including previously discussed locations.

Duplicate geographic references are removed during requirement construction.

Requests involving multiple independent analysis types are not automatically expanded across all resolved areas because the intended association between analyses and locations may be ambiguous.

### Partial Results and Grounding

The orchestrator includes additional instructions for multiple-analysis requests.

These instructions require the language model to:

- Identify independent requested analyses.
- Execute relevant tools for supported analyses and geographic areas.
- Preserve geographic scope, parameters, units, and limitations.
- Distinguish available results from failed or missing results.
- Avoid substituting unrelated statistics.
- Compare results using compatible analytical methodologies.
- Avoid presenting partial comparisons as complete.

When identified analysis coverage is partial and supporting evidence is available, the orchestrator appends a deterministic partial-result notice.

The notice supports Arabic and English.

A corresponding warning is included in response validation metadata.

Existing grounding fallback behavior and geographic clarification precedence are preserved.

### Public Assistant Response Extension

The public `AssistantResponse` schema introduces two additional fields.

| Field | Type | Description |
|---|---|---|
| `analyses` | List of `AssistantAnalysis` | Individual analytical result metadata |
| `analysis_coverage` | `AssistantAnalysisCoverage` or null | Coverage of identified analysis requirements |

The existing `visualization` field remains supported.

### Individual Analysis Contract

The `AssistantAnalysis` schema contains:

| Field | Description |
|---|---|
| `analysis_id` | Unique analysis identifier within the response |
| `tool_name` | MCP analytical tool name |
| `status` | Available, unavailable, or failed |
| `areas` | Geographic area references |
| `metrics` | Structured numerical results and units |
| `layers` | Spatial feature references |
| `limitations` | Relevant analytical limitations |

Metrics, layers, and limitations are extracted from validated MCP spatial metadata when available.

Geographic references associated with unavailable or failed analyses identify requested scope rather than successful analytical evidence.

Failed and unavailable analyses cannot contain numerical metrics or spatial feature references.

Raw MCP payloads, internal tool arguments, and internal exception details are not exposed through the new public analysis fields.

### Coverage Contract

The `AssistantAnalysisCoverage` schema contains:

- `status`
- `covered_requirements`
- `missing_requirements`

Schema validation rejects:

- Duplicate covered or missing requirements.
- Requirements classified as both covered and missing.
- Contradictory coverage states.
- Duplicate analysis identifiers within a response.
- Complete or partial coverage without supporting evidence.
- Analysis metadata in failed assistant responses.
- Analysis metadata when geographic clarification is required.

### Backward Compatibility

Existing assistant request fields, response fields, session management, and visualization behavior remain supported.

Ordinary conversations without analytical execution return an empty `analyses` list and null `analysis_coverage`.

Undetermined internal coverage is not exposed as public coverage metadata.

The response extension is additive. Downstream consumers using strict response schemas may require corresponding contract updates.

No REST endpoints or frontend components were introduced by LLM-008.

### Automated Testing

LLM-008 introduces 179 additional automated test cases covering:

- Individual analysis result collection.
- Tool-call and result consistency.
- Analysis availability classification.
- Repeated analytical tool executions.
- Geographic reference extraction.
- Geographic requirement construction.
- Complete, partial, unavailable, and undetermined coverage.
- Spatial layer restrictions.
- Multiple-analysis orchestration.
- Multiple resolved geographic areas.
- Geographic clarification precedence.
- Arabic and English partial-result notices.
- Public response schema validation.
- Individual analysis metadata extraction.
- Missing and zero-valued metric preservation.
- Backward compatibility.

The automated integration tests use mocked Gemini responses and synthetic MCP results.

### Regression Results

| Verification | Result |
|---|---:|
| New LLM-008 tests | 179 |
| Total passing LLM tests | 1371 |
| LLM regression deselected tests | 720 |
| Full project passing tests | 2088 |
| Full project skipped tests | 1 |
| Full project deselected tests | 2 |
| Failed tests | 0 |

Full project regression duration: 113.71 seconds.

The two deselected tests require Windows symlink permissions unavailable in the local development environment.

These tests remain unchanged and should be executed by GitHub CI.

### Current Limitations

- Requirement construction depends on pattern-based spatial intent detection.
- Coverage represents identified requirements and does not guarantee complete interpretation of arbitrary natural-language requests.
- Geographic coverage enforcement currently targets single-analysis requests involving multiple successfully resolved areas.
- Single-area requirements are not independently scoped by the new geographic requirement expansion.
- Complex associations between multiple analyses and multiple geographic areas are not fully enforced.
- Locations omitted during Gemini tool selection cannot always be detected independently.
- Contextual follow-up requirements and historical evidence reuse are not comprehensively enforced by the new coverage evaluator.
- Generic evidence validation does not establish complete semantic validity of every analytical payload.
- Coverage matching does not independently verify every requested parameter, analytical methodology, or numerical claim.
- Partial-result notices do not independently remove unsupported claims from the generated answer.
- Analysis identifiers are response-local and are not persistent identifiers across conversation turns.
- Public analysis metadata does not expose the complete internal tool arguments.
- Spatial metrics and feature references depend on available MCP spatial metadata.
- Live Gemini multiple-analysis execution and frontend visualization have not been verified as part of this task.

Further spatial output integration, visualization metadata, and end-to-end evaluation will be addressed through MCP-008, MCP-009, and LLM-010.

### Task Status

Implementation, automated testing, bilingual comparison testing, documentation, and local repository-wide regression testing completed within the documented scope.

These task implementations were subsequently merged. See the current integration handover for remaining system verification.

## MCP-009 display profiles

Optional `map_profiles` on `visualization` and each available `analyses` entry
describe feature properties, geometry families and the authoritative extent
source. A feature profile indexes its own group's `layers` via `layer_index`.
An area profile covers each referenced area individually. Equal references
share one aggregate profile. Conflicting truncation flags are omitted from
that profile and preserved in individual analyses. Display profiles are
omitted when empty and removed from the provider-facing copy. See the
[MCP-009 mapping](mcp_tools_documentation.md#mcp-009---visualization-metadata).

## LLM-010 — Final MCP and assistant integration testing

### Objective and test boundaries

Verify evidence and scope from a question through model tool calls, MCP,
assistant validation, public analyses, visualization and workspace delivery.
The starting point was main at 0731084 (PR #74). The audit separated
existing protocol, policy and schema coverage from missing cross-layer checks.
No frontend, backend, scoring, source data or spatial calculation changed.

### Coverage matrix

| Concern | Test path | Verified outcome |
|---|---|---|
| Discovery and tool arguments | Existing MCP server, tool registry and validation tests plus new stdio checks | 19 registered tools including health. Internal health excluded from provider definitions. Invalid eps raises MCPToolError over stdio and the session still answers health. |
| Routing and execution | 20 English/Arabic pairs in test_llm_integration.py | Candidate membership tested separately from scripted provider choices. Real tool input schemas, orchestrator, service and FastAPI response validation. Synthetic execution values reach provider function responses. |
| Limits and errors | Existing orchestrator, safe execution, MCP client and error handling tests | Unknown names, invalid inputs, malformed payloads, call and round limits, sanitized failures. |
| Geography | Bilingual session tests plus geographic guard, context and provenance suites | Resolve before use, reuse on implicit follow-up, reject stale IDs after a switch, locality to neighborhood, multiple areas, ambiguity, unknown and failed resolution. |
| Session boundaries | Two-turn fixture, session manager and concurrency tests | New/reset sessions reject unverified IDs. Eviction removes old measurement evidence while verified area context can persist. |
| Multi-analysis | New API tests plus multiple_analysis and assistant_service suites | Complete, partial, unavailable and undetermined coverage, repeated DBSCAN IDs with distinct parameters, available results retained when another call fails. |
| Grounding | Response validation, historical evidence and grounding suites plus new negative cases | Zero preserved. Null measurements, descriptive wrappers, malformed result containers and foreign area rows cannot independently substantiate the tested requests. |
| Display metadata | MCP-009 tests and the real stdio-to-workspace case | Local and remapped indexes, different parameter sets, conflicting truncation, area references, strict retrieval fields and reduced model copies. |
| Delivery | Workspace tests plus new local feature and area retrieval | Exact native FIDs and hotspot IDs, pagination, missing IDs, page bounds, geometry, CRS and display properties. Missing population export gives HTTP 503. |
| Live model | Opt-in smoke script | Four requests with real provider, local MCP processes and in-process API. No browser or frontend rendering. |

### Bilingual scenarios

All 40 parametrized cases passed. The scripted provider emits calls and a
sentinel answer. Tests check routing membership, exact returned fixture data,
tool identities, status, validation and fallback markers. The scripts do not
predict a mandatory live Gemini call order. Fixture identifiers such as
`fixture-A` are synthetic. For example, the synthetic total is 12 metric
tonnes, the locality result is zero, the building record count is 3 and
estimated population is 7. These are not Gaza statistics.

| Paired questions | Expected evidence or behavior |
|---|---|
| Gaza-wide debris, named locality, hotspots | Statistics, resolved area rows, DBSCAN cluster summaries |
| Building damage, road damage, residential exposure | Selected records, length in metres, exposed sites |
| Population exposure, reconstruction priorities | Modeled estimates and relative scores |
| Population near debris, facilities near clusters, schools near debris | Dissolved buffer estimate, cluster proximity or nearby target features |
| Boundaries, comparison of two places, locality priority | Resolved area geometry, distinct scoped results or locality ranking |
| Debris with building damage, debris with population, priorities with residential exposure | Independent results and complete coverage for the recognized requirements |
| Definition, unavailable road analysis, partially failed combined request | No spatial delivery, localized fallback, or localized partial notice |

Coverage is preliminary. The service omits undetermined coverage, including
informational, boundary-only and specialized proximity requests. Two parameter
sets remain separate analyses even when coverage counts just one intent.
Coverage does not prove every requested parameter value was supplied.

### Reproduced defects and stabilization

- Metadata, labels, selectors and status text previously made a null or empty
  result appear usable. Analytical evidence now looks past those fields,
  rejects malformed result containers and ignores text-only measurements.
  Zero remains evidence. Two existing visualization fixtures now supply the
  underlying synthetic observations alongside metadata. Assertions are retained.
- A generic feature tool could pass the candidate-name check for a different
  layer. A global total could also stand in for a single resolved locality.
  Unavailable requirement coverage now triggers the localized routing fallback,
  with clarification taking precedence. Debris and population requirements
  bind to a single current resolution. Explicit conflicting area codes in
  returned debris rows trigger a tool error.
- A contextual follow-up could use historical evidence alone, or a fresh
  resolution without a measurement. Recognized analytical follow-ups now
  require relevant current results. Explicit requests to repeat a previous
  result still use history. A stale result is not new geographic evidence.
- “Debris hotspots” and “بؤر الركام” produced false partial coverage because
  the cluster modifier was counted as an independent total. Compound phrases
  now require clusters alone. Separate total and hotspot requests remain distinct.
- A comparison of debris and population in both places could report complete
  coverage with one population missing. Explicit “in both”, “for each of” and
  “في كل من” scope now expands these two requirements across resolved areas.
  The bilingual tests check the missing area and completion after the last row.

### Pre-merge review

Four more deterministic cases reproduced three edge cases in the original
fixes. Numeric metadata and pagination flags alone are excluded from
measurements. A supporting lookup no longer narrows explicit Gaza-wide
wording in the tested English and Arabic totals. A place-only contextual
follow-up inherits the previous analytical topic for coverage, so a new
locality resolution followed by a global total cannot validate that request.
The scope rules target recognized phrases and do not parse arbitrary mixed
regional and local instructions. All original service fixture assertions
remain in place.

### Transport, local data and delivery

In the optional snapshot test, only the provider is scripted. The real MCP
client discovers tools, resolves جباليا, then requests facility points in the
resolved area, the boundary and DBSCAN hotspots (eps 250 m, min_samples 5).
The provider copy omits geometry and display profiles. The original evidence
supplies workspace instructions and profiles. Following those instructions
returned area coordinates and bbox, EPSG:4326 features with advertised
properties, and distinct IDs across pages. No official code or measured total
is hardcoded. The existing snapshot suite also exercises the analytical tools.
Absent vector/lookup inputs skip the optional case. Population delivery
depends on the precomputed export described in MCP-008.

### Opt-in Gemini smoke test

With the project environment activated, local datasets available and the
existing Gemini configuration supplied privately, run from the repository root.

```powershell
python scripts/llm010_smoke.py --live
```

The script requests up to seven answers, each potentially requiring multiple
provider calls. It sends questions and reduced tool evidence to Gemini and
may use quota. It prints structural outcomes without credentials or answer
text. It is excluded from automatic pytest collection.

**Final live verification passed all seven requests in one run.** The first four repeat the earlier smoke scenarios after the scope and evidence fixes. The last three extend the check. Locality codes were checked against local resolver results.

| Request | Available analysis | Observed delivery |
|---|---|---|
| English debris in Jabalia | get_debris_by_area | Complete, one boundary |
| Projected 2025 population there | get_locality_population | Same locality boundary, coverage omitted |
| اعرض بؤر الركام في قطاع غزة | get_debris_clusters | Complete, one feature request |
| Total debris and building damage across Gaza | get_debris_statistics and get_building_damage | Complete, metrics only |
| Follow-up switching to Beit Lahiya | resolve_location then get_locality_population | Correct new locality boundary, coverage omitted |
| Compare Jabalia and Beit Lahiya debris | Two resolutions and two get_debris_by_area calls | Complete, both expected boundaries |
| Show debris in Rafah | resolve_location, ambiguous | Clarification required, no evidence, coverage or visualization |

These observations verify tool use, validated response structure and
retrieval. They do not prove every natural-language claim, unit, date or
caveat is faithfully restated. Population projections are not observed
current residents. Intent detection uses patterns, not general language
understanding. Arbitrary mixed scopes, unstated locations, unsupported claims
and all possible live call sequences cannot be certified by these checks.
No live frontend rendering, deployment or exhaustive dataset validation was performed.

### Reproduction and final results

Run from the repository root with the existing Python environment. Each
Windows run uses a dedicated pytest directory. The initial baseline used the
existing suite command before the new test module existed.

```powershell
$env:PROJ_DATA = (Resolve-Path .venv/Lib/site-packages/pyproj/proj_dir/share/proj).Path
$env:PROJ_LIB = $env:PROJ_DATA
python -m pytest tests/test_llm_integration.py -q --tb=short --basetemp="../llm010-$([guid]::NewGuid())"
python -m pytest tests -q --tb=short -k "mcp or llm or backend_workspace" --ignore=tests/test_llm_integration.py --basetemp="../llm010-$([guid]::NewGuid())"
python -m pytest tests -q --tb=short -k "not test_symlink_cannot_escape_repository and not test_configuration_file_cannot_escape_repository" --basetemp="$env:TEMP\rubbleloop-llm010-final" -rs
python -m pip check
```

| Run | Passed | Failed | Skipped | Deselected |
|---|---:|---:|---:|---:|
| Existing baseline | 1690 | 0 | 0 | 530 |
| Final LLM-010 including both stdio paths | 76 | 0 | 0 | 0 |
| Existing MCP, LLM and workspace regression | 1690 | 0 | 0 | 530 |
| Initial full regression (120.15 seconds) | 2289 | 0 | 1 | 2 |
| Final full regression (163.70 seconds) | 2293 | 0 | 1 | 2 |

The full run excluded only the two named Windows symlink privilege tests.
The one platform skip was the historical UNEP filename round trip in
`test_unep_debris.py`. The reference filename contains a newline that Windows
cannot represent. All new integration tests ran with the local snapshot.

### Phase 5 workstream status

Nine assigned tasks are on main. LLM-010 has passed local automated,
snapshot and live provider verification. Its merge will complete the ten
assigned MCP and LLM tasks. Frontend rendering and deployment remain
unverified separately.
Pip reported no broken requirements and warned about an existing incomplete
pip distribution cleanup. No dependency changes were made.
