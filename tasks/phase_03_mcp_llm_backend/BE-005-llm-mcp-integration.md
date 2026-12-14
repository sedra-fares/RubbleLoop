
# BE-005 — LLM & MCP Backend Integration

- Author: Omar Haj Daoud
- Phase: Backend Development
- Branch: `task/BE-005-llm-mcp-integration`
- Date: 2026-12-14
- Status: Implementation and local validation complete.
- Pull request: https://github.com/sedra-fares/RubbleLoop/pull/49.

## Objective

Integrate the existing LLM and MCP assistant service
with the FastAPI backend and expose its functionality
through REST API endpoints for frontend integration.

## Dependencies

- BE-001: FastAPI Foundation.
- BE-002: Spatial Data APIs.
- BE-003: Geographic Filters.
- BE-004: Spatial Analysis APIs.
- MCP-001 through MCP-005.
- LLM-001 through LLM-004.

## Implementation

- Created a dedicated assistant API router.
- Integrated the existing AssistantService.
- Connected Gemini and MCP functionality to FastAPI.
- Implemented assistant initialization health checks.
- Implemented natural-language question processing.
- Supported Arabic and English questions.
- Preserved conversation context using session IDs.
- Implemented session reset and deletion endpoints.
- Reused one assistant service per backend process.
- Preserved structured assistant responses.
- Mapped assistant errors to HTTP status codes.
- Added automated API tests.
- Updated backend documentation and environment configuration.
- Preserved the existing LLM and MCP implementations.

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| GET | `/assistant/health` | Assistant initialization status |
| POST | `/assistant/ask` | Process a natural-language question |
| POST | `/assistant/sessions/{session_id}/reset` | Reset conversation history |
| DELETE | `/assistant/sessions/{session_id}` | Delete a conversation session |

## Integration Architecture

Streamlit Frontend
-> FastAPI Backend
-> AssistantService
-> Gemini and MCP Tools
-> Spatial Analysis
-> Processed Spatial Data

The REST API integration is complete.
Frontend chat integration will be implemented
in a separate frontend task.

## Configuration

The assistant uses the following environment variables:

- `LLM_PROVIDER`
- `GEMINI_MODEL`
- `GEMINI_API_KEY`

The configured provider is Gemini.

The tested model is `gemini-3.1-flash-lite`.

Real credentials are stored in the ignored local
`.env` file and must not be committed to Git.

## Manual Validation

The assistant was tested through Swagger UI using
the actual Gemini provider and local spatial datasets.

### Assistant Health

- HTTP status: 200.
- Status: ready.
- Ready: true.

### English Question

Question:

> How much debris is in Jabalia?

Results:

- HTTP status: 200.
- Success: true.
- Estimated debris: approximately 6,137,699 metric tonnes.
- Source: UNEP July 2025 estimates.
- Tools used: `resolve_location`, `get_debris_by_area`.
- Tool-processing rounds: 3.
- Validation: successful.
- Evidence available: true.

### Follow-up Question

Question:

> What about its population?

The session ID from the previous request was reused.

Results:

- HTTP status: 200.
- Success: true.
- Location context: Jabalia.
- Population projection for 2025: 221,288.
- Tool used: `get_locality_population`.
- Tool-processing rounds: 2.
- Validation: successful.

The population value is a pre-2023 PCBS projection
and does not represent verified current population
or account for subsequent displacement.

### Arabic Question

The assistant successfully processed an Arabic
question about estimated debris in Jabalia.

Results:

- HTTP status: 200.
- Success: true.
- Response language: Arabic.
- Estimated debris: approximately 6,137,699 metric tonnes.
- Tools used: `resolve_location`, `get_debris_by_area`.
- Validation: successful.

### Invalid Session

An invalid session identifier was submitted.

Results:

- HTTP status: 404.
- Success: false.
- Error code: `invalid_session`.

The error response was expected.

## Automated Testing

Added 25 automated tests covering:

- Assistant health and availability.
- Successful question processing.
- Follow-up questions.
- Request validation.
- HTTP error mapping.
- Session reset and deletion.
- Unknown session handling.
- OpenAPI route registration.

Test command:

```powershell
python -m pytest tests/test_backend_assistant.py -v
```

Result:

```text
25 passed, 1 warning
```

Full project validation on Windows:

```powershell
$testTemp = Join-Path $env:TEMP ("rubbleloop-tests-" + [guid]::NewGuid().ToString())

python -m pytest -q --basetemp="$testTemp" --tb=short -k "not test_symlink_cannot_escape_repository and not test_configuration_file_cannot_escape_repository"
```

Result:

```text
1285 passed, 1 skipped, 2 deselected, 1 warning
```

Two symbolic-link tests were deselected due to
previously documented Windows permission limitations.

The existing OpenTelemetry deprecation warning
did not cause test failures.

Dependency validation:

```text
No broken requirements found.
```

Git whitespace validation completed without errors
for the tracked changes.

## Limitations

- Gemini connectivity and quota depend on the external provider.
- Conversation sessions are stored in memory.
- Sessions are lost when the backend restarts.
- Session authentication and ownership are not implemented.
- The current integration is intended for local development.
- Some error responses are not explicitly declared in OpenAPI.
- Session reset and deletion were validated using automated
  tests but were not manually tested against the running API.
- Assistant responses depend on the available datasets.
- Population projections are not verified current counts.
- Analytical results do not certify operational safety.

## Deliverables

- `src/rubbleloop/backend/assistant.py`
- Updated `src/rubbleloop/backend/main.py`
- `tests/test_backend_assistant.py`
- Updated `documentation/backend_api.md`
- Updated `.env.example`
- Updated task documentation and task index.

## Next Steps

- Implement the remaining frontend modules.
- Connect the Streamlit chat interface to the assistant API.
- Display conversation history and assistant responses.
- Handle session management and API errors in the frontend.
- Perform final end-to-end system validation.
