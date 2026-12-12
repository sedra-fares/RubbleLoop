
# MCP-004 — Tool Contracts and Validation

## Task Information

- Task ID: MCP-004
- Phase: 03 — MCP and LLM Backend
- Owner: Lana
- Branch: task/MCP-004-tool-contracts
- Status: Implementation completed — pending PR review
- Dependencies: MCP-001, MCP-002, MCP-003

## Objective

Finalize the MCP tool contracts to provide reliable,
validated, and structured interfaces for the upcoming
LLM integration.

## Completed Work

- Integrated the residential debris exposure analysis.
- Increased the number of registered MCP tools to 16.
- Defined Pydantic output models for analysis and
  geographic tools.
- Verified input and output schemas for all 16 tools.
- Added numeric ranges and strict numeric validation.
- Added non-empty string constraints.
- Verified supported parameter values and defaults.
- Updated existing unit tests for typed responses.
- Added residential debris exposure unit tests.
- Added automated MCP contract tests.
- Assessed representative JSON response sizes.
- Explicitly declared the Pydantic dependency.
- Updated MCP tool documentation.

## Modified and Added Files

### Implementation

- src/rubbleloop/mcp_server/analysis_tools.py
- src/rubbleloop/mcp_server/geographic_tools.py
- src/rubbleloop/mcp_server/server.py
- src/rubbleloop/mcp_server/schemas.py

### Testing

- tests/test_mcp_analysis_tools.py
- tests/test_mcp_geographic_tools.py
- tests/test_mcp_server.py
- tests/test_mcp_contracts.py

### Dependencies

- requirements.txt

### Documentation

- documentation/mcp_tools_documentation.md
- tasks/phase_03_mcp_llm_backend/MCP-004-tool-contracts.md

## Technical Decisions

### Typed Responses

Pydantic models provide explicit and validated response
structures for MCP analysis and geographic tools.

Direct Python callers can serialize responses using
model_dump(mode="json").

The existing spatial analysis algorithms remain unchanged.

### Input Validation

Numeric constraints and strict numeric types prevent
invalid values and unintended type coercion.

Required geographic identifiers and names cannot be
empty or whitespace-only strings.

### Response Size Management

Full MCP responses are preserved for downstream consumers.

Representative response sizes were measured for all
16 tools. Geometry and detailed feature responses were
identified as the largest payloads.

LLM-specific response reduction will be implemented
during the LLM integration phase.

## Validation Results

| Validation | Result |
|---|---|
| Registered MCP tools | 16/16 |
| Input schemas | 16/16 |
| Output schemas | 16/16 |
| Non-empty string constraints | 11/11 |
| Automated invalid requests | 29/29 rejected |
| Spatial analysis wrapper tests | 80 passed |
| Geographic tool tests | 38 passed |
| MCP server integration tests | 5 passed |
| MCP contract tests | 2 passed |
| Total MCP-specific tests | 125 passed |
| Dependency compatibility | PASS |

### Full Project Regression

- Passed: 408
- Skipped: 1
- Deselected: 2
- Failed: 0
- Runtime: 58.04 seconds

Two symbolic-link security tests were deselected
because of local Windows permission restrictions.

## Dependencies

- MCP SDK: 2.3.0
- Pydantic: 2.14.4

Dependency verification using pip check reported
no broken requirements.

A leftover pip installation directory generated a
non-blocking warning.

## Known Limitations

- The MCP SDK may ignore unexpected input arguments.
- Explicit argument-name validation is deferred to
  the LLM tool execution layer.
- LLM-specific response reduction is not implemented.
- Not all cross-field consistency rules are enforced
  by the output models.
- Residential exposure results represent mapped
  OSM residential polygons, not complete localities.

## Deliverables

- Typed MCP tool contracts.
- Validated tool input schemas.
- Residential debris exposure tool.
- Automated contract and regression tests.
- Updated MCP documentation.
- Response size assessment.

## Next Task

LLM-001 — LLM Integration

## Pull Request

Pending.
