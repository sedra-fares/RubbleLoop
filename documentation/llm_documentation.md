# RubbleLoop LLM Documentation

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
