"""Synthetic examples must follow the public models and delivery builder."""

import json
from pathlib import Path

from rubbleloop.backend.assistant import WorkspaceAssistantResponse
from rubbleloop.backend.workspace_delivery import build_workspace_delivery, reference_problem
from rubbleloop.backend.workspace_schemas import FeatureReferenceRequest
from rubbleloop.llm.assistant_schemas import AssistantResponse


def test_synthetic_scenarios_match_production_delivery():
    document = json.loads((Path(__file__).parent / "fixtures" / "geoai_responses.json").read_text())
    assert document["mock"] is True
    for name, payload in document["scenarios"].items():
        response = WorkspaceAssistantResponse.model_validate(payload)
        service_response = AssistantResponse.model_validate(response.model_dump(exclude={"workspace"}))
        assert response.workspace == build_workspace_delivery(service_response), name
        groups = response.workspace.groups if response.workspace else []
        by_id = {item.analysis_id: item for item in response.analyses}
        for group in groups:
            source = by_id[group.analysis_id] if group.analysis_id else response.visualization
            for instruction in group.layers:
                ref = source.layers[instruction.reference_index]
                request = FeatureReferenceRequest.model_validate(ref.model_dump(exclude_none=True))
                assert (reference_problem(request) is None) == (instruction.status == "ready"), name


def test_scenarios_cover_supported_and_missing_parameter_cases():
    document = json.loads((Path(__file__).parent / "fixtures" / "geoai_responses.json").read_text())
    cases = document["scenarios"]
    assert {"conversation", "clarification", "debris", "hotspots", "multiple_analyses", "comparison", "partial_coverage", "unsupported_geometry", "unavailable_dataset", "parameter_dependent"} <= cases.keys()
    assert cases["unsupported_geometry"]["workspace"]["groups"][0]["layers"][0]["status"] == "unsupported"
    ref = cases["parameter_dependent"]["visualization"]["layers"][0]
    assert ref["distance_m"] == 125.0
    assert cases["multiple_analyses"]["analysis_coverage"]["status"] == "partial"


def test_null_and_zero_in_fixture_remain_distinct():
    document = json.loads((Path(__file__).parent / "fixtures" / "geoai_responses.json").read_text())
    response = WorkspaceAssistantResponse.model_validate(document["scenarios"]["missing_and_zero"])
    assert [m.value for m in response.visualization.metrics] == [0, None]
