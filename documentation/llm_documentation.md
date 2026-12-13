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